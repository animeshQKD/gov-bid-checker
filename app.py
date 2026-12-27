"""
app.py - Bid or No-Bid: Government Bid Checker, the web app (DECISIONS.md, Phase 5).

    python app.py        then open the address it prints (http://127.0.0.1:7860)

A firm's profile and a US federal solicitation give the compliance matrix, its summary, the memo, the questions and
checks, and the Excel file (pipeline.py). The solicitation comes either from SAM.gov, found with the Scout and fetched
with the user's own SAM.gov API key (D16: the key is used for that request only, never stored, logged or shown), or
from files the user uploads. Every file is read in a temporary folder that is deleted as soon as the check ends
(working rule 13); the Excel file waits in Gradio's cache for the download and is deleted within an hour and a half
(delete_cache, and sweep() for the app's own folders). Uploads are limited (MAX_FILES, MAX_FILE_MB, MAX_PAGES), so
that one check cannot use up the Space's model quota.
"""
import datetime as dt
import os
import re
import shutil
import tempfile

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")    # no usage report to Gradio's servers
# no telemetry from huggingface_hub: without this, Gradio's MCP server, on its first tool call, made huggingface_hub
# fetch huggingface.co/api/agent-harnesses (traced 2026-12-26)
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

import company_profile  # noqa: E402
import fetch_documents as fd  # noqa: E402
import matrix  # noqa: E402
import pipeline  # noqa: E402
import pool  # noqa: E402
import probe_sam as ps  # noqa: E402
import scout  # noqa: E402

FILES_VERSION = "2026-12-27a"
MAX_FILES = int(os.getenv("MAX_FILES", "20"))
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "20"))
MAX_PAGES = int(os.getenv("MAX_PAGES", "150"))
HERE = os.path.dirname(os.path.abspath(__file__))
INVENTED = {"Firm A (invented: janitorial and facility services, 85 employees)": "firm_a.json",
            "Firm B (invented: SDVOSB, inspections and transport, 24 employees)": "firm_b.json",
            "Firm C (invented: 140 employees, an SDVOSB application pending)": "firm_c.json"}
OWN = "My firm's profile (workbook or JSON)"
SHOWN = ["No.", "Kind", "Requirement as written", "Verdict", "Working", "Company evidence", "Where"]
FOUND = ["Response deadline", "Title", "Solicitation", "Agency", "NAICS", "Set-aside", "Place", "Attachments",
         "Notice ID"]
UPLOAD_TYPES = [".pdf", ".docx", ".xlsx", ".txt"]
ON_SPACE = bool(os.getenv("SPACE_ID"))                       # set by Hugging Face on a Space
CHECKS_PER_VISITOR = int(os.getenv("CHECKS_PER_VISITOR", "3" if ON_SPACE else "0"))    # per UTC day; 0: no limit
INTRO = """# Bid or No-Bid: Government Bid Checker
For a US small business and a **federal services solicitation** on SAM.gov. The checker lists the solicitation's
requirements, quoting its words, and checks each against the firm's profile: **Met**, **Not met**, **Unclear** or
**Declare** (a representation to sign), with its working. Code, not a model, sets every verdict and the summary: any
Not met gives No-bid; otherwise any Unclear gives Bid only after checking; otherwise any declaration gives Bid after
signing them; otherwise Bid.

It states what the solicitation says, not the law, and it is not legal advice: SBA's rules decide size and program
eligibility. Read every row against the solicitation, and its amendments, before bidding.

**Your data.** Files are read for this check only and deleted when it ends; nothing is stored or logged. A SAM.gov
API key you paste is used for your requests only and is never kept. The solicitation's text is sent to the language
model's provider (Hugging Face Inference Providers) to find its requirements."""
MEASURED_NOTE = ("**Measured once (2026-12-27), on 20 held-out solicitations:** it refused 4 as too large; on the 16 it "
                 "checked it found 41 % of the requirements careful readers found, and its summary agreed with theirs "
                 "in 26 of 48 cases. The list is not complete: read the solicitation in full before deciding.")
CHECKING = ("**Checking…** reading the files and asking the language model. This takes a few minutes: keep this page "
            "open.")
SEARCHING = "**Searching SAM.gov…**"


def intro(limit=None) -> str:
    """The page's opening text, the measured result after it; with a daily limit (on the Space), it says how
    visitors are counted."""
    limit = CHECKS_PER_VISITOR if limit is None else limit
    text = INTRO
    if limit:
        text += (f" This free app allows {limit} check{'s' if limit != 1 else ''} per visitor per day (UTC): a "
                 "visitor is counted by a salted hash of their address, kept in memory for the day and never written "
                 "anywhere.")
    return text + "\n\n" + MEASURED_NOTE


def _paths(files):
    """Gradio gives a path, a list of paths, or file objects with .name, depending on its version."""
    if not files:
        return []
    files = files if isinstance(files, list) else [files]
    return [f if isinstance(f, str) else getattr(f, "name", str(f)) for f in files]


def _drop(paths):
    for p in paths:
        try:
            os.remove(p)
        except OSError:
            pass


OWN_TEMP = ("matrix-", "profile-", "check-")
SWEEP_EVERY, SWEEP_AGE = 1800, 3600                        # as Gradio's delete_cache below: gone within 1.5 h


def sweep(age=SWEEP_AGE, now=None) -> int:
    """Delete the app's own temporary folders older than age seconds; how many."""
    import time
    now = time.time() if now is None else now
    gone = 0
    root = tempfile.gettempdir()
    for name in os.listdir(root):
        path = os.path.join(root, name)
        if name.startswith(OWN_TEMP) and os.path.isdir(path):
            try:
                if now - os.path.getmtime(path) > age:
                    shutil.rmtree(path, ignore_errors=True)
                    gone += 1
            except OSError:
                pass
    return gone


def _sweep_forever():
    import time
    while True:
        time.sleep(SWEEP_EVERY)
        sweep()


def template():
    """An empty profile workbook, for the user to fill in."""
    path = os.path.join(tempfile.mkdtemp(prefix="profile-"), "company_profile.xlsx")
    company_profile.to_excel(company_profile._blank(), path)
    return path


def profile_of(choice, file):
    """(profile, '') or (None, why)."""
    if choice != OWN:
        return company_profile.load(os.path.join(HERE, "profiles", INVENTED[choice])), ""
    if not _paths(file):
        return None, "Upload your firm's profile, or choose an invented firm."
    try:
        profile = company_profile.load(_paths(file)[0])
    except (company_profile.ProfileError, ValueError, OSError) as e:
        return None, f"The profile could not be read: {e}."
    problems = company_profile.check(profile)
    if problems:
        listed = "\n".join(f"- {p}" for p in problems[:30])
        return None, f"The profile has {len(problems)} problem(s); correct them and try again:\n{listed}"
    return profile, ""


def _pages(path):
    try:
        import pymupdf
        with pymupdf.open(path) as d:
            return d.page_count
    except Exception:                                       # the check names a file it cannot read
        return 0


def limits(paths) -> str:
    """'' if the files are within the limits, else what is too much."""
    if len(paths) > MAX_FILES:
        return f"At most {MAX_FILES} files can be checked at once ({len(paths)} given)."
    big = [os.path.basename(p) for p in paths if os.path.getsize(p) > MAX_FILE_MB * 1024 * 1024]
    if big:
        return f"{', '.join(big)}: larger than {MAX_FILE_MB} MB."
    pages = sum(_pages(p) for p in paths if p.lower().endswith(".pdf"))
    if pages > MAX_PAGES:
        return f"The PDFs have {pages} pages together; at most {MAX_PAGES} can be checked at once."
    return ""


_OCR = []


def ocr_ready() -> bool:
    """Whether scanned pages can be read by OCR: Tesseract's English file here, or fetched once."""
    if not _OCR:
        import ocr
        if not ocr.available():
            try:
                import fetch_ocr_data
                fetch_ocr_data.fetch()
                ocr._FOUND.clear()
            except Exception:                               # no network: no OCR, said in the notes
                pass
        _OCR.append(ocr.available())
    return _OCR[0]


def _model():
    """(model, usage) or (None, why) when no provider is configured."""
    try:
        import llm
        return llm.text_llm(max_tokens=max(pipeline.criteria.MAX_TOKENS, pipeline.writer.MAX_TOKENS)), llm.USAGE
    except Exception as e:                                   # no key on this machine or Space
        return None, f"The language model is not available ({type(e).__name__})."


# ------------------------------------------------------------------------------------------------ the Scout


def deadline_text(value):
    """'2026-12-28 14:00 (UTC-05:00)' for the API's '2026-12-28T14:00:00-05:00'; anything else as given."""
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})(?::\d{2})?(Z|[+-]\d{2}:\d{2})?", value or "")
    if not m:
        return value
    # U+2011, a hyphen the browser does not break at: the zone stays on one line in the table
    zone = "UTC" if m.group(3) in (None, "Z") else "UTC" + m.group(3).replace("-", "\u2011")
    return f"{m.group(1)} {m.group(2)} ({zone})" if m.group(3) else f"{m.group(1)} {m.group(2)}"


def search(key, naics, days, set_aside, choice, file, opener=None):
    """(status markdown, table rows, records for the session, notice choices). The key is used for these requests
    only; any text that would show it is redacted."""
    import gradio as gr
    import urllib.request
    try:
        if not (naics or "").strip():
            profile, why = profile_of(choice, file)
            if profile is None:
                return why, [], {}, gr.update(choices=[], value=None)
            naics = scout.profile_naics(profile)[:scout.MAX_NAICS]
            if not naics:
                return "Give NAICS codes: the profile names none the firm is small under.", [], {}, \
                    gr.update(choices=[], value=None)
        out = scout.search(key, naics, None, int(days or scout.DEFAULT_DAYS), (set_aside or "").strip() or None,
                           opener or urllib.request.urlopen)
    except ValueError as e:
        return ps.redact(str(e), (key or "").strip()), [], {}, gr.update(choices=[], value=None)
    rows = [[deadline_text(r["response_deadline"]), r["title"], r["solicitation_number"] or "", r["agency"] or r["department"] or "",
             r["naics"], r["set_aside"], r["place"], r["attachments"], r["notice_id"]] for r in out["rows"]]
    left = "; ".join(f"{k} {v}" for k, v in sorted(out["left_out"].items())) or "none"
    status = (f"**{len(rows)} open service solicitation{'s' if len(rows) != 1 else ''}** "
              f"({out['requests']} SAM.gov request{'s' if out['requests'] != 1 else ''}; left out: {left}).")
    status += "".join(f"\n- {ps.redact(p, (key or '').strip())}" for p in out["problems"])
    choices = [(f"{r['response_deadline'][:10]} | {r['title'][:70]} | {r['notice_id'][:8]}", r["notice_id"])
               for r in out["rows"]]
    return status, rows, out["records"], gr.update(choices=choices, value=choices[0][1] if choices else None)


# ------------------------------------------------------------------------------------------------ the check


def _result(out, record, profile, notes):
    """(summary markdown, matrix rows, Excel path, notes markdown)."""
    title = record.get("title") or "the uploaded solicitation"
    w = out["written"] or {}
    md = [f"## {out['summary']}", f"**{title}** for **{profile['company']['Name']}**: {matrix.why(out['matrix'])}."]
    if w.get("memo"):
        md += ["", "**Memo** (written by code from the verdicts):"] + [f"- {s}" for s, _ in w["memo"]]
    items = w.get("items") or []
    if items:
        md += ["", "**Questions and checks** (drafts written by a model from the quoted rows; read the solicitation "
                   "before sending a question):"]
        md += [f"- Row {no}, for {'the contracting officer' if who == 'contracting officer' else 'the firm'}: "
               f"{text}" for no, who, text, _by, _note in items]
    rows = [[r[c] for c in SHOWN] for r in out["matrix"]]
    return "\n".join(md), rows, out["excel"], "\n".join(f"- {n}" for n in notes)


def _run(folder, record, profile, manifest, use_model, model_factory, notes):
    if not any(n not in ("notice.json", "manifest.json") for n in os.listdir(folder)):
        return "Nothing to read: the notice has no description or attachment that could be fetched.", [], None, ""
    model, usage = model_factory() if use_model else (None, "")
    if model is None:
        why = usage or "The language model was not used."
        return (f"{why} The checker needs it to find the solicitation's requirements.", [], None, "")
    usage = usage if isinstance(usage, dict) else {}
    calls_before = sum(usage.get("by_provider", {}).values())
    xlsx = os.path.join(tempfile.mkdtemp(prefix="matrix-"),
                        f"matrix_{re.sub(r'[^A-Za-z0-9_-]+', '-', record.get('solicitationNumber') or record['noticeId'])}"
                        f".xlsx")
    out = pipeline.check(folder, record, profile, model, use_ocr=ocr_ready(), excel_path=xlsx, manifest=manifest,
                         usage=usage)
    r = out["report"]
    calls = sum(usage.get("by_provider", {}).values()) - calls_before
    if not out["matrix"]:                                   # no row at all: "Bid" would claim more than was read
        if out.get("excel"):
            shutil.rmtree(os.path.dirname(out["excel"]), ignore_errors=True)
        n = r.get("passages", "-")
        return (f"No requirement was found in these files ({n} passage{'' if n == 1 else 's'} read; {calls} model "
                f"call{'' if calls == 1 else 's'}), so no verdict is given. Are the pages scanned images, or is this the solicitation's text?",
                [], None, "")
    notes.append(f"{r.get('passages', '-')} passages read, {r.get('rows after merging', len(out['rows']))} rows; "
                 f"{calls} model calls.")
    if not ocr_ready():
        notes.append("Scanned pages (pictures of text) were not read: OCR is not set up here.")
    if (out["written"] or {}).get("error"):
        notes.append(f"Questions and checks: {out['written']['error']}; code wrote them from the rows' working.")
    return _result(out, record, profile, notes)


def check_found(notice_id, records, key, choice, file, use_model=True, model_factory=_model, opener=None):
    """A notice the Scout found: its description (one SAM.gov request, with the key) and attachments are fetched
    into a temporary folder, checked, and deleted."""
    import urllib.request
    sweep()
    profile, why = profile_of(choice, file)
    if profile is None:
        return why, [], None, ""
    record = (records or {}).get(notice_id or "")
    if not record:
        return "Search for open notices first, then choose one.", [], None, ""
    try:
        key = scout.check_key(key)
    except ValueError as e:
        return f"{e}: the notice's description is fetched with your SAM.gov key.", [], None, ""
    folder = tempfile.mkdtemp(prefix="check-")
    try:
        manifest = pipeline.fetch(record, key, folder, opener or urllib.request.urlopen, MAX_FILES)
        got = [os.path.join(folder, e["file"]) for e in manifest["files"] if e.get("file")]
        too_much = limits(got)
        if too_much:
            return too_much + " Download the files you need from SAM.gov and upload them instead.", [], None, ""
        notes = [f"Fetched from SAM.gov: the description (HTTP {manifest['description'].get('status')}, one request "
                 f"with your key) and {len(got)} of {len(manifest['files'])} attachments"
                 + (f"; {manifest['skipped']} more not fetched (at most {MAX_FILES})" if manifest["skipped"] else "")
                 + ". They have been deleted."]
        return _run(folder, record, profile, manifest, use_model, model_factory, notes)
    except Exception as e:                                  # a lost model, a damaged file: said, key never shown
        return (f"The check stopped ({type(e).__name__}). The language model may be busy, or a file may not open: "
                f"try again later.", [], None, "")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def uploaded_record(paths, title, naics, set_aside, deadline):
    """A record for uploaded files, from what the user types (the API's field names); ValueError if a field is
    malformed."""
    naics = (naics or "").strip()
    if naics and not re.fullmatch(r"\d{2,6}", naics):
        raise ValueError(f"NAICS code {naics!r} is not 2 to 6 digits")
    code = (set_aside or "").strip()
    if code and not re.fullmatch(r"[A-Za-z0-9]{1,10}", code):
        raise ValueError(f"set-aside code {code!r} is not a code such as SBA or SDVOSBC")
    day = (deadline or "").strip()
    if day:
        try:
            dt.date.fromisoformat(day)
        except ValueError:
            raise ValueError(f"response deadline {day!r} is not a date like 2027-01-15") from None
    named = f"the uploaded solicitation ({len(paths)} file{'s' if len(paths) != 1 else ''})"
    return {"noticeId": "uploaded", "title": (title or "").strip() or named,
            "naicsCode": naics or None, "typeOfSetAside": code.upper() or None,
            "typeOfSetAsideDescription": code.upper() or None, "responseDeadLine": day or None,
            "type": "Solicitation"}


def check_uploaded(files, title, naics, set_aside, deadline, choice, file, use_model=True, model_factory=_model):
    """Uploaded solicitation files: copied into a temporary folder, checked; the uploads and the folder are deleted."""
    sweep()
    uploads = _paths(files) + _paths(file)
    folder = tempfile.mkdtemp(prefix="check-")
    try:
        paths = _paths(files)
        if not paths:
            return "Upload the solicitation's files (PDF, .docx, .xlsx or .txt).", [], None, ""
        gone = [os.path.basename(p) for p in uploads if not os.path.isfile(p)]
        if gone:
            return (f"{', '.join(gone)}: deleted after the previous check, as every upload is. Upload "
                    f"{'it' if len(gone) == 1 else 'them'} again.", [], None, "")
        profile, why = profile_of(choice, file)
        if profile is None:
            return why, [], None, ""
        too_much = limits(paths)
        if too_much:
            return too_much, [], None, ""
        try:
            record = uploaded_record(paths, title, naics, set_aside, deadline)
        except ValueError as e:
            return f"{e}.", [], None, ""
        manifest = {"files": []}
        for i, p in enumerate(paths, 1):
            # a file this app or run_check fetched is already numbered ("01_name.pdf"): number it once
            name = fd.safe_name(re.sub(r"^\d{2}_", "", os.path.basename(p)), i)
            shutil.copyfile(p, os.path.join(folder, name))
            manifest["files"].append({"index": i, "file": name, "sha256": fd.sha256_file(p),
                                      "bytes": os.path.getsize(p)})
        notes = ["Your uploaded files have been deleted; upload them again for another check."]
        if not record["naicsCode"]:
            notes.append("No NAICS code given: the size standard of the notice's code was not checked.")
        return _run(folder, record, profile, manifest, use_model, model_factory, notes)
    except Exception as e:
        return (f"The check stopped ({type(e).__name__}). Do the files open? The language model may also be busy: "
                f"try again later.", [], None, "")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        _drop(uploads)


# ------------------------------------------------------------------------------------------- checks per visitor
# Each check spends model calls on the Space owner's Hugging Face account (llm.py also caps the calls per UTC day:
# DAILY_HF_CALLS). A visitor is known only by a salted hash of their address, kept in memory for the current UTC
# day and never written anywhere; the salt is new each time the app starts.
import hashlib  # noqa: E402
import threading  # noqa: E402

_SALT = os.urandom(16)
_CHECKS = {}
_CHECKS_LOCK = threading.Lock()


def visitor(request) -> str:
    """A salted hash of the visitor's address (the first address in X-Forwarded-For on a Space), or ''."""
    if request is None:
        return ""
    headers = {k.lower(): v for k, v in dict(getattr(request, "headers", {}) or {}).items()}
    address = (headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if not address:
        address = getattr(getattr(request, "client", None), "host", "") or ""
    return hashlib.sha256(_SALT + address.encode()).hexdigest() if address else ""


def _today():
    return dt.datetime.now(dt.timezone.utc).date().isoformat()


def checks_left(request, limit=None) -> int | None:
    """Checks this visitor may still start today (UTC); None when there is no limit."""
    limit = CHECKS_PER_VISITOR if limit is None else limit
    if not limit:
        return None
    with _CHECKS_LOCK:
        return max(0, limit - _CHECKS.get((_today(), visitor(request)), 0))


def count_check(request):
    with _CHECKS_LOCK:
        today = _today()
        for k in [k for k in _CHECKS if k[0] != today]:     # yesterday's counts go
            del _CHECKS[k]
        k = (today, visitor(request))
        _CHECKS[k] = _CHECKS.get(k, 0) + 1


def over_limit(limit=None) -> str:
    limit = CHECKS_PER_VISITOR if limit is None else limit
    return (f"This free app allows {limit} check{'s' if limit != 1 else ''} per visitor per day (UTC), and you "
            "have used them. Searching SAM.gov is not limited by the app. The code can be run on your own computer "
            "with your own model key.")


def spent(summary) -> bool:
    """True when a check reached the model (a result, or no requirement found): only those are counted."""
    return summary.startswith("## ") or summary.startswith("No requirement was found")


# ------------------------------------------------------------------------------------------------ the MCP tools


FIRM_CODES = {"A": list(INVENTED)[0], "B": list(INVENTED)[1], "C": list(INVENTED)[2]}
DATA_TYPES = {"application/pdf": ".pdf", "text/plain": ".txt",
              "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
              "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx"}


def _answer(**parts):
    import json
    return json.dumps(parts, ensure_ascii=False)


def _sam_link(url):
    """True for an https link on sam.gov (the attachment links search_notices returns): the only links fetched, so
    the tool never reaches an address someone else chose."""
    import urllib.parse
    u = urllib.parse.urlparse(url)
    host = (u.hostname or "").lower()
    return u.scheme == "https" and (host == "sam.gov" or host.endswith(".sam.gov"))


def _document(ref, folder, index, opener=None):
    """One document given to check_solicitation, saved in folder; its path. ValueError when it is neither a base64
    data: URL of a PDF, .docx, .xlsx or .txt nor a SAM.gov attachment link, or cannot be fetched."""
    import base64
    import binascii
    import urllib.request
    ref = ref.strip()
    if ref.startswith("data:"):
        head, _, data = ref.partition(",")
        mime = head[5:].split(";")[0].lower()
        if mime not in DATA_TYPES or ";base64" not in head.lower():
            raise ValueError(f"document {index}: a data: URL must be base64, of a PDF, .docx, .xlsx or .txt")
        try:
            body = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError):
            raise ValueError(f"document {index}: its base64 does not decode") from None
        if len(body) > fd.MAX_FILE_BYTES:
            raise ValueError(f"document {index} is larger than {fd.MAX_FILE_BYTES // 2**20} MB")
        path = os.path.join(folder, f"{index:02d}_document{DATA_TYPES[mime]}")
        with open(path, "wb") as f:
            f.write(body)
        return path
    if _sam_link(ref):
        entry = fd.download(ref, folder, index, opener or urllib.request.urlopen)
        if not entry.get("file"):
            raise ValueError(f"document {index} could not be fetched from SAM.gov ({entry.get('status')})")
        return os.path.join(folder, entry["file"])
    raise ValueError(f"document {index}: give a base64 data: URL or a SAM.gov attachment link (https://sam.gov/...)")


def _firm(firm, profile_json, folder):
    """(choice, profile file or None) for the page's functions, or ValueError."""
    firm = (firm or "").strip()
    if firm in FIRM_CODES:
        return FIRM_CODES[firm], None
    if firm.lower() != "own":
        raise ValueError('firm must be "A", "B", "C" or "own"')
    if not (profile_json or "").strip():
        raise ValueError('with firm "own", give profile_json')
    path = os.path.join(folder, "profile.json")
    with open(path, "w", encoding="utf-8") as f:
        f.write(profile_json)
    return OWN, path


def find_notices(sam_api_key: str, naics_codes: str, days: int, set_aside: str, firm: str,
                   profile_json: str, opener=None) -> str:
    """Find open US federal service solicitations on SAM.gov, for a small business to check.

    Uses the caller's own SAM.gov public API key for one request per NAICS code (at most 3). The key is used for
    these requests only and is never stored, logged or returned; it passes through the AI assistant that calls
    this tool, so use it only with an assistant you trust with it. Returns open solicitations (solicitation,
    combined synopsis/solicitation and presolicitation notices are kept only if their response deadline has not
    passed and their product/service code is a service), soonest deadline first, each with its public SAM.gov
    attachment links: give those links, with the notice's title, NAICS code, set-aside code and deadline, to
    check_solicitation to check one. The notice's description is not fetched here.

    Args:
        sam_api_key: the caller's own SAM.gov public API key (from the SAM.gov Account Details page).
        naics_codes: up to 3 six-digit NAICS codes separated by commas, such as "561720, 561210"; or an empty string to use the NAICS codes the firm's profile lists as small.
        days: notices posted in the last N days, 1 to 365 (30 is usual).
        set_aside: a SAM.gov set-aside code such as "SBA", "8A", "SDVOSBC", "WOSB" or "HZC"; or an empty string for any.
        firm: "A", "B" or "C" for an invented firm, or "own" to use profile_json (only read when naics_codes is empty).
        profile_json: with firm "own", the firm's profile as JSON, in the form of profiles/firm_a.json in the GitHub repository; otherwise an empty string.

    Returns:
        JSON with status, notices (each with notice_id, title, solicitation_number, agency, naics, set_aside, set_aside_code, place, response_deadline, attachment_links and sam_gov_page) and problems.
    """
    import urllib.request
    key = (sam_api_key or "").strip()
    folder = tempfile.mkdtemp(prefix="mcp-")
    try:
        codes = [c.strip() for c in (naics_codes or "").split(",") if c.strip()]
        if not codes:
            choice, path = _firm(firm, profile_json, folder)
            profile, why = profile_of(choice, path)
            if profile is None:
                return _answer(status=why, notices=[], problems=[])
            codes = scout.profile_naics(profile)[:scout.MAX_NAICS]
            if not codes:
                return _answer(status="Give NAICS codes: the profile names none the firm is small under.",
                               notices=[], problems=[])
        out = scout.search(key, codes, None, int(days or scout.DEFAULT_DAYS), (set_aside or "").strip() or None,
                           opener or urllib.request.urlopen)
        notices = []
        for r in out["rows"]:
            record = out["records"].get(r["notice_id"]) or {}
            notices.append({"notice_id": r["notice_id"], "title": r["title"],
                            "solicitation_number": r["solicitation_number"] or "",
                            "agency": r["agency"] or r["department"] or "", "naics": r["naics"],
                            "set_aside": r["set_aside"], "set_aside_code": record.get("typeOfSetAside") or "",
                            "place": r["place"], "response_deadline": r["response_deadline"],
                            "attachment_links": [u for u in pool.links(record) if _sam_link(u)],
                            "sam_gov_page": r.get("link") or record.get("uiLink") or ""})
        left = "; ".join(f"{k} {v}" for k, v in sorted(out["left_out"].items())) or "none"
        status = (f"{len(notices)} open service solicitation{'s' if len(notices) != 1 else ''} "
                  f"({out['requests']} SAM.gov request{'s' if out['requests'] != 1 else ''}; left out: {left}).")
        return ps.redact(_answer(status=status, notices=notices, problems=out["problems"]), key)
    except ValueError as e:
        return _answer(status=ps.redact(f"{e}.", key), notices=[], problems=[])
    except Exception as e:                                  # never a traceback that could carry the key
        return _answer(status=f"The search stopped ({type(e).__name__}): try again later.", notices=[], problems=[])
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def check_documents(documents: str, firm: str, profile_json: str, title: str, naics: str, set_aside: str,
                       response_deadline: str, model_factory=_model, opener=None) -> str:
    """Check whether a US small business is eligible to bid on a federal services solicitation, from its documents.

    Lists the solicitation's requirements, quoting its words, and checks each against the firm's profile: Met,
    Not met, Unclear or Declare (a representation to sign), with the working, the firm's evidence and where the
    requirement is; submission steps are listed as "To submit" and do not count. Code, not a model, sets every
    verdict and the summary: any Not met gives No-bid; otherwise any Unclear gives Bid only after checking;
    otherwise any declaration gives Bid after signing them; otherwise Bid. A language model (DeepSeek, through
    Hugging Face Inference Providers) finds the requirements: about 10 to 20 calls, a few minutes. The documents
    are deleted after the check; nothing is stored or logged. It states what the solicitation says, not the law,
    and is not legal advice: SBA's rules decide size and program eligibility. Measured once (2026-12-27) on 20
    held-out solicitations: it refused 4 as too large; on the 16 it checked it found 41 % of the requirements careful
    readers found, and its summary agreed with theirs in 26 of 48 cases. So the list is not complete: tell the user
    to read the solicitation in full before deciding.

    Args:
        documents: the solicitation's files (PDF, .docx, .xlsx or .txt; at most 20), separated by spaces, each a base64 data: URL (such as data:application/pdf;base64,...) or a SAM.gov attachment link from search_notices.
        firm: "A", "B" or "C" for an invented firm, or "own" to use profile_json.
        profile_json: with firm "own", the firm's profile as JSON, in the form of profiles/firm_a.json in the GitHub repository; otherwise an empty string.
        title: the solicitation's title, or an empty string.
        naics: the solicitation's NAICS code, such as "561720", or an empty string (then the size standard is not checked).
        set_aside: the solicitation's set-aside code, such as "SBA" or "SDVOSBC", or an empty string.
        response_deadline: the response deadline as a date, such as "2027-01-15", or an empty string.

    Returns:
        JSON with summary, why, memo, questions_and_checks, rows (each with No., Kind, Requirement as written, Verdict, Working, Company evidence and Where) and notes.
    """
    folder = tempfile.mkdtemp(prefix="mcp-")
    try:
        refs = (documents or "").split()
        if not refs:
            return _answer(summary="Give the solicitation's documents.", rows=[], notes=[])
        if len(refs) > MAX_FILES:
            return _answer(summary=f"At most {MAX_FILES} documents can be checked at once ({len(refs)} given).",
                           rows=[], notes=[])
        try:
            choice, profile_path = _firm(firm, profile_json, folder)
            docs = tempfile.mkdtemp(dir=folder)
            paths = [_document(r, docs, i, opener) for i, r in enumerate(refs, 1)]
        except ValueError as e:
            return _answer(summary=f"{e}.", rows=[], notes=[])
        summary, rows, xlsx, notes = check_uploaded(paths, title, naics, set_aside, (response_deadline or "")[:10],
                                                    choice, profile_path, True, model_factory)
        if xlsx:
            shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)   # the tool returns the rows; no file kept
        if not summary.startswith("## "):                   # a message, not a result
            return _answer(summary=summary, rows=[], notes=[])
        lines = summary.splitlines()
        memo, items, part = [], [], None
        for line in lines[2:]:
            if line.startswith("**Memo**"):
                part = memo
            elif line.startswith("**Questions and checks**"):
                part = items
            elif line.startswith("- ") and part is not None:
                part.append(line[2:])
        kept = [n[2:] for n in notes.splitlines() if n.startswith("- ") and not n.startswith("- Your uploaded files")]
        return _answer(summary=lines[0].replace("## ", "", 1), why=lines[1].replace("**", ""), memo=memo,
                       questions_and_checks=items, rows=[dict(zip(SHOWN, r)) for r in rows],
                       notes=["The documents were deleted after the check."] + kept)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# ------------------------------------------------------------------------------------------------ the page


def build():
    import threading

    import gradio as gr
    threading.Thread(target=_sweep_forever, daemon=True).start()
    with gr.Blocks(title="Bid or No-Bid: Government Bid Checker", delete_cache=(1800, 3600),
                   analytics_enabled=False) as demo:
        gr.Markdown(intro())
        records = gr.State({})
        with gr.Row():
            choice = gr.Radio(list(INVENTED) + [OWN], value=list(INVENTED)[0], label="Firm")
            with gr.Column():
                profile_file = gr.File(label="Your firm's profile (.xlsx or .json)", file_types=[".xlsx", ".json"])
                empty = gr.DownloadButton("Download an empty profile workbook")
        use_model = gr.Checkbox(value=True, visible=False)
        with gr.Tab("Find an open notice on SAM.gov"):
            gr.Markdown("Paste **your own** SAM.gov public API key (from your SAM.gov Account Details page). It is used "
                        f"for your requests only and never kept. A search makes one request per NAICS code (at most "
                        f"{scout.MAX_NAICS}); checking a notice makes one more, for its description.")
            with gr.Row():
                key = gr.Textbox(label="SAM.gov API key", type="password", max_lines=1)
                naics = gr.Textbox(label="NAICS codes (empty: the profile's)", placeholder="561720, 561210",
                                   max_lines=1)
                days = gr.Number(label="Posted in the last N days", value=scout.DEFAULT_DAYS, precision=0)
                set_aside = gr.Textbox(label="Set-aside code (optional)", placeholder="SBA", max_lines=1)
            find = gr.Button("Search open service solicitations")
            status = gr.Markdown()
            found = gr.Dataframe(headers=FOUND, wrap=True, interactive=False, max_height=500,
                                 column_widths=["11%", "19%", "10%", "11%", "6%", "13%", "11%", "7%", "12%"])
            pick = gr.Dropdown(label="Notice to check", choices=[])
            go_found = gr.Button("Check this notice", variant="primary")
        with gr.Tab("Upload a solicitation"):
            files = gr.File(label="The solicitation's files (PDF, .docx, .xlsx, .txt)", file_count="multiple",
                            file_types=UPLOAD_TYPES)
            with gr.Row():
                title = gr.Textbox(label="Title (optional)", max_lines=1)
                up_naics = gr.Textbox(label="Its NAICS code (optional)", placeholder="561720", max_lines=1)
                up_set = gr.Textbox(label="Its set-aside code (optional)", placeholder="SBA", max_lines=1)
                up_deadline = gr.Textbox(label="Response deadline (optional)", placeholder="2027-01-15", max_lines=1)
            go_upload = gr.Button("Check these files", variant="primary")
        gr.Markdown("A check reads every file and makes about 10 to 20 model calls: it takes a few minutes.")
        summary = gr.Markdown()
        table = gr.Dataframe(headers=SHOWN, wrap=True, interactive=False, max_height=4000,
                             column_widths=["4%", "10%", "24%", "7%", "25%", "15%", "15%"])
        excel = gr.File(label="The matrix as an Excel file")
        notes = gr.Markdown()

        # each button: at once a "working" line and the button disabled (so the wait is visible and a second click
        # cannot start a second check), then the work, then the button again
        def busy(text, button):
            return lambda: (text, gr.Button(interactive=False))

        def ready():
            return gr.Button(interactive=True)

        find.click(busy(SEARCHING, find), None, [status, find], queue=False, api_visibility="private").then(
            search, [key, naics, days, set_aside, choice, profile_file], [status, found, records, pick],
            api_visibility="private", show_progress_on=[found]).then(
            ready, None, find, queue=False, api_visibility="private")
        def found_with_limit(pick, records, key, choice, profile_file, use_model, request: gr.Request):
            if checks_left(request) == 0:
                return over_limit(), [], None, ""
            out = check_found(pick, records, key, choice, profile_file, use_model)
            if spent(out[0]):
                count_check(request)
            return out

        go_found.click(busy(CHECKING, go_found), None, [summary, go_found], queue=False,
                       api_visibility="private").then(
            found_with_limit, [pick, records, key, choice, profile_file, use_model], [summary, table, excel, notes],
            api_visibility="private", show_progress_on=[table]).then(
            ready, None, go_found, queue=False, api_visibility="private")

        def upload_and_clear(files, title, up_naics, up_set, up_deadline, choice, profile_file, use_model,
                             request: gr.Request):
            """check_uploaded(), then empty the upload boxes: their files are deleted, so they must not look loaded."""
            if checks_left(request) == 0:
                _drop(_paths(files) + _paths(profile_file))  # an upload is never kept, even when refused
                return over_limit(), [], None, "", None, None
            out = check_uploaded(files, title, up_naics, up_set, up_deadline, choice, profile_file, use_model)
            if spent(out[0]):
                count_check(request)
            return (*out, None, None)

        go_upload.click(busy(CHECKING, go_upload), None, [summary, go_upload], queue=False,
                        api_visibility="private").then(
            upload_and_clear, [files, title, up_naics, up_set, up_deadline, choice, profile_file, use_model],
            [summary, table, excel, notes, files, profile_file], api_visibility="private",
            show_progress_on=[table]).then(
            ready, None, go_upload, queue=False, api_visibility="private")
        demo.load(template, None, empty, api_visibility="private")

        # the two MCP tools: only these are public (Gradio builds each tool from the function's signature and
        # docstring, so the wrappers carry exactly the tool's inputs)
        def search_notices(sam_api_key: str, naics_codes: str, days: int, set_aside: str, firm: str,
                           profile_json: str) -> str:
            return find_notices(sam_api_key, naics_codes, days, set_aside, firm, profile_json)

        def check_solicitation(documents: str, firm: str, profile_json: str, title: str, naics: str,
                               set_aside: str, response_deadline: str, request: gr.Request = None) -> str:
            if checks_left(request) == 0:
                return _answer(summary=over_limit(), rows=[], notes=[])
            out = check_documents(documents, firm, profile_json, title, naics, set_aside, response_deadline)
            if spent(json.loads(out)["summary"]):
                count_check(request)
            return out

        import json
        search_notices.__doc__, check_solicitation.__doc__ = find_notices.__doc__, check_documents.__doc__
        gr.api(search_notices, api_name="search_notices")      # the tool's name is the function's name
        gr.api(check_solicitation, api_name="check_solicitation")
    return demo


def mcp_available() -> bool:
    """Gradio serves the MCP tools only with its mcp extra installed (gradio[mcp]); the page works without."""
    import importlib.util
    return importlib.util.find_spec("mcp") is not None


if __name__ == "__main__":
    build().launch(mcp_server=mcp_available())

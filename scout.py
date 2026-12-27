r"""
scout.py - Phase 5: the Scout. Finds OPEN service solicitations on SAM.gov for a firm's NAICS codes, through the Get
Opportunities Public API v2 only (SAM.gov's terms: no scraping; data only through the APIs), with a key the caller
gives for this search alone: the user's own in the app (D16), the key in .env on the laptop (run_scout.py).

One request per NAICS code, at most MAX_NAICS codes a search (a personal key may allow only 10 requests a day:
D11). Parameters, as open.gsa.gov documents them (read 2026-12-21): postedFrom and postedTo (MM/dd/yyyy, at most a
year apart), ncode (a NAICS code), rdlfrom (response deadline on or after), typeOfSetAside (optional), limit (at most
1000), offset 0.

Code then keeps a notice only if:
- its type is Solicitation or Combined Synopsis/Solicitation (the types the checker reads);
- its PSC starts with a letter other than A, E, X, Y or Z (services: v1's scope, as round 2's rule, D2);
- it is not archived (active "No");
- its response deadline has not passed: a deadline with a UTC offset is compared with the time now; one without an
  offset by its date only; a notice with no deadline is kept, marked so.
Every notice left out is counted by reason. Contacts (pointOfContact: contracting officers' names, e-mails and
phones) are dropped as each record is read (working rule 14). The key is never printed, logged or saved: any text
that would show it is redacted first.
"""
import datetime as dt
import json
import re
import urllib.request
from collections import Counter

import notice
import pool
import probe_sam as ps

FILES_VERSION = "2026-12-25a"
MAX_NAICS = 3
DEFAULT_DAYS = 30
SERVICES_EXCLUDE = "AEXYZ"
TYPES = dict(pool.PTYPES).values()
_NAICS = re.compile(r"^\d{2,6}$")
_SET_ASIDE = re.compile(r"^[A-Za-z0-9]{1,10}$")


def check_key(key):
    """The key as given, stripped; ValueError (without the key) when it cannot be one."""
    key = (key or "").strip()
    if not key:
        raise ValueError("no SAM.gov API key given")
    if re.search(r"\s", key) or len(key) < 16 or len(key) > 200:
        raise ValueError("that does not look like a SAM.gov API key")
    return key


def check_naics(codes):
    """The codes as a list without repeats, at most MAX_NAICS; ValueError when one is not 2 to 6 digits."""
    out = []
    for c in codes if isinstance(codes, (list, tuple)) else re.split(r"[,\s]+", codes or ""):
        c = str(c).strip()
        if not c:
            continue
        if not _NAICS.match(c):
            raise ValueError(f"NAICS code {c!r} is not 2 to 6 digits")
        if c not in out:
            out.append(c)
    if not out:
        raise ValueError("no NAICS code given")
    if len(out) > MAX_NAICS:
        raise ValueError(f"at most {MAX_NAICS} NAICS codes a search (one request each)")
    return out


def profile_naics(profile):
    """The codes a profile says the firm is small under, primary first (the codes to search by default)."""
    rows = profile.get("NAICS") or []
    rows = sorted(rows, key=lambda r: (r.get("Primary") != "Yes"))
    return [str(r["Code"]) for r in rows if r.get("Code") and r.get("Small under this code") == "Yes"]


def params(key, naics, now, days=DEFAULT_DAYS, set_aside=None):
    today = now.date()
    p = ps.build_params(key, (today - dt.timedelta(days=days)).strftime("%m/%d/%Y"), today.strftime("%m/%d/%Y"),
                        ps.MAX_LIMIT)
    p["ncode"] = naics
    p["rdlfrom"] = today.strftime("%m/%d/%Y")
    if set_aside:
        if not _SET_ASIDE.match(set_aside):
            raise ValueError(f"set-aside code {set_aside!r} is not a code such as SBA or SDVOSBC")
        p["typeOfSetAside"] = set_aside
    return p


def open_state(record, now):
    """("open", deadline) when the deadline has not passed, ("closed", ...) when it has, ("unknown", None) when the
    record gives none or one that is not a date. now: an aware datetime."""
    d = notice.parse_deadline(record.get("responseDeadLine"))
    if d is None:
        return "unknown", None
    if d.tzinfo is None:                                   # no offset: compare the dates only
        return ("open" if d.date() >= now.date() else "closed"), d
    return ("open" if d > now else "closed"), d


def why_left_out(record, now):
    """None when the Scout keeps the notice, else the reason it is left out."""
    if record.get("type") not in TYPES:
        return "not a solicitation"
    psc = (record.get("classificationCode") or "").strip()[:1].upper()
    if not psc.isalpha() or psc in SERVICES_EXCLUDE:
        return "not services (PSC)"
    if str(record.get("active", "")).strip().lower() == "no":
        return "archived"
    if open_state(record, now)[0] == "closed":
        return "closed (response deadline passed)"
    return None


def place(p):
    """The place of performance as the record gives it: "VT, USA", "BRA", "VT (country not given)", or
    "not given" when the record has no place at all (many Army notices name it only in the title)."""
    parts = [x for x in (p.get("city"), p.get("state")) if x]
    if p.get("country"):
        return ", ".join(parts + [p["country"]])
    return f"{', '.join(parts)} (country not given)" if parts else "not given"


def row(record, now):
    f = notice.facts(record)
    state, _ = open_state(record, now)
    return {"notice_id": f["notice_id"], "title": f["title"], "solicitation_number": f["solicitation_number"],
            "type": f["type"], "department": f["department"], "agency": f["agency"],
            "naics": ", ".join(f["naics"]), "psc": f["psc"],
            "set_aside": f"{f['set_aside_text']} ({f['set_aside_code']})" if f["set_aside_code"] else "none",
            "posted": f["posted"], "response_deadline": f["response_deadline"] or "not given",
            "deadline_known": state != "unknown", "attachments": f["attachment_links"], "place": place(f["place"]),
            "link": record.get("uiLink") or ""}


def search(key, naics_codes, now=None, days=DEFAULT_DAYS, set_aside=None, opener=urllib.request.urlopen):
    """{"rows": open notices, soonest deadline first, "records": {noticeId: record without contacts},
    "requests": int, "left_out": Counter of reasons, "problems": [text, key redacted]}."""
    key = check_key(key)
    codes = check_naics(naics_codes)
    if not 1 <= int(days) <= 365:
        raise ValueError("days must be 1 to 365 (the API allows a year between postedFrom and postedTo)")
    now = now or dt.datetime.now(dt.timezone.utc)
    out = {"rows": [], "records": {}, "requests": 0, "left_out": Counter(), "problems": []}
    seen = set()
    for code in codes:
        out["requests"] += 1
        try:
            status, _headers, body = ps.fetch(params(key, code, now, days, set_aside), opener)
        except Exception as e:  # noqa: BLE001   network error: said, key never shown
            out["problems"].append(f"NAICS {code}: no answer ({type(e).__name__})")
            continue
        if status != 200:
            out["problems"].append(f"NAICS {code}: HTTP {status}: {ps.redact((body or '')[:200], key)}")
            if status == 429:
                out["problems"].append("SAM.gov's daily limit for this key is reached: no more requests today")
                break
            continue
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            out["problems"].append(f"NAICS {code}: the answer was not JSON")
            continue
        records = data.get("opportunitiesData") or []
        total = data.get("totalRecords")
        if isinstance(total, int) and total > len(records):
            out["problems"].append(f"NAICS {code}: {total} notices match, {len(records)} read (one page)")
        for rec in records:
            rec = ps.strip_contacts(rec)
            nid = rec.get("noticeId")
            if not nid or nid in seen:
                continue
            seen.add(nid)
            reason = why_left_out(rec, now)
            if reason:
                out["left_out"][reason] += 1
                continue
            out["records"][nid] = rec
            out["rows"].append(row(rec, now))
    far = dt.datetime.max.replace(tzinfo=dt.timezone.utc)

    def soonest(r):
        d = notice.parse_deadline(r["response_deadline"]) if r["deadline_known"] else None
        if d is not None and d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d or far
    out["rows"].sort(key=soonest)
    return out


def report_lines(result, naics, days, now):
    lines = [f"scout.py {FILES_VERSION}: NAICS {', '.join(naics)}; posted in the last {days} days; checked "
             f"{now:%Y-%m-%d %H:%M} UTC; requests {result['requests']}",
             f"open service solicitations: {len(result['rows'])}; left out: " +
             ("; ".join(f"{k} {v}" for k, v in sorted(result["left_out"].items())) or "none")]
    lines += [f"problem: {p}" for p in result["problems"]]
    for i, r in enumerate(result["rows"], 1):
        lines.append(f"{i:3d}. {r['response_deadline']} | {r['title']} | {r['solicitation_number'] or '-'} | "
                     f"{r['agency'] or r['department'] or '-'} | NAICS {r['naics'] or '-'} | {r['set_aside']} | "
                     f"place: {r['place']} | " + (f"{r['attachments']} attachment(s)" if r["attachments"] else
                                                  "no attachment: the description only") + f" | {r['notice_id']}")
    return lines

"""
deploy_space.py - publish the web app (app.py) and its two MCP tools as a Hugging Face Space. Adapted from project 5's
deploy_space.py (Tender Eligibility Checker, 2026-12-12), which deployed that Space.

    python deploy_space.py --repo YOUR_NAME/gov-bid-checker --dry-run                 # change nothing: show it all
    python deploy_space.py --repo YOUR_NAME/gov-bid-checker --private --settings      # first upload, private
    python deploy_space.py --repo YOUR_NAME/gov-bid-checker                           # later uploads

Safety:
  * Only the files in APP_FILES and DATA_FILES are uploaded (a whitelist). .env, documents/ (the real solicitations
    and everything written from them), results/, the held-out sets, tessdata/ and the tests can never reach the Space.
  * Every staged file is scanned first, for anything that looks like an API key and for the value of every secret in
    your .env (a name ending in KEY, TOKEN, SECRET, PASSWORD or PASS: the SAM.gov key has no fixed form, so it is
    found by its value); if one is found, nothing is uploaded, and the file and the secret's NAME are printed.
  * --settings sends keys from your .env to the Space as SECRETS (encrypted, not shown to visitors): HF_TOKEN, and
    GROQ_API_KEY if it is there. OPENAI_API_KEY, GOOGLE_API_KEY and SAM_API_KEY are NEVER sent (working rule 7; D16:
    on the Space, visitors use their own SAM.gov key). llm.py refuses paid and Gemini models on a Space anyway.
  * The Space is public only once the held-out measurement is in MEASURED (working rule 16: publish once, the
    measured version); until then only --private uploads are allowed.
  * The Space card (its README.md) and requirements.txt are generated from THIS Python environment, so the Space
    runs the Gradio, Python and package versions that passed the tests here.

Uploading needs a Hugging Face token with WRITE access: run `hf auth login` once and paste the token at its hidden
prompt (or set HF_DEPLOY_TOKEN). The inference token (HF_TOKEN) is NEVER used for uploading.
"""
import argparse
import os
import re
import shutil
import sys
import tempfile
from importlib import metadata

APP_FILES = ["app.py", "answers.py", "company_profile.py", "criteria.py", "extract.py", "fetch_documents.py",
             "fetch_ocr_data.py", "llm.py", "matching.py", "matrix.py", "notice.py", "ocr.py", "passages.py",
             "pipeline.py", "pool.py", "probe_sam.py", "run_criteria.py", "run_matching.py", "scout.py",
             "similarity.py", "writer.py"]
DATA_FILES = ["profiles/firm_a.json", "profiles/firm_b.json", "profiles/firm_c.json", "profiles/README.md",
              "LICENSE"]

# packages the app imports, pinned to the versions tested here (gradio itself comes from the Space's sdk_version).
# NOT pinned: pydantic (gradio's extras limit it; project 2, 2026-11-16).
PACKAGES = ["pymupdf", "numpy", "pillow", "openpyxl", "langchain-core", "langchain-openai", "langchain-groq",
            "python-dotenv", "traceground"]
UNPINNED = ["pydantic"]
SPACE_EXTRAS = ['gradio[oauth,mcp]=={gradio}', "uvicorn>=0.14.0", "websockets>=10.4", "spaces"]

SECRET_KEYS = ["HF_TOKEN", "GROQ_API_KEY"]
NEVER_SENT = ["OPENAI_API_KEY", "GOOGLE_API_KEY", "SAM_API_KEY"]
VARIABLES = {                                     # public settings (not secret); each can be changed on the Space
    "USE_HF": "1",
    "HF_MODEL": None,                             # None: copied from your .env if set there
    "HF_FALLBACK_MODEL": None,
    "GROQ_MODEL": None,
    "GROQ_FALLBACK_MODEL": None,
    "PROVIDER_ORDER": "hf,hf_backup,groq,groq_backup",
    "DAILY_HF_CALLS": "150",                      # llm.py: all visitors together, per UTC day
    "CHECKS_PER_VISITOR": "3",                    # app.py: per visitor, per UTC day
    "MAX_FILES": "20",                            # app.py
    "MAX_FILE_MB": "20",
    "MAX_PAGES": "150",
    "PYTHONUNBUFFERED": "1",                      # print() reaches the Space's logs at once
}

# The held-out measurement (Phase 6), as sentences true of the deployed version, with their date (DECISIONS.md, D19;
# documents\measure_held_out.txt on the laptop). None would mean: not measured, no public upload.
MEASURED = (
    "**Measured once, on 2026-12-27, on 20 held-out federal service solicitations.** Their right answers were "
    "written before the run in three separate Claude conversations (a draft, a review, and a blind spot-check of "
    "three notices) and frozen by SHA-256; the checker never saw them, and nothing was changed after the result. "
    "The app refused 4 of the 20 as too large for its limits (below). On the 16 it checked, it found 103 of the 251 "
    "criteria (41 %), and 111 of its 167 rows (66 %) state one of them. On the criteria it found, its verdicts "
    "agreed with the frozen ones in 216 of 309 cases (70 %, over the three invented firms); it said Met 25 times "
    "where the right verdict was Unclear. Its summary agreed in 26 of 48 cases (54 %); once it said Bid where the "
    "right summary is No-bid. One run, with DeepSeek-V4-Flash through Hugging Face Inference Providers: on average "
    "8.9 model calls and 156 seconds a solicitation. Answers from a backup model were not measured. **The list of "
    "requirements is therefore not complete: read the solicitation in full before deciding.**")

KEY_PATTERNS = [r"(?<![A-Za-z0-9])hf_[A-Za-z0-9]{30,}", r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}",
                r"(?<![A-Za-z0-9])gsk_[A-Za-z0-9]{20,}", r"(?<![A-Za-z0-9])AIza[0-9A-Za-z_-]{30,}"]
SHORT_DESCRIPTION = "Check a US federal services solicitation against your firm"   # at most 60 characters
TAGS = ["procurement", "government-contracting", "sam-gov", "small-business", "eligibility", "compliance",
        "mcp-server", "agent"]


SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASS)$", re.I)


def secret_values(env: dict) -> dict:
    """The .env entries that are secrets by their name (..._KEY, ..._TOKEN, ...): only these are searched for.
    Settings such as HF_MODEL are not secret, and their values rightly appear in llm.py and on the card."""
    return {k: v for k, v in env.items() if SECRET_NAME.search(k) and v and len(v) >= 12}


def find_keys(paths: list, secrets=None) -> list:
    """[(file, why)] for files that contain something that looks like an API key, or the value of a secret from
    .env (by its name only: a value is never printed)."""
    secrets = secrets or {}
    bad = []
    for p in paths:
        with open(p, encoding="utf-8", errors="ignore") as f:
            text = f.read()
        if any(re.search(k, text) for k in KEY_PATTERNS):
            bad.append((p, "something shaped like an API key"))
        bad += [(p, f"the value of {name} in .env") for name, v in secrets.items() if v in text]
    return bad


def requirements() -> str:
    lines = []
    for pkg in PACKAGES:
        try:
            lines.append(f"{pkg}=={metadata.version(pkg)}")
        except metadata.PackageNotFoundError:
            lines.append(pkg)
    return "\n".join(lines + UNPINNED) + "\n"


def check_install(req_file: str):
    """None if pip can resolve the Space's install (nothing is installed), else pip's explanation."""
    import subprocess
    import gradio
    cmd = [sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed", "--disable-pip-version-check",
           "-r", req_file] + [x.format(gradio=gradio.__version__) for x in SPACE_EXTRAS]
    try:
        out = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=900)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"could not run pip: {e}"
    if out.returncode == 0:
        return None
    lines = [x for x in (out.stdout or "").splitlines() if x.strip()]
    start = next((i for i, x in enumerate(lines) if x.startswith("ERROR")), max(0, len(lines) - 25))
    return "\n".join(lines[start:start + 30])


def model_ids(env: dict) -> list:
    """The Hub ids of the models the Space uses (without ':provider'): the Space is then listed on their pages."""
    import llm
    out = []
    for k, default in (("HF_MODEL", llm.DEFAULT_HF_MODEL), ("HF_FALLBACK_MODEL", llm.DEFAULT_HF_FALLBACK)):
        m = (env.get(k) or default or "").split(":")[0].strip()
        if m.count("/") == 1 and m not in out:
            out.append(m)
    return out


def space_host(repo: str) -> str:
    """The Space's own address: owner-name.hf.space, lower case, with '_' and '.' as '-'."""
    return re.sub(r"[_.]", "-", repo.replace("/", "-")).lower() + ".hf.space"


def tool_prefix(repo: str) -> str:
    """On a Space, Gradio puts the Space's name in front of each tool's name (project 5, 2026-12-14)."""
    return re.sub(r"[^a-z0-9]+", "_", repo.split("/")[-1].lower()).strip("_") + "_"


def readme(title: str, repo: str, env: dict = None, github: str = "", measured: str = None) -> str:
    """The Space card. Every sentence in it must be true of the version being deployed."""
    import gradio
    env = env or {}
    py = f"{sys.version_info.major}.{sys.version_info.minor}"
    yaml_list = lambda key, xs: (f"{key}:\n" + "".join(f"  - {x}\n" for x in xs)) if xs else ""   # noqa: E731
    groq = " (and Groq's free tier if those fail)" if env.get("GROQ_API_KEY") else ""
    host, pre = space_host(repo), tool_prefix(repo)
    measured = measured or ("**Not yet measured** on held-out solicitations: this private test version has not "
                            "been checked against answers written beforehand.")
    v = VARIABLES
    return f"""---
title: "{title}"
emoji: 🏛️
colorFrom: blue
colorTo: green
sdk: gradio
sdk_version: {gradio.__version__}
python_version: "{py}"
app_file: app.py
pinned: true
license: agpl-3.0
short_description: "{SHORT_DESCRIPTION}"
{yaml_list("tags", TAGS)}{yaml_list("models", model_ids(env))}---

# {title}

*For a US small business and a federal services solicitation on SAM.gov. The checker lists the solicitation's
requirements, quoting its words, checks each against the firm's profile, shows its working and where the requirement
is, and sums up: No-bid, Bid only after checking, Bid after signing the declarations, or Bid.*

**Two ways in.** Search SAM.gov for open service solicitations with **your own SAM.gov public API key** (used for your
requests only, never stored, logged or shown), and check one; or upload a solicitation's files (PDF, .docx, .xlsx or
.txt).

**How it decides.** A language model reads the solicitation and proposes its requirements, each with the words it
quotes; code keeps only the rows whose quotes are found in the documents. Code, not a model, then gives each row
Met, Not met, Unclear or Declare (a representation to sign) against the profile: size under the notice's NAICS code
as the firm represents it, the set-aside and the firm's status, SAM.gov registration, the number and age of past
contracts, certifications, licences and the representations. Whether a past contract is similar to the work is judged
by the model (similar, not similar or unclear) and only counted by code; "not similar" alone never makes a row Not
met. Submission steps are listed as "To submit" and do not count. The summary follows from the verdicts by a fixed
rule: any Not met gives No-bid; otherwise any Unclear gives Bid only after checking; otherwise any declaration gives
Bid after signing them; otherwise Bid. A memo written by code, and questions and checks written by the model and
checked against the matrix, come with it, and an Excel compliance matrix can be downloaded. Scanned pages are read
by OCR (Tesseract).

{measured}

**Firms.** Three invented firms are built in; your own profile can be uploaded as a workbook (an empty one can be
downloaded here) or as JSON. Its problems are listed before any check.

**For AI assistants (MCP).** This Space is also an MCP server, at https://{host}/gradio_api/mcp/, with two tools
(Gradio lists them with the Space's name in front): `search_notices` (`{pre}search_notices`) finds open service
solicitations with the caller's own SAM.gov key, which passes through the assistant that calls it, and returns their
public SAM.gov attachment links; `check_solicitation` (`{pre}check_solicitation`) runs the same check as the page on
documents given as base64 data: URLs or SAM.gov attachment links (no other links are fetched), and returns the
summary and the rows as JSON, keeping no file.

**Your data.** Your files are read for the check and deleted when it ends; the Excel result waits for your download
and is deleted within an hour and a half. Nothing you send is stored or logged. The text of the solicitation is sent to Hugging Face
Inference Providers{groq}. A visitor is counted only for the daily limit below, by a salted hash of the address,
kept in memory for the day.

**Limits of this free app:** {v['CHECKS_PER_VISITOR']} checks per visitor per day (UTC), a cap on model calls for all
visitors together, {v['MAX_FILES']} files per check, {v['MAX_FILE_MB']} MB per file and {v['MAX_PAGES']} PDF pages
together.

**It states what the solicitation says, not the law, and it is not legal advice:** SBA's rules decide size and
program eligibility. Read every row against the solicitation, and its amendments, before bidding.

Built by Dr. Animesh Sinha Roy.{chr(10) + chr(10) + "**Source code, tests and the measurement:** " + github if github else ""}
"""


def card_yaml(card: str) -> dict:
    """The card's YAML header, parsed as the Hub parses it; ValueError if it is not valid YAML."""
    import yaml
    if not card.startswith("---\n") or "\n---\n" not in card[4:]:
        raise ValueError("the card has no YAML header between --- lines")
    try:
        meta = yaml.safe_load(card[4:card.index("\n---\n", 4)])
    except yaml.YAMLError as e:
        raise ValueError(f"the card's YAML header is not valid: {e}") from None
    if not isinstance(meta, dict):
        raise ValueError("the card's YAML header is not a mapping")
    return meta


def stage(folder: str, title: str, repo: str, env: dict = None, github: str = "") -> list:
    missing = [p for p in APP_FILES + DATA_FILES if not os.path.isfile(p)]
    if missing:
        raise SystemExit(f"Missing file(s): {', '.join(missing)}. Run this script in the project folder.")
    for p in APP_FILES + DATA_FILES:
        os.makedirs(os.path.join(folder, os.path.dirname(p)), exist_ok=True)
        shutil.copy(p, os.path.join(folder, p))
    card = readme(title, repo, env, github, MEASURED)
    card_yaml(card)                                   # stop here, before any upload, if the Hub would refuse it
    with open(os.path.join(folder, "README.md"), "w", encoding="utf-8") as f:
        f.write(card)
    with open(os.path.join(folder, "requirements.txt"), "w", encoding="utf-8") as f:
        f.write(requirements())
    return sorted(os.path.relpath(os.path.join(r, n), folder).replace("\\", "/")
                  for r, _, names in os.walk(folder) for n in names)


def local_env() -> dict:
    from dotenv import dotenv_values
    return {k: v for k, v in dotenv_values(".env").items() if v} if os.path.isfile(".env") else {}


def deploy_token():
    """(token, where from): HF_DEPLOY_TOKEN, else the `hf auth login` token; HF_TOKEN is ignored here."""
    if os.getenv("HF_DEPLOY_TOKEN"):
        return os.environ["HF_DEPLOY_TOKEN"], "HF_DEPLOY_TOKEN"
    from huggingface_hub import get_token
    hidden = {k: os.environ.pop(k) for k in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN") if k in os.environ}
    try:
        return get_token(), "hf auth login"
    finally:
        os.environ.update(hidden)


NOT_ALLOWED = ("Hugging Face refused the upload (403): the token from {src} cannot write to {repo}.\n"
               "Create a token of type Write (huggingface.co -> Settings -> Access Tokens), run\n"
               "`hf auth login`, paste it at the hidden prompt, and run this again.")


def settings(env: dict) -> tuple:
    """(secrets, variables) for the Space. The secrets never include NEVER_SENT."""
    secrets = {k: env[k] for k in SECRET_KEYS if env.get(k) and k not in NEVER_SENT}
    variables = {k: (v if v is not None else env.get(k)) for k, v in VARIABLES.items()}
    return secrets, {k: v for k, v in variables.items() if v}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, help="Space id, e.g. YOUR_NAME/gov-bid-checker")
    ap.add_argument("--title", default="Bid or No-Bid: Government Bid Checker")
    ap.add_argument("--private", action="store_true", help="create the Space as private (first deploy)")
    ap.add_argument("--settings", action="store_true", help="also set the Space secrets and variables from .env")
    ap.add_argument("--dry-run", action="store_true", help="show what would be uploaded and set; change nothing")
    ap.add_argument("--github", default="", help="URL of the GitHub repository, linked from the Space card")
    ap.add_argument("--no-check", action="store_true", help="skip the pip check of the Space's install")
    a = ap.parse_args(argv)
    if MEASURED is None and not a.private and not a.dry_run:
        print("STOP: not measured yet (MEASURED is empty): only --private uploads, until the held-out measurement "
              "(working rule 16). Nothing was uploaded.")
        return 2

    folder = tempfile.mkdtemp(prefix="gbc_space_")
    try:
        env = local_env()
        files = stage(folder, a.title, a.repo, env, a.github)
        bad = find_keys([os.path.join(folder, f) for f in files], secret_values(env))
        if bad:
            raise SystemExit("STOP: nothing was uploaded. These files contain:\n" +
                             "".join(f"   {os.path.relpath(p, folder)}: {why}\n" for p, why in bad))
        print(f"Files for {a.repo} ({len(files)}):")
        for f in files:
            print("  ", f)
        print("\nrequirements.txt:\n" + "".join("   " + x + "\n" for x in requirements().splitlines()))
        if not a.no_check:
            print("Checking that the Space can install these packages (pip resolves them, installs nothing; "
                  "1-3 min) ...")
            problem = check_install(os.path.join(folder, "requirements.txt"))
            if problem:
                raise SystemExit("STOP: the Space's build would fail; nothing was uploaded. pip says:\n" + problem)
            print("   OK: the Space's install resolves.\n")
        print("Space card (README.md) header:")
        with open(os.path.join(folder, "README.md"), encoding="utf-8") as f:
            print("".join("   " + x for x in f.read().split("\n---\n")[0].splitlines(True)) + "\n")
        secrets, variables = settings(env)
        if a.settings or a.dry_run:
            print("Space secrets (values hidden):", ", ".join(secrets) or "none found in .env")
            print("Space variables:", ", ".join(f"{k}={v}" for k, v in variables.items()))
            for k in NEVER_SENT:
                if k in env:
                    print(f"{k} is NOT sent.")
        if a.dry_run:
            print("\nDry run: nothing was uploaded.")
            return 0

        from huggingface_hub import HfApi
        from huggingface_hub.errors import HfHubHTTPError
        token, src = deploy_token()
        if not token:
            raise SystemExit("No Hugging Face login found; nothing was uploaded. Run `hf auth login` "
                             "with a Write token and paste it at the hidden prompt.")
        api = HfApi(token=token)
        me = api.whoami()
        role = me.get("auth", {}).get("accessToken", {}).get("role")
        print(f"Uploading as {me.get('name')} (token from {src}" + (f", type: {role})." if role else ")."))
        owner = a.repo.split("/")[0]
        if me.get("name") != owner and owner not in [o.get("name") for o in me.get("orgs", [])]:
            raise SystemExit(f"STOP: you are logged in as {me.get('name')}, but the Space belongs to {owner}; "
                             "nothing was uploaded.")
        try:
            api.create_repo(a.repo, repo_type="space", space_sdk="gradio", private=a.private, exist_ok=True)
            api.upload_folder(folder_path=folder, repo_id=a.repo, repo_type="space",
                              commit_message="Deploy Bid or No-Bid: Government Bid Checker",
                              delete_patterns=["*.py", "*.json", "*.txt"])   # files dropped from the whitelist go
            if a.settings:
                for k, v in secrets.items():
                    api.add_space_secret(a.repo, k, v)
                for k, v in variables.items():
                    api.add_space_variable(a.repo, k, v)
        except HfHubHTTPError as e:
            if getattr(e.response, "status_code", None) == 403:
                raise SystemExit(NOT_ALLOWED.format(src=src, repo=a.repo)) from None
            raise
        print(f"\nDone: https://huggingface.co/spaces/{a.repo} (it builds for a few minutes).")
        return 0
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())

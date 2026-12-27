r"""
try_mcp.py - call the app's two MCP tools as an AI assistant would, and print what they return (the summary and
the verdicts; no text of the solicitation).

    python try_mcp.py search --naics 561720
    python try_mcp.py check --files tests_offline\tiny.txt --firm A --naics 561720 --set-aside SBA
    python try_mcp.py check --files a.pdf b.pdf --firm own --profile profiles\firm_c.json
    python try_mcp.py search --naics 561720 --url https://<user>-<space>.hf.space/gradio_api/mcp/

--url defaults to the app on this computer (python app.py in another terminal). search sends SAM_API_KEY from
.env, never from the command line (working rule 5); check sends each file as a base64 data: URL. It refuses the
held-out notices' files (DECISIONS.md, D7, working rule 12): by folder name and by SHA-256.
"""
import argparse
import asyncio
import base64
import glob
import hashlib
import json
import os
import sys

import pool
import probe_sam as ps

MIME = {".pdf": "application/pdf", ".txt": "text/plain",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


def data_url(path):
    with open(path, "rb") as f:
        return f"data:{MIME[os.path.splitext(path)[1].lower()]};base64," + base64.b64encode(f.read()).decode()


def held_out_ids():
    ids = set()
    for rule in pool.ROUNDS.values():
        if os.path.exists(rule["sets"]):
            ids.update(pool.effective_sets(rule["sets"])["held_out"])
    return ids


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def held_out(paths, docs=pool.DOCS):
    """True if a file lies in a held-out notice's folder, or has the SHA-256 of a file in one."""
    ids = held_out_ids()
    if any(part in ids for p in paths for part in os.path.normpath(os.path.abspath(p)).split(os.sep)):
        return True
    known = {_sha(f) for i in ids for f in glob.glob(os.path.join(docs, "**", i, "**", "*"), recursive=True)
             if os.path.isfile(f)}
    return any(_sha(p) in known for p in paths)


def tool(tools, name):
    """On a Space, Gradio puts the Space's name in front of a tool's name (project 5, 2026-12-14)."""
    return next((t for t in tools if t == name or t.endswith("_" + name)), "")


async def call(url, name, arguments):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client
    async with streamablehttp_client(url, timeout=60, sse_read_timeout=900) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = [t.name for t in (await session.list_tools()).tools]
            print("Tools:", ", ".join(tools))
            found = tool(tools, name)
            if not found:
                raise SystemExit(f"No {name} tool at this address.")
            result = await session.call_tool(found, arguments)
            return json.loads("".join(getattr(c, "text", "") for c in result.content))


def main(argv=None, env_path=".env"):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tool", choices=["search", "check"])
    ap.add_argument("--url", default="http://127.0.0.1:7860/gradio_api/mcp/")
    ap.add_argument("--naics", default="")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--set-aside", default="")
    ap.add_argument("--firm", default="A", choices=["A", "B", "C", "own"])
    ap.add_argument("--profile", default="")
    ap.add_argument("--files", nargs="*", default=[])
    ap.add_argument("--title", default="")
    ap.add_argument("--deadline", default="")
    a = ap.parse_args(argv)
    profile = open(a.profile, encoding="utf-8").read() if a.firm == "own" else ""
    if a.tool == "search":
        key = ps.read_key(env_path)
        if not key:
            print("No SAM_API_KEY in .env. Put it there in your own editor.")
            return 2
        out = asyncio.run(call(a.url, "search_notices", {"sam_api_key": key, "naics_codes": a.naics, "days": a.days,
                                                         "set_aside": a.set_aside, "firm": a.firm,
                                                         "profile_json": profile}))
        text = json.dumps(out, ensure_ascii=False)
        print("The key appears in the answer:", "YES" if key in text else "no")
        print(out["status"])
        for n in out["notices"]:
            print(f"  {n['response_deadline']:<25}  {n['notice_id'][:8]}  {len(n['attachment_links']):>2} links  "
                  f"{n['set_aside_code'] or '-':<8} {n['title'][:60]}")
        for p in out["problems"]:
            print("  problem:", p)
        return 0
    if not a.files:
        print("Give --files.")
        return 2
    if held_out(a.files):
        print("Refused: a held-out notice's file (working rule 12).")
        return 1
    out = asyncio.run(call(a.url, "check_solicitation", {
        "documents": " ".join(map(data_url, a.files)), "firm": a.firm, "profile_json": profile, "title": a.title,
        "naics": a.naics, "set_aside": a.set_aside, "response_deadline": a.deadline}))
    print(out["summary"])
    if out.get("why"):
        print(out["why"])
    for r in out["rows"]:
        print(f"  {r['No.']:>3}  {r['Verdict']:<14} {r['Kind']}")
        if r["Verdict"] in ("Not met", "Unclear"):
            print(f"       working: {r['Working']}")
    for n in out.get("notes", []):
        print("  note:", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())

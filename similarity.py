"""
similarity.py - whether each of a firm's past contracts was work of the KIND a solicitation's past-performance
rows ask for: the one part of those rows that code cannot decide (DECISIONS.md, Phase 3).

The model sees the notice's title and the past-performance rows as quoted (e-mails and phones hidden), and each
contract's description, numbered; never the client, the value, the dates or the role, which code checks. It
answers "similar", "not similar" or "unclear", with a reason of a few words, for each contract. A contract it
gives no answer for, or an answer outside the three, is "unclear": code never guesses a judgement. Size
("similar in size", "dollar value") is not judged here: code says so in the working (no value to compare).
"""
import json
import re

import criteria

FILES_VERSION = "2026-12-20a"
JUDGEMENTS = ("similar", "not similar", "unclear")
MAX_TOKENS = 4000
SYSTEM = """You compare the work a US federal solicitation buys with the work a small business did in its past
contracts. First read what kind of work the solicitation's title and its past-performance requirements (quoted
from the solicitation) name: the services, the trade, the setting where it says ("commissioning of facilities",
"janitorial services at an airport", "wheelchair transportation for patients", "base operations administrative
support or GFEBS data management"). Then judge each past contract's KIND of work:
- "similar": the contract provided the same kind of service or trade, as the requirements word it;
- "not similar": clearly another kind of work, with nothing in common with what the requirements name
  (janitorial services for a commissioning requirement; HR consulting for wheelchair transportation);
- "unclear": the kinds overlap only in part, or the description is too broad or too short to tell.
When in doubt between "similar" and "not similar", answer "unclear": a wrong "not similar" can make a firm drop a
solicitation it could bid for. Do not judge size, value, dates, the client or the firm's role: they are checked
elsewhere, or not at all.
Judge each contract on its own description against the requirements, never against the other contracts: the same
description must get the same judgement whatever else the firm did.
Answer with JSON only: {"work": "the kind of work the requirements name, in a few words", "contracts": [{"n": 1,
"judgement": "similar", "reason": "a few words"}, ...]}: one object per contract, in the order given."""


def prompt(title, requirements, descriptions) -> str:
    lines = [f"The solicitation's title: {criteria.mask(title or '(none given)')}", "",
             "Its past-performance requirements, as quoted:"]
    lines += [f"- {criteria.mask(r)}" for r in requirements]
    lines += ["", "The firm's past contracts:"] + [f"{i}. {d}" for i, d in enumerate(descriptions, 1)]
    return "\n".join(lines)


def _json(content):
    m = re.search(r"\{.*\}", content or "", re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}


def parse(content, count) -> list:
    """[(judgement, reason)] for contracts 1..count; "unclear" where the reply gives none."""
    out = [("unclear", "the model gave no judgement for this contract")] * count
    items = _json(content).get("contracts", [])
    for it in items if isinstance(items, list) else []:
        try:
            n = int(it.get("n"))
        except (TypeError, ValueError, AttributeError):
            continue
        j = str(it.get("judgement", "")).strip().lower()
        if 1 <= n <= count and j in JUDGEMENTS:
            out[n - 1] = (j, str(it.get("reason", "")).strip()[:200])
    return out


def judge(title, requirements, projects, model) -> dict:
    """{contract index in the profile: (judgement, reason)} and "work": the kind of work the model read;
    model: an object with .invoke(messages) (llm.py). No call when there is nothing to judge."""
    if not projects or not requirements:
        return {}
    from langchain_core.messages import HumanMessage, SystemMessage
    descriptions = list(dict.fromkeys(p["Description"] for p in projects))     # each description judged once
    try:
        reply = model.invoke([SystemMessage(SYSTEM), HumanMessage(prompt(title, requirements, descriptions))])
        content = getattr(reply, "content", reply)
    except Exception as e:  # noqa: BLE001   no provider answered: every contract unclear
        return {i: ("unclear", f"the model could not be reached ({type(e).__name__})") for i in range(len(projects))}
    by_description = dict(zip(descriptions, parse(content, len(descriptions))))
    judged = {i: by_description[p["Description"]] for i, p in enumerate(projects)}
    work = _json(content).get("work", "")
    judged["work"] = str(work)[:200] if isinstance(work, str) else ""
    return judged

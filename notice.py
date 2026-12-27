r"""
notice.py - Phase 1: the facts a notice's own API record gives, read by code (DECISIONS.md, D2, D4).

    python notice.py                 # round 2: writes notice.json into each chosen notice's folder
    python notice.py --round 3

    from notice import facts
    f = facts(record)                # record: one entry of opportunitiesData, contacts already dropped
    f["set_aside_code"], f["set_aside_text"], f["naics"], f["response_deadline"], f["place"]

The facts are the API's own fields, never interpreted: the set-aside is the code and the description the
API itself gives (typeOfSetAside, typeOfSetAsideDescription); an empty code and "NONE" both mean that the
notice names no set-aside (D2, 2026-12-16). The response deadline is kept as the API wrote it and also as
a date and time with its UTC offset when the API gives one. The place of performance is kept as given; a
notice that names no country is "country not given", not "United States" (D2: one development notice is
performed in Japan with no country in its record).

Running the script writes, for each notice of the round's sets (with replacements), its record without
contacts as notice.json in documents\<noticeId>\, so that a notice's folder holds everything about it, and
prints the development notices' facts (no contact, no held-out notice: held out as a count only).
"""
import argparse
import datetime as dt
import json
import os
import sys

import pool
import probe_sam as ps

NO_SET_ASIDE = ("", "NONE")


def _name(value):
    """A field that is either a string or {"code":..., "name":...}."""
    if isinstance(value, dict):
        return value.get("name") or value.get("code")
    return value or None


def parse_deadline(text):
    """The API's responseDeadLine as a datetime with its offset, or None when it is missing or not ISO."""
    if not text:
        return None
    try:
        return dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def place(record):
    pop = record.get("placeOfPerformance") or {}
    if not isinstance(pop, dict):
        return {"city": None, "state": None, "zip": None, "country": None}
    country = pop.get("country")
    return {"city": _name(pop.get("city")), "state": _name(pop.get("state")), "zip": pop.get("zip"),
            "country": (country.get("code") if isinstance(country, dict) else country) or None}


def facts(record):
    code = (record.get("typeOfSetAside") or "").strip()
    naics = [record.get("naicsCode")] if record.get("naicsCode") else []
    for extra in record.get("naicsCodes") or []:
        if extra and extra not in naics:
            naics.append(extra)
    deadline = record.get("responseDeadLine")
    parsed = parse_deadline(deadline)
    path = [p.strip() for p in (record.get("fullParentPathName") or "").split(".") if p.strip()]
    return {
        "notice_id": record.get("noticeId"),
        "solicitation_number": record.get("solicitationNumber"),
        "title": record.get("title"),
        "type": record.get("type"),
        "posted": record.get("postedDate"),
        "response_deadline": deadline,
        "response_deadline_parsed": parsed.isoformat() if parsed else None,
        "naics": naics,
        "psc": record.get("classificationCode"),
        "set_aside_code": None if code.upper() in NO_SET_ASIDE else code,
        "set_aside_text": (record.get("typeOfSetAsideDescription") or None) if code.upper() not in NO_SET_ASIDE else None,
        "place": place(record),
        "department": path[0] if path else None,
        "agency": path[1] if len(path) > 1 else None,
        "office": path[-1] if len(path) > 2 else None,
        "attachment_links": len(pool.links(record)),
        "active": record.get("active"),
    }


def records_by_id(pool_dir):
    out = {}
    for code, _ in pool.PTYPES:
        with open(os.path.join(pool_dir, f"search-{code}.json"), encoding="utf-8") as f:
            for n in json.load(f).get("opportunitiesData") or []:
                out[n["noticeId"]] = ps.strip_contacts(n)
    return out


def main(argv=None, docs_dir="documents", rounds=None):
    parser = argparse.ArgumentParser(description="Write notice.json for a round's chosen notices (no request).")
    parser.add_argument("--round", type=int, default=2)
    parser.add_argument("--out", default="notice_report.txt")
    args = parser.parse_args(argv)
    rule = (rounds or pool.ROUNDS)[args.round]
    if not os.path.exists(rule["sets"]):
        print(f"No sets file for round {args.round} ({rule['sets']}).")
        return 2
    sets = pool.effective_sets(rule["sets"])
    records = records_by_id(rule["pool_dir"])
    lines = [f"notice.py, round {args.round}, requests made: 0"]
    written = 0
    for set_name in pool.SET_NAMES:
        for place_no, nid in enumerate(sets[set_name], start=1):
            folder = os.path.join(docs_dir, nid)
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, "notice.json"), "w", encoding="utf-8") as f:
                json.dump(records[nid], f, ensure_ascii=False, indent=1, sort_keys=True)
            written += 1
            if set_name == "development":
                f_ = facts(records[nid])
                p = f_["place"]
                lines.append(f"  {place_no:2d}. {nid}  {f_['type']}; set-aside {f_['set_aside_code'] or 'none named'}"
                             f"{' (' + f_['set_aside_text'] + ')' if f_['set_aside_text'] else ''}; NAICS "
                             f"{', '.join(f_['naics']) or 'none'}; PSC {f_['psc']}; deadline "
                             f"{f_['response_deadline'] or 'none'}; place {p['city'] or '-'}, {p['state'] or '-'}, "
                             f"{p['country'] or 'country not given'}")
    lines.insert(1, f"notice.json written for {written} notices ({len(sets['development'])} development, "
                    f"{len(sets['held_out'])} held out); development facts:")
    text = "\n".join(lines) + "\n"
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(text)
    print(text, end="")
    print(f"(report written to {args.out})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""try_mcp.py: the held-out refusal and the tool names, offline."""
import json

import pool
import try_mcp


def test_tool_names_on_a_computer_and_on_a_space():
    assert try_mcp.tool(["search_notices", "check_solicitation"], "check_solicitation") == "check_solicitation"
    assert try_mcp.tool(["gov_bid_checker_check_solicitation"], "check_solicitation") == \
        "gov_bid_checker_check_solicitation"
    assert try_mcp.tool(["other"], "search_notices") == ""


def test_held_out_files_are_refused_by_folder_and_by_hash(tmp_path, monkeypatch):
    docs = tmp_path / "documents"
    sets = docs / "sets.json"
    (docs / "pool" / "held1").mkdir(parents=True)
    (docs / "pool" / "held1" / "a.txt").write_text("held-out text", encoding="utf-8")
    sets.write_text(json.dumps({"development": ["dev1"], "held_out": ["held1"], "reserves": []}), encoding="utf-8")
    monkeypatch.setattr(pool, "ROUNDS", {1: {"sets": str(sets)}})
    assert try_mcp.held_out([str(docs / "pool" / "held1" / "a.txt")], str(docs))
    copy = tmp_path / "copy.txt"
    copy.write_text("held-out text", encoding="utf-8")
    assert try_mcp.held_out([str(copy)], str(docs))                          # same bytes elsewhere
    other = tmp_path / "other.txt"
    other.write_text("development text", encoding="utf-8")
    assert not try_mcp.held_out([str(other)], str(docs))

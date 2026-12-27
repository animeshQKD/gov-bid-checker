"""deploy_space.py: what goes to the Space (a whitelist that holds every module the app imports, and nothing from
documents/ or results/), the key scan, the secrets, the measured-only rule and the Space card."""
import ast
import os
import sys

import deploy_space as D

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = "animeshQKD/gov-bid-checker"


def _imports(module):
    tree = ast.parse(open(os.path.join(ROOT, module + ".py"), encoding="utf-8").read())
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            yield from (a.name.split(".")[0] for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            yield n.module.split(".")[0]


def test_every_module_the_app_imports_is_uploaded_and_nothing_else():
    local = {f[:-3] for f in os.listdir(ROOT) if f.endswith(".py")}
    seen, todo = set(), ["app"]
    while todo:
        m = todo.pop()
        if m not in seen:
            seen.add(m)
            todo += [x for x in _imports(m) if x in local]
    assert {m + ".py" for m in seen} == set(D.APP_FILES)
    assert not any(f.startswith(("documents", "results", "tests", "tessdata", "logs")) or "held" in f or
                   f.endswith((".xlsx", ".env")) for f in D.APP_FILES + D.DATA_FILES)


def test_the_staged_folder_holds_only_the_whitelist_and_a_true_card(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    files = D.stage(str(tmp_path), "Bid or No-Bid: Government Bid Checker", REPO, {"HF_TOKEN": "x"})
    assert set(files) == set(D.APP_FILES + D.DATA_FILES) | {"README.md", "requirements.txt"}
    assert D.find_keys([str(tmp_path / f) for f in files]) == []
    card = (tmp_path / "README.md").read_text(encoding="utf-8")
    meta = D.card_yaml(card)
    assert meta["title"] == "Bid or No-Bid: Government Bid Checker" and meta["app_file"] == "app.py"
    assert meta["short_description"] == D.SHORT_DESCRIPTION and meta["license"] == "agpl-3.0"
    assert meta["models"] == ["deepseek-ai/DeepSeek-V4-Flash-0731", "openai/gpt-oss-120b"]
    assert f'python_version: "{sys.version_info.major}.{sys.version_info.minor}"' in card
    assert "https://animeshqkd-gov-bid-checker.hf.space/gradio_api/mcp/" in card
    assert "`gov_bid_checker_search_notices`" in card and "`gov_bid_checker_check_solicitation`" in card
    assert D.MEASURED in card and "**Not yet measured**" not in card and "3 checks per visitor per day (UTC)" in card
    assert "103 of the 251" in card and "216 of 309" in card and "26 of 48" in card and "2026-12-27" in card
    assert "**Not yet measured**" in D.readme("T", REPO, {})
    assert "Groq" not in card and "GitHub" not in card and "Source code" not in card
    assert "**Source code, tests and the measurement:** https://github.com/a/b" in \
        D.readme("T", REPO, {}, "https://github.com/a/b")
    assert "Groq's free tier" in D.readme("T", REPO, {"GROQ_API_KEY": "x"})
    assert "Measured on" in D.readme("T", REPO, {}, "", "Measured on 2027-01-02: ...")
    assert len(D.SHORT_DESCRIPTION) <= 60
    reqs = (tmp_path / "requirements.txt").read_text(encoding="utf-8").split()
    assert any(r.startswith("traceground==") for r in reqs) and "pydantic" in reqs


def test_keys_are_found_and_paid_or_sam_keys_never_sent(tmp_path):
    p = tmp_path / "x.py"
    p.write_text("token = 'hf_" + "a" * 34 + "'\n")
    assert D.find_keys([str(p)]) == [(str(p), "something shaped like an API key")]
    q = tmp_path / "y.py"
    sam = "Zq81mNw7Lp3XcV9bT2rYk6Hs0dGf4AeJ5uPoIlKz"
    q.write_text(f"key = '{sam}'\nmodel = 'deepseek-ai/DeepSeek-V4-Flash-0731:deepinfra'\n")
    assert D.find_keys([str(q)]) == []                                       # a SAM.gov key has no fixed form
    env = {"SAM_API_KEY": sam, "HF_MODEL": "deepseek-ai/DeepSeek-V4-Flash-0731:deepinfra", "USE_HF": "1"}
    assert D.secret_values(env) == {"SAM_API_KEY": sam}                       # settings are not secrets
    assert D.find_keys([str(q)], D.secret_values(env)) == [(str(q), "the value of SAM_API_KEY in .env")]
    secrets, variables = D.settings({"HF_TOKEN": "h", "OPENAI_API_KEY": "o", "GOOGLE_API_KEY": "g",
                                     "SAM_API_KEY": "s", "GROQ_API_KEY": "q"})
    assert secrets == {"HF_TOKEN": "h", "GROQ_API_KEY": "q"}
    assert variables["USE_HF"] == "1" and variables["CHECKS_PER_VISITOR"] == "3" and "SAM_API_KEY" not in variables


def test_no_public_upload_before_the_measurement(monkeypatch, capsys):
    monkeypatch.setattr(D, "MEASURED", None)
    assert D.main(["--repo", REPO]) == 2
    assert "only --private uploads" in capsys.readouterr().out


def test_space_address_and_tool_prefix():
    assert D.space_host("animeshQKD/gov-bid-checker") == "animeshqkd-gov-bid-checker.hf.space"
    assert D.tool_prefix("animeshQKD/gov-bid-checker") == "gov_bid_checker_"
    assert D.tool_prefix("animeshQKD/tender-eligibility-checker") == "tender_eligibility_checker_"   # project 5

# Bid or No-Bid: Government Bid Checker

For a US small business and a federal **services** solicitation on SAM.gov. The checker lists the solicitation's
eligibility requirements, quoting its words, checks each against the firm's profile (**Met**, **Not met**,
**Unclear** or **Declare**, a representation to sign), shows its working and where each requirement is, and sums up:
No-bid, Bid only after checking, Bid after signing the declarations, or Bid. Submission steps are listed apart, as
"To submit", and do not count.

It states what the solicitation says, not the law, and it is not legal advice: SBA's rules decide size and program
eligibility.

- **Try it:** the Hugging Face Space [animeshQKD/gov-bid-checker](https://huggingface.co/spaces/animeshQKD/gov-bid-checker)
  (with three invented firms, or your own profile)
- **For AI assistants:** the Space is also an MCP server, at
  `https://animeshqkd-gov-bid-checker.hf.space/gradio_api/mcp/`, with two tools (below)

## Measured

**Measured once, on 2026-12-27, on 20 held-out federal service solicitations.** Their right answers were written
before the run in three separate Claude conversations (a draft, a review, and a blind spot-check of three notices)
and frozen by SHA-256; the checker never saw them, and nothing was changed after the result.

| Measure | Result |
|---|---|
| refused as too large for the app's limits | 4 of 20 solicitations |
| criteria found, on the 16 checked | 103 of 251 (41 %) |
| rows that state a criterion | 111 of 167 (66 %) |
| verdicts right, on the criteria found (3 invented firms) | 216 of 309 (70 %) |
| Met where the right verdict was Unclear | 25 |
| summaries right (16 solicitations x 3 firms) | 26 of 48 (54 %) |
| Bid where the right summary is No-bid | 1 |
| model calls and seconds per solicitation (mean) | 8.9 calls, 156 s |

One run, with DeepSeek-V4-Flash (`deepseek-ai/DeepSeek-V4-Flash-0731`, through Hugging Face Inference Providers);
answers from a backup model were not measured. **The list of requirements is therefore not complete: read the
solicitation in full before deciding.**

How it was measured: `answers.py`, `verdicts.py`, `score.py`, `measure.py` and `HELD_OUT_PROTOCOL.md` (the prompts
the three conversations were given); decision D7 and its dated entries in `DECISIONS.md`. The solicitations, the
answers and the verdicts stay on the author's computer (see "Data").

## How it decides

1. **Reading.** The notice's SAM.gov record, its description and its attachments (PDF, .docx, .xlsx, .txt;
   scanned pages by OCR with Tesseract) become numbered passages (`extract.py`, `passages.py`).
2. **Requirements.** A language model proposes the requirements, each with the words it quotes; code keeps only the
   rows whose quotes are found in the documents, and adds rows from the record itself (set-aside, NAICS code)
   (`criteria.py`).
3. **Verdicts.** Code, not a model, gives each row its verdict against the profile: size under the notice's NAICS
   code as the firm represents it, the set-aside and the firm's status, SAM.gov registration, the number and age of
   past contracts, certifications, licences, staff and the representations (`matching.py`). Whether a past contract
   is similar to the work is judged by the model (similar, not similar or unclear) and only counted by code; "not
   similar" alone never makes a row Not met (`similarity.py`, D15).
4. **Summary.** By a fixed rule: any Not met gives No-bid; otherwise any Unclear gives Bid only after checking;
   otherwise any declaration gives Bid after signing them; otherwise Bid (`matching.py`).
5. **Output.** A memo written by code from the verdicts, questions and checks written by the model and checked
   against the matrix (with [traceground](https://github.com/animeshQKD/traceground)), and an Excel compliance
   matrix (`writer.py`, `matrix.py`).

Finding open solicitations: `scout.py` searches SAM.gov's public Get Opportunities API with **your own** key and
keeps open solicitations whose product/service code is a service.

## MCP tools

- `search_notices`: open service solicitations on SAM.gov, found with the caller's own SAM.gov public API key (used
  for that search only, never stored, logged or returned; it passes through the assistant that calls the tool),
  each with its public SAM.gov attachment links.
- `check_solicitation`: the same check as the page, on documents given as base64 data: URLs or SAM.gov attachment
  links (no other link is fetched), for an invented firm or a profile given as JSON; returns the summary and the
  rows as JSON, and keeps no file.

`try_mcp.py` calls both, as an assistant would.

## Run it on your own computer

```powershell
conda create -n gov-bid python=3.11
conda activate gov-bid
pip install -r requirements-dev.txt
copy .env.example .env        # then fill .env in your own editor: HF_TOKEN, and SAM_API_KEY for searching
python fetch_ocr_data.py      # Tesseract's English data, for scanned pages
python -m pytest -q
python app.py                 # the page and the MCP server, at http://127.0.0.1:7860
```

From the command line: `python run_scout.py --naics 561720` (one SAM.gov request), then
`python run_check.py --notice <notice ID> --profile profiles\firm_a.json`.

A profile: `profiles\firm_a.json`, `firm_b.json`, `firm_c.json` (invented, described in `profiles\README.md`), or the
empty workbook the page offers.

## Data

- SAM.gov data comes only through SAM.gov's public APIs, with the user's own key; nothing is scraped, and no
  SAM.gov login is used by the code (DECISIONS.md, D10 and D16).
- Users' documents are read for the check and deleted when it ends; nothing they send is stored or logged.
- The real solicitations used for development and measuring, and everything written from them, are not in this
  repository (`.gitignore`); the tests make their own synthetic documents.

## Limits of the free Space

3 checks per visitor per day (UTC), a cap on model calls for all visitors together, 20 files per check, 20 MB per
file and 150 PDF pages together.

## License

AGPL-3.0 (`LICENSE`), as required by PyMuPDF. Built by Dr. Animesh Sinha Roy. Design decisions, with dates, are in
`DECISIONS.md`.

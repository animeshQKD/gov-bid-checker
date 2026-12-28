# Decisions: Bid or No-Bid, Government Bid Checker (project 6)

Started on 2026-12-16, in the first session, from the handoff written at the end of project 5. Each later
change is added here with its date.

Each decision carries a status:
* **Settled**: Animesh's choice.
* **Proposed**: Claude's default. It stands unless Animesh changes it.
* **Open**: settled by a Phase-0 check, recorded here with its date.

Sources marked "read 2026-12-16" were read by Claude through a fetch tool (copies retrieved 2026-12-15 UTC).
Animesh re-read the SAM.gov terms by hand on 2026-12-16 (D10). A law firm's or blog's
summary is marked "secondary": it can point to a rule, but only the official text, with its date, may be
stated in the app, the README or a post.

## D1. Name (Settled, 2026-12-16)
"Bid or No-Bid: Government Bid Checker". Slug `gov-bid-checker` for the GitHub repo, the Hugging Face Space
and the Apify actor. Zips `gbc-zip01`, `gbc-zip02`, ... (this file arrives in `gbc-zip01`). The name still
fits when EU TED is added. Project 5 (`tender-eligibility-checker`) stays as it is.

## D2. Scope of version 1 (Proposed)
* Source: SAM.gov Contract Opportunities only, through the Get Opportunities Public API v2
  (`https://api.sam.gov/opportunities/v2/search`) and, if D10 and D11 allow it, the public daily extract.
  EU TED in a later phase. Grants.gov belongs to the later project B.
* Notice types: Solicitation (`ptype=o`) and Combined Synopsis/Solicitation (`ptype=k`). The API's other
  types (u, p, a, r, s, g, i) are left out of version 1; the Scout may list them, but they are not checked.
* Kind of work: services first, as in project 5. A notice counts as services from its product and service
  code (PSC). Which PSCs are services is taken from the official PSC Manual on acquisition.gov, with its
  date, in Phase 0. It is not assumed.
* Settled 2026-12-17 (Animesh's choice, after the survey of round 1 found construction, a lease and buys
  outside the FAR among the "letter" PSCs): services means a PSC starting with a letter other than A
  (research and development), E ("Purchase of Structures/Facilities"), X ("Lease/Rental of
  Structures/Facilities"), Y ("Construction of Structures/Facilities") and Z ("Maintenance, Repair,
  Alteration of Structures/Facilities"), in the category names of the PSC Manual April 2025 (acquisition.gov
  /psc-manual, the newest edition listed, last updated Apr 8, 2025; read 2026-12-17). The place of
  performance must be in the United States when the notice names a country. Construction may come in a
  later version. Buys outside the FAR (a NAFI's, a DOE laboratory's subcontract) cannot be told from the PSC;
  how the Reader flags them is decided in Phase 2.
* Notice type is read from the notice's current `type`, not `baseType` (the two differ: Phase 0 findings,
  2026-12-16).
* Set-asides: every `typeOfSetAside` value the API documents (SBA, SBP, 8A, 8AN, HZC, HZS, SDVOSBC,
  SDVOSBS, WOSB, WOSBSS, EDWOSB, EDWOSBSS, LAS, IEE, ISBEE, BICiv, VSA, VSS), and none. The API also
  returns `NONE`, which its documentation does not list; an empty field and `NONE` are both read as "no
  set-aside named in the notice" (2026-12-16). Code compares the
  notice's set-aside with what the firm declares about itself (D3). The app explains a code only in the
  words of the API documentation or of the solicitation.
* Attachments: only public attachments reached through the API's `resourceLinks`. SAM.gov's "Controlled
  Attachments" (which need a sign-in) are never fetched. A notice whose requirements sit only in controlled
  attachments is reported as "not read", never skipped silently.
* Language: English.
* The app states what the solicitation says, never the law. This matters more here than in project 5,
  because the rules are moving (all secondary sources, to be confirmed from the Federal Register before
  anything depends on them):
  * FAR Part 19 (small business) was rewritten as a model class deviation on 2025-09-26 under the
    "Revolutionary FAR Overhaul", and its deviation text was updated on 2026-02-20. Summaries dated
    2026-09 and 2026-10 report no proposed or final rule for Part 19 yet, so the codified text still
    stands beside the deviations that agencies adopt one by one (Wiley; FedCon, 2026-09-21; Pyramid
    Systems; GovConForge).
  * SBA has proposed to replace the whole table of size standards at 13 CFR 121.201 (91 FR 53741,
    2026-08-20; comments extended to 2026-11-20, FR Doc. 2026-19546). No effective date yet (Reed Smith).
  So version 1 never looks up or states a size standard or a set-aside rule. It reads the NAICS code and
  size standard that the notice or solicitation prints; the firm declares whether it is small under that
  NAICS code.

## D3. Company profile (Settled 2026-12-19 for Phase 3; first proposed for after the survey of D9 Phase 0)
* Fixed 2026-12-19 (Phase 3, `company_profile.py`, zip27), from what the 40 development notices ask. Sheets:
  Company (name, date established, SAM.gov registration active and its expiry date, average annual receipts,
  average number of employees, bids as a joint venture, facility clearance, office states), Declarations (5,
  Yes / No / Not answered: debarment or suspension, inverted domestic corporation, covered
  telecommunications, an assessed unpaid federal tax liability, a felony conviction in the last 24 months:
  the representations the development notices ask most), NAICS (code, primary, small under this code
  Yes / No / Not sure), Statuses (program, holds Yes / No / Applied, certified by, valid until), Past
  performance (client organisation and its kind, description, NAICS, PSC, value, start and end dates, prime
  or subcontractor, rating), Certifications (name, state, valid until), Staff (role, count, the least years of
  experience among them, licences, clearance), Authorisations (kind, manufacturer, valid until). Left out
  until a criterion needs them: revenue by fiscal year (no development row compares a revenue figure),
  insurance limits (rows give limits per occurrence, aggregate and kind of policy, which a few profile fields
  would not match), states served. The text below is the plan it came from.
One schema in two forms, as in project 5: an Excel template for users and JSON for tests and the MCP tool,
checked before any run, problems named by sheet, row and field.
* Company: name; year established; SAM.gov registration active (Yes/No) and its expiry date; employee
  count (optional).
* NAICS: each code (6 digits), primary (Yes/No), and the firm's own representation "small under this
  code" (Yes/No/Not sure).
* Status: 8(a), HUBZone, WOSB, EDWOSB, VOSB, SDVOSB, small disadvantaged business. Each is Yes/No/Applied,
  with who certified it and the valid-until date. These are the firm's statements; the app never decides
  whether a firm qualifies for a program.
* Past performance: client (agency or company) and its kind (federal, state, local, commercial),
  description, NAICS and PSC if known, value in USD, start and end dates, prime or subcontractor, rating if
  any. No personal names of references.
* Certifications and clearances: ISO 9001, CMMI and the like with valid-until dates; facility clearance
  level only; state licences with their state and valid-until date.
* Staff qualifications: role, count, years of experience, licence or certification (for example PMP, a
  state licence, a licensed veterinarian), clearance level. No names. (Round 2's development notices ask
  for "a minimum of 5 years' experience within the past 10" for a quality-control manager, staff with "a
  minimum of 5 years of experience", two licensed veterinarians.)
* Authorisations: authorised reseller or distributor of a named manufacturer (a letter is asked for in 2
  round-2 notices), OEM authorisation or FAA Part 145 repair station, CMMC level (asked in a Q&A).
* Size: average annual receipts and employee count. Round 2 has a size standard given as an employee count
  ("1250" for a shipbuilding NAICS code, printed without its unit), so both are needed; a number printed
  without its unit is never compared and its row is Unclear.
* Locations: offices (city, state, country) and the states the firm can serve.
* Revenue by fiscal year, with the month the firm's fiscal year ends (US firms use calendar years or other
  fiscal years; project 5's Indian financial year does not carry over).
* Declarations: Yes/No/Not answered. Which declarations go in is fixed from what the development
  solicitations actually ask (Phase 0 survey), not from a list assumed now.
* No identification numbers at all: no UEI, CAGE code, EIN or DUNS. None is needed for the judgement.
* Amounts in USD, dates YYYY-MM-DD. Three invented firms (D7). A profile a user uploads is handled like a
  user's document: never stored or logged.

## D4. Output (Proposed)
* Project 5's four verdicts (Met / Not met / Unclear / Declare) and its summary rule, set by code:
  any Not met gives No-bid; otherwise any Unclear gives "Bid only after checking"; otherwise any Declare
  gives "Bid, after signing N declarations"; otherwise Bid. Doubt gives Unclear, never Met.
* Changed 2026-12-19 (Phase 3, `matching.py`): two more verdicts that never count in the summary, "To submit"
  (a submission step, D14) and "Not applicable" (a row that binds only a joint venture, for a firm whose
  profile says it bids alone); a row marked Mandatory No keeps its verdict and is left out of the summary.
  The summary is written "Bid after signing N declarations".
* Matrix columns as in project 5 (requirement quoted, where it is, threshold computed, company evidence,
  working, verdict, how decided, documents to submit, amended by).
* The Writer agent writes the go/no-go memo and the questions for the contracting officer (one per Unclear
  row) from the matrix only. Every sentence of the memo cites a matrix row, and traceground (project 3) checks
  the memo against the matrix, without a model, before it is shown. A sentence that fails is dropped and
  the drop is shown.
* Excel file: Summary, Matrix, Documents checklist, Key dates (response deadline with its time zone,
  questions deadline, site visit), Questions for the contracting officer, Sources (notice ID, SAM.gov link,
  attachment SHA-256s, amendments applied, version).
* How SAM.gov posts amendments (new versions of a notice, attachments replaced or added) is checked in
  Phase 0 before the Reader relies on it.
* Changed 2026-12-20 (Phase 4, `matrix.py`): the Excel file has sheets Summary, Matrix, Documents checklist,
  Key dates, Similar work (only when the similarity judge ran) and Sources; the Questions for the contracting
  officer come with the Writer. Matrix columns: No., kind, requirement as written, where, threshold, verdict,
  counts in summary, company evidence, working, how decided, documents asked, notes. The checklist holds
  every submission step and every representation to sign, with the documents its row names, then every other
  document a row asks for. Questions deadline, site visit and amendments are not read yet, and the file says
  so. The notice's words are written as text, never as formulas, with e-mails and phones hidden.
* Changed 2026-12-21 (Phase 4, `writer.py`): the Writer makes one model call per notice and firm, from the
  matrix only, and writes a memo of 3 to 8 sentences on what decides the summary and one item for each
  Unclear row that counts: a question for the contracting officer, when the solicitation's own words leave
  it unclear, or a check for the firm, when the answer is in the firm's own records. The summary is written
  by code first, never by the model. Code keeps a memo sentence only if it cites rows of the matrix ([R9]),
  does not say whether to bid, calls nothing "not met" or "met" that its rows do not, and its numbers and
  quotations are in the rows it cites (traceground 0.2.0, plus code's own check of small whole numbers,
  since traceground takes the month of "2023-09-30" for a "9"). An item must not name a row and must pass
  the same checks; where the model gives none, code writes "Check:" and the row's working. Every drop is
  shown, with its reason. The check finds numbers and quotations in the rows, not their meaning: "the row
  asks for 5 references" passes when a cited row says "4 of 5 contracts". Sheets Memo and Questions and
  checks, before Sources.
* Changed 2026-12-21 (Animesh's choice, after three runs): code writes the memo, from the verdicts and workings
  only: each Not met row with its working, that a Not met row makes a No-bid, the rows to check by kind, and the
  declarations to sign. The model writes only the questions and checks, from the Unclear rows that count, in one
  call per notice and firm (none when no such row); code keeps an item only if it names no row, no matrix and no
  "text provided", calls no contract similar unless the row shows one judged so, and passes traceground and the
  small-number check against its row. Why: the checked model memo still said things its rows do not (about 4 of
  250 sentences in the zip35 run) and once lost a No-bid's reason; the items were wrong 2 times in 287.

## D5. Reuse (Proposed)
Files are copied from project 5 and adapted; no shared package (as in project 5's D5). Source:
github.com/animeshQKD/tender-eligibility-checker, commit 878e72208e81e3aee04e918c6a06be18ad6055fb
(2026-12-14). Project 5's test count (478) does not carry over: tests are counted again here.

| File | From project 5 |
|---|---|
| `calculator.py`, `ocr.py`, `fetch_ocr_data.py`, `probe_pdf.py`, `pyproject.toml`, `LICENSE` | unchanged (`ocr.py` and `fetch_ocr_data.py` copied 2026-12-17; `extract.py` uses `ocr.read_page` only, not its insurance-specific word fixes) |
| `reader.py` | not reused as it is (2026-12-17): its heading rules were written for Indian insurance wordings (project 4) and do not fit US solicitations; `extract.py` reads every format into located blocks, and a passage splitter for solicitations (FAR, DFARS and VAAR clause numbers, Sections A to M, numbered paragraphs) follows in Phase 1, measured on the development documents |
| `notice.py`, `tests/test_notice.py` | new (Phase 1, 2026-12-17), in place of project 5's `gem_fields.py`: the notice's own API fields as facts (set-aside code and the API's own description of it, NAICS codes, PSC, response deadline with its offset, place of performance as given, department and agency); writes `notice.json` (no contacts) into each chosen notice's folder; `extract.py` skips that file |
| `passages.py`, `passages_report.py`, `tests/test_passages.py` | new (Phase 1, 2026-12-17): passages with file, page and heading path (sections A to M and parts; FAR, DFARS and agency clause numbers; numbered paragraphs; a synopsis's (i), (ii)... only in order); lists of clauses incorporated by reference, contents lines, dates and lower-case lines after a bare number are text; text unchanged, so quotes can be checked |
| `extract.py`, `reading_report.py`, `tests/test_extract.py` | new (Phase 1, 2026-12-17): PDF, Word (from its XML), Excel, text and the description as blocks that say where they come from (page, paragraphs, sheet and rows); kind from the first bytes; check boxes kept as ☒ and ☐; pages with no text layer listed for OCR; a report of how well a round's documents are read, held out as totals only |
| `llm.py`, `check_llms.py`, `hf_models.py` | unchanged for development and the Space (D6); copied 2026-12-17 with `calculator.py` (which `hf_models.py`'s tool test uses) and their tests `tests/test_llm_offline.py`, `tests/test_calculator.py`, all identical to project 5's files (SHA-256 compared); `.env.example` new: the variable names, no values |
| `money.py` | changed: US dollar forms ("$1,250,000", "$1.25M", "USD 1.25 million"); rupee forms dropped |
| `units.py` | checked against US durations; changed only where a development solicitation needs it |
| `dates.py` | changed: Indian financial years replaced by fiscal years with any end month; US date forms ("January 15, 2027", "01/15/2027"); deadlines with a time zone ("2:00 PM ET") |
| `llm_criteria.py`, `similarity.py` | changed: prompts for US solicitations (as the Phase 0 survey finds them); similarity also uses NAICS and PSC. `llm_criteria.py` became `criteria.py` (2026-12-17): its quote check, batches, reply parsing, splitting of a reply that does not fit and merging kept; GeM rules and prompt replaced; code rows from `notice.json`; wage determinations left out of the candidates; e-mails and phones hidden in anything printed |
| `answers.py` | the criterion form only for now (D13, 2026-12-17); its template, check and freezing are adapted for the held-out answers (Phase 6) |
| `run_criteria.py`, `tests/test_criteria.py` | new (Phase 2, 2026-12-17): runs `criteria.py` on development notices chosen by position (a held-out notice cannot be named), writes `results\criteria-r2-devNN.json` and `.txt`, reports calls, tokens and seconds; changed the same day (zip18): the rows code dropped, with why, at the end of the `.txt` |
| `matching.py`, `matrix.py`, `pipeline.py`, `company_profile.py` | kept in structure; the GeM checks, Indian relaxations and declarations replaced; profile schema D3; new matrix sheets D4 |
| `app.py`, `deploy_space.py`, `try_mcp.py` | adapted: inputs become a notice ID or SAM.gov link plus a profile; the limits, `sweep()`, Textbox MCP inputs and YAML card check kept (project 5's lessons 3 to 8) |
| `answers.py`, `verdicts.py`, `score.py`, `measure.py`, `split_sets.py`, `catalogue.py`, `fetch_documents.py` | adapted: notice IDs instead of GeM bid numbers; the fetcher uses only the SAM.gov API (D10) |
| `probe_sam.py`, `inspect_links.py` and their tests | new (Phase 0, 2026-12-16): one API call and its counts; the shapes of the links on the saved page, with no request |
| `fetch_documents.py`, `tests/test_fetch_documents.py` | new (Phase 0, 2026-12-16), in place of project 5's: attachments (no key, a pause between files) and descriptions (one request each, stopped at a 429) of the 40 chosen notices; manifests with SHA-256s; changed the same day: a progress line per notice, final failures (over 100 MB, or a 4xx other than 408 and 429) not asked again, `--report-only` |
| `pool.py`, `tests/test_pool.py` | new (Phase 0, 2026-12-16): the pool and its split (D7); replaces project 5's `split_sets.py`; changed 2026-12-17: rounds (round 3 current), `--replace`; a live round that cannot fill its sets writes no sets file |
| `pool_reasons.py`, `tests/test_pool_reasons.py` | new (Phase 0, 2026-12-17): why each notice of a round was or was not a candidate, counts only, no request |
| `sam_api.py` (Scout), `notice.py`, `writer.py` | new: API search and fetch by notice ID; the notice's own fields (set-aside, NAICS, PSC, deadline, place of performance) read by code; the memo and questions (D4) |
| `gem_fields.py`, `gem_text.py`, `form_criteria.py`, `text_criteria.py`, `survey_criteria.py`, `survey_reading.py`, `bid_facts.py` | not used (GeM-specific); a new survey script is written for Phase 0 |

Attachments may be Word or Excel files as well as PDF. Settled 2026-12-17 from the survey: Word (.docx) is
needed (the main solicitation is a Word file in 4 of the 20 round-1 development notices) and is read from
its XML directly with the standard library (every text run, forms and text boxes included), because
python-docx missed the text of SF 30 forms in Word (3 files: 0 to 122 characters, against 3.8 to 8.1
thousand in the XML). Excel (.xlsx) is read with openpyxl (already in project 5). Old binary Word (.doc) is
not read in version 1 and is reported as "not read". Pages with no text layer go to project 5's OCR.

## D6. Models (Proposed for development and the Space; Open for the paid actor)
* The providers' data-handling notes in `llm.py` date from 2026-11-22: read again, with dates, before the
  release.
* Development and the Space: project 5's chain unchanged (`deepseek-ai/DeepSeek-V4-Flash-0731:deepinfra`,
  then `openai/gpt-oss-120b:deepinfra` through the Hugging Face router, then Groq `openai/gpt-oss-120b`
  and `openai/gpt-oss-20b`), temperature 0, daily call cap. Gemini off (company profiles are confidential
  business data). The paid OpenAI key is for development only and never goes to any deployed service.
* Inside a paid Apify actor: Open, decided in Phase 8 after measuring calls, tokens and seconds per
  checked solicitation (D7). The choices: (a) the user brings their own model key; (b) a production key of
  Animesh's (never the development OpenAI key), with the model cost built into the event price. Before
  either, each provider's terms on commercial use and data retention are read by hand, with dates; whether
  a free tier allows commercial use is checked, not assumed.

## D7. Measuring (Proposed)
* 40 solicitations: 20 for development (free to fix on) and 20 held out. Project 5 had 8 and 12, and its
  development recall of 94 % fell to 65 % on the held-out bids (handoff, lesson 1).
* The pool and the fixed rule (Settled 2026-12-16, Animesh's choice of caps; fixed before the pool was
  searched), made by `pool.py`:
  * Window: notices posted on 12/15/2026 (postedFrom and postedTo both 12/15/2026). Two requests: `ptype=o`
    and `ptype=k`. If either type has more notices in the window than the page holds, nothing is chosen and
    the window is narrowed here first.
  * Changed 2026-12-16: the first window, 12/14/2026 to 12/15/2026, held 448 Solicitations and 1,272
    Combined Synopsis/Solicitations, more than one page of 1,000, so `pool.py` stopped before choosing
    anything and kept nothing; the window was narrowed to one day before the second run. (Claude's estimate
    of about 570 combined notices in two days, taken from the probe's page, was less than half the real
    1,272.)
  * Candidates: current type Solicitation or Combined Synopsis/Solicitation, a PSC starting with a letter
    (the services rule still to be confirmed from the PSC Manual, D2), at least one attachment link.
    Contacts dropped; the list is saved as `documents\pool\candidates.json` and its SHA-256 recorded before
    any document is opened.
  * Order: SHA-256 of `gbc6|` + notice ID. Walking that order, a notice is skipped if its agency (the
    second level of `fullParentPathName`, for example DEPT OF THE ARMY) already has 3 chosen or its
    department already has 10. The first 20 chosen are development, the next 20 held out, the next 10
    reserves. (A cap of 3 a department could not fill 40: on the probe's page the 177 candidates came from
    14 departments, at most 38 under that cap.)
  * A chosen notice whose attachments hold no document the reader can open (a PDF or a .docx, D5) is
    replaced by the first unused reserve, in order (`pool.py --replace set:position`, kept in a separate
    file beside the sets file); each replacement is recorded here with its date. `documents\sets.json` holds the
    three lists and the candidates' SHA-256. `pool.py --offline` rebuilds both from the saved pages and
    checks them.
* Round 2 (Settled 2026-12-17, Animesh's choice, before round 2 was searched): round 1 let in construction,
  a lease and buys outside the FAR (D2), leaving about 11 service notices for development, too few
  (lesson 1). Round 2 uses the same rule with D2's service PSCs, the United States place-of-performance
  check, window 12/14/2026 (one day; in round 1's first search the two days 12/14 and 12/15 held 1,720
  notices of these types, 691 of them on 12/15, so about 1,029 on 12/14: 182 solicitations and 847
  combined, each under one page), seed `gbc6b|`, and no notice of round 1 (its 50 IDs are left out).
  Files: `documents\pool2\`, `documents\sets2.json`. Round 1 stays as made (`pool.py --offline --round 1`
  still checks it): its 20 development notices, which Claude has read, may serve as extra development
  material, never measured; its held-out notices, never opened by Claude, are not used.
* Held-out answers and verdicts: drafted by a fresh agent, reviewed by a second, blind spot-check by a third
  (lesson 13), checked by Animesh, frozen by SHA-256 before any run. The Claude that builds the checker sees
  only counts and SHA-256s, never a held-out answer or verdict, and never tunes on a held-out failure.
* Three invented US firms: one that meets everything; one that relies on a set-aside status (for example
  an SDVOSB on an SDVOSB set-aside); one with near misses (past performance just outside the recency window,
  a value just under the size asked, small under one NAICS code but not under the solicitation's).
* Reported as counts from one fixed run, said to be one run (lesson 2): criteria recall and precision,
  verdicts right, false Met on its own line, summaries right. Also measured: model calls, tokens and seconds
  per checked solicitation (for D6 and D12).

## D8. Folder, environment, license (Proposed)
* Folder `C:\Users\anime\OneDrive\Desktop\Government Bid Checker`; conda environment `gov-bid`
  (Python 3.11). Once created, the steps do not repeat `conda activate gov-bid`.
* License AGPL-3.0, keeping PyMuPDF. AGPL-3.0 does not forbid charging. Its section 13 (project 5's
  LICENSE file) requires a modified version used over a network to offer its users the Corresponding Source.
  So the GitHub repo stays public and the Space, the actor and any paid service link to the exact version
  they run. The consequence: anyone may run their own copy; income comes from running the service well, not
  from hidden code.
* Artifex sells a commercial license for closed use of PyMuPDF (artifex.com/licensing). A permissively
  licensed reader is considered only if closed code is wanted later, and only if it reads the development
  documents as well as PyMuPDF, measured in Phase 1, not assumed.
* Claude is not a lawyer; the license text is the authority, and Animesh decides.

## D9. Phases (Proposed)
0 survey: the SAM.gov terms read by hand (D10); the API key and its real daily limit measured (D11); the
pool and split (D7); attachment file types and how the development solicitations state eligibility (for D3
and D5); official, dated sources for anything the app will state (PSC Manual, FAR, SBA). 1 reading (notice
JSON and attachments; every reader change compared across all development documents). 2 extraction.
3 matching and the tools. 4 matrix, Excel and the Writer. 5 app and MCP tool (with the Scout). 6 held-out
measurement. 7 private Space, then publishing (GitHub, Space, post). 8 Apify actor, only after Animesh has
settled D12's checks.

## D10. SAM.gov data and real documents (Proposed; the terms confirmed by Animesh by hand, 2026-12-16)
* SAM.gov Terms of Use (sam.gov/about/terms-of-use; the page shows no date; read 2026-12-16 by Claude and,
  by hand in the browser, by Animesh, who found the four points below in the same words): automated
  data gathering and web scraping tools are prohibited; SAM.gov makes data available through the APIs and
  extracts at open.gsa.gov and sam.gov/data-services; data shared publicly must come from the
  public versions of the APIs; a SAM.gov login must not be used for bots or data mining. So the Scout and
  the fetcher use only the public API with a key (and the public extract, if D11 shows how), never scrape a
  SAM.gov page and never sign in. Where each point stands on the page (Animesh, 2026-12-16): "Data
  Access" (no bots for restricted or sensitive data; no login for data mining, bots or extraction tools;
  "With permission, you may use software to connect to some SAM.gov data"); "System Accounts and API Keys"
  (share publicly only data from public versions of APIs); "Full Legal Language" (data via APIs and extracts
  at the two URLs; scraping prohibited, and if detected the account is denied access via Login.gov).
* 17 U.S.C. 105(a) (copyright.gov, Title 17 chapter 1; the page shows no date; read 2026-12-16): no
  copyright protection under Title 17 for a work of the United States Government. An attachment may still
  hold work made by a contractor or a third party, and officials' names and contacts. So:
  * Real solicitations are kept on Animesh's laptop only (`documents\`, git-ignored), for development and
    measuring. Published results are counts and notice IDs.
  * The public app fetches the notice a user names, at run time, and deletes it after the check (project
    5's pattern). The demo uses either a live public notice fetched at run time (not stored in the Space)
    or a synthetic solicitation labelled as invented.
  * Attachments (Settled 2026-12-16, Animesh's choice): the `resourceLinks` point to sam.gov itself, not
    to the API gateway, and carry no key (Phase 0 findings); GSA's API page describes them as direct links
    for downloading attachments. They are downloaded only for the 40 chosen notices (and a reserve that
    replaces one), one file at a time with a pause between files; nothing else on sam.gov is fetched.
  * `documents\` sits in the project folder on Animesh's OneDrive-synced Desktop, so OneDrive keeps a
    private copy in his own account too (as in project 5). Nothing in it is committed or published.
  * Contracting officers' names, e-mails and phone numbers (the API's point-of-contact fields) are dropped
    when a notice is read and never reach tests, logs, commits or the matrix (working rule 14).
* The data.gov catalog entry "Contract Opportunities from SAM.gov" (publisher: GSA Federal Acquisition
  Service; metadata modified 2022-08-04; read 2026-12-16) gives access level "public" and names no license.

## D11. API key and rate limits (Open; measured in Phase 0)
* The key comes from the Account Details page of a SAM.gov account (sign-in through Login.gov). Whether
  Login.gov accepts Animesh's Indian phone number is found when he signs up.
* The Get Opportunities API page (open.gsa.gov, read 2026-12-16; last change-log entry 06/11/2021) says
  daily requests depend on the user's role but gives no numbers. GSA's pages for other SAM.gov APIs give
  10 requests a day for a non-federal user with no role and 1,000 for one with a role (Entity Extracts API
  page). A personal key without an entity role probably gets 10 a day: measured, not assumed.
* What one request gives: `postedFrom` and `postedTo` (MM/dd/yyyy, at most one year apart) are required;
  `limit` goes up to 1000 notices a page. Whether each attachment download or description link counts
  against the daily limit is measured by the Phase 0 probe.
* For the product: the user's own SAM.gov key for live search, or the public daily extract. Decided after
  the measurement.
* The same terms page, "System Accounts and API Keys" (Animesh, by hand, 2026-12-16): "Update your API key
  and system account password every 90 days" and "Do not share your individual account API key with
  anyone." So: Animesh's key was issued on 2026-12-16 and is renewed by 2027-03-16; it stays in his `.env`
  only. Open, to settle before Phase 5: whether a public Space or a paid actor may make its live searches
  with Animesh's personal key on behalf of its users, or must use a system account or each user's own key.
  Asked of GSA (IAE Outreach) if the terms do not settle it.
* The probe (2026-12-16) found no rate-limit or retry header in a successful response, so the daily limit
  cannot be read from the answer; until it is known, 10 requests a day are assumed and every request is
  counted. Requests used: 2026-12-16, 1 (the probe), 2 (`pool.py`, first window, stopped), 2 (`pool.py`,
  one-day window), 6 (`fetch_documents.py`: 5 descriptions, then a 429). 2026-12-17: 2 (`pool.py`, round 2),
  8 (`fetch_documents.py`, descriptions); then 3 more, all refused with 429 (`pool.py` round 3 and one
  description, run the same day by mistake), with the answer "You can access API after 2026-Dec-18
  00:00:00+0000 UTC": the daily limit resets at 00:00 UTC (05:30 in India). Round 3 chose nothing and wrote
  nothing.
* Measured 2026-12-16: the key's daily limit is **10 requests**. Ten requests succeeded that day (all between
  about 09:00 and 11:10 UTC, so on one UTC day whichever day boundary the gateway uses); the eleventh was
  answered 429. This matches GSA's figure for a non-federal user with no role (D11 above). Consequence for the
  product: one personal key without a role cannot serve a public Scout; the Space and the actor need each
  user's own key, the public extract, or a system account (which needs a registered entity). Decided before
  Phase 5, with the "never share an individual key" point above.
* Which links use the key (inspect_links.py, 2026-12-16): the description (`api.sam.gov/prod/opportunities/
  v1/noticedesc?noticeid=`, on every notice) goes through the API gateway and needs the key appended, so
  each description is assumed to count as one request; attachments do not go through the gateway (D10).
  `uiLink` is the SAM.gov workspace view (`sam.gov/workspace/contract/opp/{id}/view`), which the API page
  says needs a contracting officer's role: not used.

## D12. Money (Settled by the handoff)
* Nothing paid goes live until Animesh has checked (a) whether his RRI appointment allows paid outside work
  and (b) how Indian tax treats foreign income. Claude is not a lawyer or tax advisor.
* Apify (docs.apify.com/platform/actors/publishing/monetize, read 2026-12-16): pay per event; the payout
  is the actor's revenue minus Apify's 20 % commission and the platform usage costs. Publishing in Apify
  Store lets Apify access and inspect the actor's source code (Store Publishing Terms 3.3), which fits an
  AGPL project. The event price is set only after D7's cost measurement.
* A merchant of record (handoff 6.1 lists Paddle, Dodo Payments, Lemon Squeezy, Creem) for a later SaaS;
  their prices are read again, with dates, when that phase comes.

## D13. The criterion form (Proposed, 2026-12-17; from the surveys of rounds 1 and 2)
One row per eligibility criterion (`answers.py`): Notice ID, No., Kind, Requirement as written (copied
exactly), File, Place (page, paragraphs, sheet and rows, or the record's field), Heading, Threshold (the
number only), Unit (dollars, employees, years, months, number, percent, miles), Scale (million, thousand,
billion, when written so), Period, Mandatory, Documents asked, Notes.
Kinds: set-aside or socio-economic status; size standard; registration; licence or certification;
manufacturer authorisation; past performance; experience of the firm; key personnel or staff qualification;
security clearance; location or facility; insurance or bonding (only when proof is asked for with the quote);
representation or certificate to sign; submission requirement (a form whose absence makes a quote
non-responsive); other.
Unlike project 5, the qualifications of key personnel ARE criteria here: US solicitations make them part of
technical acceptability (round 2: "a minimum of 5 years' experience within the past 10" for a quality-control
manager; two licensed veterinarians), and a small firm must know whether it can staff them.
Not criteria: duties after the award (performance, reports, invoices, wage rates, insurance kept during the
contract), payment, delivery schedule, scope of work, how quotes are ranked (except a minimum to be
acceptable), formatting and submission logistics, conditions on the Government.
Code's own rows: the notice's set-aside code with the API's description, and its NAICS codes (`notice.json`);
no row is made from an absence (a notice naming no set-aside gets no set-aside row).
Added 2026-12-17 (`criteria.py` 2026-12-17b), from the first run on development notices 1 and 2:
* Notes and Documents asked are the model's words, which code does not check. In the first run the model
  wrote there what clauses require from its own knowledge ("requires offeror to maintain active SAM
  registration" beside the bare title "SYSTEM FOR AWARD MANAGEMENT—MAINTENANCE"). So they are development
  output only: the user sees the quote, file, place, heading and the code-checked threshold, never these two
  columns, until a check for them exists.
* The statements of one representation provision are one row to sign (52.240-90's covered
  telecommunications, FASCSA, Sudan and Iran statements: one row, "N more parts of 52.240-90"; changed
  2026-12-17c: the disclosures a representation asks for, if the offeror answers "does" or "will", join it too),
  so that "Bid after signing N declarations" (D4) counts provisions, not paragraphs. Separate statements
  that a quote form asks for one by one (the Technical Statements of development notice 2) stay separate.
* A line that only names a clause joins a row of the same kind that states the condition in words
  (registration, set-aside, size standard); the row in words is the one kept.

## D14. Submission steps are a checklist, not verdicts (Settled 2026-12-19, Animesh's choice)
Rows of kind "submission requirement" (sign the SF 1449, acknowledge amendments, send the price sheet, the
items of what an offer must show) are about 80 of the 2026-12-19 baseline's 284 model rows. They get the
verdict "To submit" and go into the documents checklist (D4's Excel sheet); they never count in the summary.
Counted as Declare, they would have turned nearly every notice into "Bid after signing N declarations" with
a large N, and N would say little about eligibility.

## D15. The similarity judge never makes a row Not met on its own (Settled 2026-12-20, Animesh's choice)
A past-performance row is Not met only when code counts too few contracts by date, role and "completed", even
if every one were of the kind asked. When enough contracts qualify by count but too few are judged similar,
the row is Unclear and says how many the judge found similar: the judge's "not similar" is a model's reading
of short descriptions, and a notice may still accept a firm without such past performance (development notice
2 rates quoters "without a record of relevant past performance" as "Neutral" and keeps them eligible). A
maximum ("up to three references") is not a minimum, so too few is Unclear there too. Chosen over keeping Not
met except where the notice gives a way in, which would have needed the criteria step to keep that sentence.

## D16. SAM.gov in the public app: the user's own key, or uploaded files (Settled 2026-12-21, Animesh's choice)
Animesh's personal SAM.gov key stays on his laptop, for development: SAM.gov's terms say not to share an individual
account's key, and it allows 10 requests a day. In the public app a user either uploads a solicitation's files, or
pastes their own SAM.gov public API key (requested on their SAM.gov Account Details page, as open.gsa.gov says, read
2026-12-21) for that session only: the key is never stored, logged or shown, and any text that would show it is
redacted. The Scout (`scout.py`) makes one request per NAICS code, at most 3 a search, and keeps only open service
solicitations: types Solicitation and Combined Synopsis/Solicitation, a PSC starting with a letter other than A, E,
X, Y or Z, not archived, and a response deadline not passed (compared with the time now when the record gives its
offset, by date when it does not; kept and marked when it gives none). Chosen over "upload only" (no search) and
over Animesh's key in the Space's secrets.

## Phase 0 checklist (2026-12-16)
1. Animesh: make the folder and the `gov-bid` environment; copy this file in (`gbc-zip01`).
2. Animesh: read sam.gov/about/terms-of-use by hand and note the date seen; any difference from D10 is
   recorded here.
3. Animesh: SAM.gov account and Public API key; the key goes into `.env` as `SAM_API_KEY`, in his own
   editor, never on the command line or in the chat.
4. Claude (`gbc-zip02`): `probe_sam.py` makes one search call and prints counts by notice type, set-aside,
   PSC letter and attachment file type, and any rate-limit headers. It never prints the key and never
   saves contact fields.
5. Claude: the PSC Manual and the official FAR and SBA texts, with dates, for anything the app will state.
6. Claude: the pool and the split (D7), frozen before any document is opened.
7. Claude: the survey of how the 20 development solicitations state eligibility; D3's schema fixed.
8. Claude (`gbc-zip03`): the reuse copies of D5 with their tests, run by Animesh.

## Findings of Phase 0 (each with its date)

* 2026-12-16, `probe_sam.py`, one request (notices posted 12/01/2026 to 12/15/2026, limit 1000): HTTP 200;
  no rate-limit header. totalRecords 13,887; the page holds 1,000 (7.2 %), and the API's order is not known,
  so the counts below describe this page, not the window. Page saved without contacts as
  `documents\probe\search-20261216.json`, SHA-256
  3c7586805f87e67f9f488760a886d5cda1cee2104122f7870f5cf959941546a8.
  * Current type: Combined Synopsis/Solicitation 308, Award Notice 294, Solicitation 191, Sources Sought 79,
    Presolicitation 62, Special Notice 45, Justification 20, Sale of Surplus Property 1. Base type differs
    (for example Award Notice 265, Combined 316): some notices changed type after posting (D2).
  * Set-aside: none given 544, SBA 270, `NONE` 117, SDVOSBC 46, HZC 8, ISBEE 6, WOSB 3, 8A 3, 8AN 2, SBP 1.
  * PSC first character: a digit 660, a letter 314, none 26. With a NAICS code: 975.
  * Attachment links: on 421 notices, 2,060 in all (4.9 on average where there are any), at most 74.
  * Department: Defense 712; 18 others share 288 (Veterans Affairs 91, Interior 48, Homeland Security 30,
    GSA 22, Agriculture 21, the rest 13 or fewer). D7's cap of 3 a department is checked against the real
    pool before it is fixed.
  * Every notice has the same 26 fields (contacts dropped before counting): active, additionalInfoLink,
    archiveDate, archiveType, award, baseType, classificationCode, description, fullParentPathCode,
    fullParentPathName, links, naicsCode, naicsCodes, noticeId, officeAddress, organizationType,
    placeOfPerformance, postedDate, resourceLinks, responseDeadLine, solicitationNumber, title, type,
    typeOfSetAside, typeOfSetAsideDescription, uiLink.
* 2026-12-16, Animesh read sam.gov/about/terms-of-use by hand: the four points of D10 stand as written;
  two more points recorded in D11 (renew the key every 90 days; never share an individual key).
* 2026-12-16, `inspect_links.py` on the probe's saved page, no request: 2,060 attachment links on 421
  notices, all of one shape, `sam.gov/api/prod/opps/v3/opportunities/resources/files/{id}/download`, with
  no query (no key); 1,000 description links, all `api.sam.gov/prod/opportunities/v1/noticedesc?noticeid`;
  1,000 `uiLink`s (workspace view); 1,000 `links` (`api.sam.gov/prod/opportunities/v2/search?limit&noticeid`);
  no `additionalInfoLink`; no link holds a key. Services candidates on the page (D7's rule): 177 (Solicitation
  90, Combined 87), with 1,490 attachment links (8.4 each on average, at most 74); set-aside SBA 83, `NONE`
  34, none given 30, SDVOSBC 21, ISBEE 4, HZC 3, 8A 2; 14 departments, Defense 59, Veterans Affairs 30,
  Interior 30, Agriculture 13, Homeland Security 12, Transportation 9, the rest 5 or fewer.
* 2026-12-16, `pool.py`, first window 12/14/2026 to 12/15/2026, 2 requests: ptype=o 448 notices (all on the
  page), ptype=k 1,272 (1,000 on the page); every notice on both pages had the requested current type.
  Stopped, nothing saved (D7).
* 2026-12-16, `pool.py`, window 12/15/2026, 2 requests: ptype=o 266 notices, ptype=k 425, all on their
  pages, all of the requested current type. Candidates 234; `candidates.json` SHA-256
  a0ad70414e9b1a51cd6a28a4dc87b9a2bb1258071fc14f228e1f7ad4c113967c. Split by D7's rule: 20 development, 20
  held out (IDs SHA-256 fce49d16d055f939baaf4756aedb5a161a209c7ce89b09527a85d0d1462096c0), 10 reserves.
  `pool.py --offline` rebuilt both files from the saved pages and found them equal.
  * Development: Combined 11, Solicitation 9; SBA 10, `NONE` 5, none given 3, SDVOSBC 2; Defense 6,
    Agriculture 3, Veterans Affairs 3, Homeland Security 3, Interior 2, Commerce 1, Energy 1, State 1.
  * Held out: Combined 12, Solicitation 8; SBA 11, `NONE` 4, none given 3, SDVOSBC 1, BICiv 1; Defense 4,
    Agriculture 4, Interior 3, Health and Human Services 3, NASA 2, Transportation 2, Commerce 1, GSA 1.
  * Defense has 10 of the 40, the department cap; no reserve can be from Defense.
  * `pool.txt` was overwritten by the `--offline` run (same default file name); the live run's request
    lines survive in Animesh's terminal output. From now on `--offline` writes `pool_offline.txt`.
* 2026-12-16, `fetch_documents.py --max-requests 40` (first run; it printed nothing until the end, about an
  hour, which Claude had underestimated as 20 minutes): 276 attachment links on the 40 notices (6.9 each),
  all asked for once.
  * Development: 115 links; 113 files saved (140,234,785 bytes); 1 refused with HTTP 400, 1 over 100 MB.
    Extensions pdf 82, docx 24, xlsx 7; first bytes pdf 82, zip 30, ole 1 (so one file named .docx or .xlsx
    is an old binary Office file). Descriptions: 5 saved, 1 refused (429), 14 waiting.
  * Held out (counts only): 161 links; 159 files saved (653,491,088 bytes); 1 network error (URLError), 1 over
    100 MB. Extensions pdf 136, docx 11, xlsx 8, doc 3, pptx 1; first bytes pdf 136, zip 20, ole 3.
    Descriptions: 20 waiting.
  * Files on the laptop afterwards (Animesh's count): 317 = 272 attachments + 40 manifests + 5 descriptions.
  * Remaining: 34 descriptions at 10 requests a day; the network error is asked again on the next run.
* 2026-12-17, survey of round 1's 20 development notices (Claude, read-only access to Animesh's copy in
  `C:\Users\anime\gbc-dev`; 110 attachments and 5 descriptions read; not read: two copies of a 22 MB
  equipment manual and a 15.5 MB drawing set):
  * Kinds of buy: 11 ordinary federal services; 5 construction (a concrete pad, a blackout panel, a boiler
    plant, a salt shed, pool deck tiles at a consulate abroad); 1 GSA building lease; 2 outside the FAR (a
    NAFI's yoga classes, a DOE laboratory's travel-services subcontract); 1 with no file (HTTP 400). This
    led to D2's service PSCs and round 2 (D7).
  * Set-aside: stated in prose in most notices ("100% SDVOSB set-aside", "total small business set-aside",
    "not being set aside"). On SF 1449 and SF 1442, block 10's check boxes lose their mark in the text (all
    options are printed, the X is not tied to one), so the Reader takes the notice's `typeOfSetAside` with
    the prose; when they disagree the row is Unclear.
  * NAICS and size standard: usually printed as a number ("$9.0 Million", "$34,000,000.00", "$12.5
    Million"); some solicitations only point to SBA's website. Only printed numbers are compared (D2).
  * VA's SDVOSB set-asides (3 notices): one states the offeror must be verified at the time of quote
    submission; one attaches the VAAR 852.219-75 limitation-on-subcontracting certificate to sign.
  * Other eligibility found: a state professional licence (a pest applicator's), a Texas-licensed engineer
    for delegated design, an OEM-authorised or FAA Part 145 repair station (a sole-source justification),
    a minimum of three years' experience (in a Q&A answer), three past projects, past-performance
    questionnaires and reference sheets, CPARS ratings, REAL ID for base access, bonds (construction), and a
    "solicitation survey" form whose omission makes a quote non-responsive.
  * Evaluation: lowest price technically acceptable, or lowest price, in at least 7 notices; best-value
    trade-off in others.
  * Clause numbers come both as FAR numbers with deviations ("FAR DEVIATION 26-03", "DEVIATION JAN 2026",
    "DEVIATION NOV 2025") and in the overhaul's numbering ("RFO 15.103-2", "RFO 9.104"): the app quotes them
    and never interprets them (D2).
  * Clause lists with check boxes (a box per clause): which clauses apply depends on the box, so the Reader
    keeps the box characters.
  * Contracting officers' names, e-mails and phone numbers appear inside solicitations and forms: never in
    tests, logs or commits (working rule 14).
  * Requirements also sit in amendments (SF 30, PDF or Word), in Q&A files (PDF, Word and Excel; one says
    whether a subcontractor's experience counts) and in the description (for one combined synopsis the
    description, 33 KB, is the whole solicitation): the Reader reads all of them, latest amendment last.
  * Formats: see D5 (Word read from its XML; 1 file named .docx is an old binary .doc; 6 files have little
    or no text layer: a justification, a wage determination, two sign-in sheets, a lease form, an
    attachments file).
* 2026-12-17, `pool.py`, round 2, 2 requests: ptype=o 168 notices, ptype=k 841, all on their pages.
  Candidates only 51 (round 1 had 234 from 691 notices); `candidates.json` SHA-256
  4572238c75c389ba92f159b9d12982253161e50fe528deddad3682415eb12410. Under the caps only 30 could be chosen:
  20 development, 10 held out (IDs SHA-256 2d1fe240b3b6c8d55ebace83b4802088319703dca27321efaa6bde7c9edee3f5),
  no reserves. `pool.py` wrote `sets2.json` anyway (it had no check for this) and Claude's step said to go on
  unless the output said "Stopped", so the documents were fetched the same day: development 104 files (all
  saved; pdf 89, docx 9, xlsx 4, txt 1, doc 1; first bytes pdf 89, zip 12, ole 2, other 1), 8 descriptions;
  held out (counts only) 75 files (pdf 57, xlsx 11, docx 5, xls 1, doc 1), 0 descriptions. Every notice in
  both sets has a readable document, so no replacement is needed (and none would be possible: no reserves).
  `pool.py --offline` agreed (True twice); round 1's check still agreed (True twice). Open: why so few
  candidates (`pool_reasons.py` counts the reasons, no request) and how to reach 20 held out (D7).
* 2026-12-17, `pool_reasons.py`, no request. Round 2 (1,009 notices): a product PSC (a digit) 884 (87.6 %),
  candidate 51, PSC letter Z 24, no attachment link 24, Y 12, X 6, place of performance abroad 5, A 3.
  Round 1 (691 notices): product 428 (61.9 %), candidate 234, no attachment link 29. The country codes are
  written `USA` (round 2: 129) or not given (869); no other spelling of the United States appears; 11
  notices carry another country's code, 5 of which reached the country check. So the country rule is not
  what cut round 2: 12/14/2026 simply held far more product buys (841 combined notices, 29 candidates).
  Under round 1's rule round 2 would have had 101 candidates; under round 2's rule round 1 would have had at
  most 171 (234 less Z 33, Y 23, X 4, A 3), before the country check.
* Round 3 (fixed 2026-12-17 by Claude under D7's target of 20 held out, before it is searched; to be run on
  2026-12-18, after 05:30 India time, unless Animesh changes it): the same rule as round 2, window 12/16/2026 (one day), seed
  `gbc6c|`, no notice of rounds 1 and 2, caps counted within round 3, sizes 0 development, 10 held out, 10
  reserves. The held-out set becomes round 2's 10 plus round 3's 10. A live round that cannot fill its sets
  writes no sets file (a change made after round 2). Files: `documents\pool3\`, `documents\sets3.json`.
* 2026-12-17, survey of round 2's 20 development notices (Claude, the copies in `gbc-dev`; 104 attachments
  and 8 descriptions, read with `extract.py`):
  * Kinds of buy: 17 competitive federal service buys; 2 sole-source notices (one a notice of intent that
    invites capability statements, one a sole-source repair needing FAA Part 145 certification); 1 a DOE
    laboratory contractor's subcontract (Fermilab; its own representations and terms), which round 2's PSC
    rule cannot exclude (D2).
  * Set-aside prose as in round 1 ("set aside for Service-Disabled Veteran Owned Small", "100% set aside
    for small business concerns"); block 10 again loses its mark, and one form reads "THIS RFQ IS IS NOT A
    SMALL BUSINESS SET-ASIDE" with the box lost: the notice's own field must decide.
  * Size standards printed as "$22.0 million", "$16,500,000.00", "$47.0M", "USD 34,000,000.00 Annual
    receipts", "21 million" and "1250" (an employee count, unit not printed): D3 above.
  * Reading: 102 of 104 files read; 2 not read (old binary Word files, one named .docx). Pages with no text
    layer: one notice's two solicitation amendments are scans (17 of 18 and 18 of 19 pages), and two
    statements of work and a justification are scans: OCR is needed in version 1, not later.
  * Contracting officers' names, e-mails and phones again appear in block 9 of the forms (rule 14).
* 2026-12-17, `reading_report.py` on Animesh's laptop (round 2, no OCR): development 110 of 112 files read
  (8 descriptions, 89 PDF, 8 Word, 4 Excel, 1 text; 2 old binary Office files not read); 65 of 1,237 PDF
  pages without a text layer, 39 of them in one notice; 3,625,033 characters. Held out, totals only: 73 of 75
  files read; 51 of 3,084 PDF pages without a text layer. PyMuPDF 2.2 on both computers (it now also
  installs onnxruntime, numpy, pymupdf4llm and pymupdf-layout: to be weighed for the Space's size later).
* 2026-12-17, OCR trial (Claude's workspace, project 5's `ocr.py` at 300 dpi): the scanned solicitation
  amendment of development notice 6 (17 of 18 pages without text) gave 48,065 characters of clean text in
  59 seconds (about 3.5 s a page). The text shows that the work is performed in Japan, although the notice
  names no country for its place of performance: the United States check of D2 cannot rely on the notice's
  field alone; the Reader must also read the place of performance from the documents (Phase 2).
* 2026-12-17, OCR on Animesh's laptop (`reading_report.py --ocr`, round 2): development 60 of the 65 pages
  without a text layer read by OCR (the other 5 gave no more text: blank or picture pages), 171,318 more
  characters (3,796,351 in all); held out, totals only: 39 of 51. Tesseract printed "Image too small to
  scale" and "Line cannot be recognized" four times each, harmless (project 5's lesson 14).
* 2026-12-17, `passages.py` on round 2's development notices (Claude's workspace, no OCR): 3,349 passages,
  2,883 (86.1 %) under a heading; nearest heading a section 632, a clause 806, a numbered paragraph 1,445,
  none 466. A first version counted 5,163 passages, with dates ("24 Jan 2027"), a contact's name and wrapped
  sentences taken for headings after a bare number, and every line of the clause lists as its own passage;
  the rules above removed those. The development synopses are prose, not FAR 12.603's numbered (i), (ii).
  (Wrong, corrected 2026-12-17 below: development notice 2's description numbers its paragraphs from (ii).)
* 2026-12-17, `passages_report.py` on Animesh's laptop: the same totals as in Claude's workspace (3,349
  passages, 2,883 under a heading; section 632, clause 806, numbered 1,445, none 466), notice by notice:
  the two computers cut the text identically. Most passages without a heading are in wage determinations,
  quote forms and descriptions (one notice: 31 of its 75 in a wage determination).
* 2026-12-17, `notice.py` on Animesh's laptop, round 2: `notice.json` written for 30 notices. Development
  facts: set-aside SDVOSBC 5, SBA 9, none named 6 (as `pool.py` counted: 3 `NONE` and 3 empty); the API
  describes SBA as "Small Business Set Aside - Total" and SDVOSBC as "Service-Disabled Veteran-Owned Small
  Business (SDVOSB) Set-Aside (FAR 19.14)"; deadlines carry offsets from -08:00 to -04:00; 5 of the 20 name
  no country (one of them performed in Japan, one gives only "Waco, TX"), one names only "USA".
* 2026-12-17, `check_llms.py` on Animesh's laptop: Groq `openai/gpt-oss-120b` and `openai/gpt-oss-20b`
  work (the key also lists `qwen/qwen3.8-27b`, among others); Hugging Face router
  `deepseek-ai/DeepSeek-V4-Flash-0731:deepinfra` works (2.7 s, 406 tokens in, 86 out) and so does
  `openai/gpt-oss-120b:deepinfra` (1.4 s, 240 in, 50 out), both with a correct calculator tool call; Gemini,
  Ollama and OpenAI skipped (no key, not enabled, not allowed).
* 2026-12-17, `run_criteria.py --positions 1,2` on Animesh's laptop (`criteria.py` 2026-12-17a, no OCR),
  development notices 1 (VA elevator inspection, SDVOSB set-aside) and 2 (TSA janitorial, total small
  business): notice 1: 175 passages, 98 candidates, 19 calls, 47 rows proposed, 17 dropped (quoted words
  not in the passage), 30 kept, 25 rows after merging (2 of them code's), 288.1 s, 47,911 tokens in and
  57,721 out; notice 2: 92 passages, 29 candidates, 6 calls, 32 proposed, 3 dropped, 29 kept, 23 rows,
  175.8 s, 14,372 in and 21,986 out. 25 calls in all (Claude had said 10 to 20), 24 by DeepSeek-V4-Flash and
  1 by gpt-oss-120b after a rate limit; 463.9 s (7 min 44 s; Claude had said 10 to 20 minutes); at most
  $0.0181 at the prices of 2026-11-23 (all tokens at DeepSeek's price; Claude had said "well under a cent").
  Output tokens were more than input tokens (79,707 against 62,283): DeepSeek's reasoning.
  Claude's check of every row against the documents:
  * Right and useful: the set-aside and SAM rows; "Offeror must complete and return the signed SF 1449";
    the VA limitations-on-subcontracting certificate; QEI certificates for the inspectors (key personnel);
    three past-performance references within three years, threshold 3; notice 2's $22.0 million size
    standard (threshold 22.0, scale million), its seven Technical Statements and its "Past Performance must
    not be evaluated as Unacceptable"; notice 1's rule that the inspector may not hold the maintenance
    contract (third-party independence), found in amendment 0005.
  * Wrong or weak: a table-of-contents line quoted as a criterion (the title of 52.240-90 from the contents
    page); clause titles alone ("SYSTEM FOR AWARD MANAGEMENT—MAINTENANCE", "52.219-6") with Notes saying
    what the clause requires, from the model's knowledge; Documents asked "Completed FAR 52.212-3" that no
    passage asks for; a quote cut at its dash ("the offeror certifies that—"); the same condition in 2 or 3
    rows (the SF 30 acknowledgment of amendments, the 852.219-75 certificate, SAM registration); 52.240-90's
    paragraphs as 5 rows.
  * Missed: notice 1's Capability Statement ("Failure to provide sufficient information will result in the
    quote being considered not technically acceptable"), whose quote crosses the page furniture "Combined
    Synopsis/Solicitation Notice / Page 2 of 3" and the cut between two passages; notice 1's size standard
    printed on the SF 1449 ("SIZE STANDARD: ... $22 Million"). Code kept no list of what it dropped, so
    the 17 drops of notice 1 cannot be read: they are now kept.
  * Headings: 62 of notice 1's 175 passages were under "11 THIS ITEM ONLY APPLIES TO AMENDMENTS OF
    SOLICITATIONS" (block 11 of the SF 30 taken for a heading), including the statement of work inside
    amendment 0005 ("3. Scope of Services", "8. Requirements and Tasks" were missed: title case); notice 1's
    52.240-90 statements were under "E.3 BASIS FOR AWARD" because "E.5 52.240-90 ..." was not recognised;
    notice 2's description numbers its paragraphs from (ii), its first paragraph unnumbered, and its Word
    form's "FAR 52.204-24 ..." was not recognised. Notice 2's quote form names "New Orleans International
    Airport (MSY)" in its Quoter Confirmation, although the notice is for Pensacola (PNS): the solicitation's
    own text, which the app quotes as written.
* 2026-12-17, `passages.py` and `criteria.py` changed for these (zip18; the rules are in their headers):
  standard-form pages, title-case numbered headings, a clause after a paragraph number or "FAR", contents
  entries wrapped onto two lines, lists of clauses and numbered lists of names, long synopsis paragraphs;
  page furniture left out when a quote is checked, a quote allowed across the cut to the next passage of the
  same file; dropped rows kept with why; better merging (D13). On round 2's development notices (Claude's
  workspace, no OCR): 3,283 passages, 2,769 (84.3 %) under a heading (section 551, standard form 141,
  clause 544, numbered paragraph 1,514, synopsis 19, none 514), against 3,349 and 2,883 before. Counted
  once per notice, 211 heading labels went (form blocks, contents entries, clause-list lines, price-table
  rows) and 131 came (title-case headings, clauses after a paragraph number, the forms, synopsis paragraphs). Replaying the 59 rows kept in the first run through the new merging (no
  model call; one of notice 1's quotes crosses a passage cut and was not placed by the replay): notice 1's 25
  rows become 16, notice 2's 23 become 20. Notice 1 now has 226 passages and 112
  candidates (18 batches); notice 2 has 103 and 33 (6 batches).
* 2026-12-17, `run_criteria.py --positions 1,2` on Animesh's laptop, second run (`criteria.py` 2026-12-17b,
  zip18): `passages_report.py` gave exactly the totals of Claude's workspace (3,283 passages, 2,769 under a
  heading; section 551, form 141, clause 544, numbered 1,514, synopsis 19, none 514), and the run the
  predicted 226 passages, 112 candidates, 18 calls (notice 1) and 103, 33, 6 (notice 2). But
  `deepseek-ai/DeepSeek-V4-Flash-0731:deepinfra` answered only 1 of the 24 calls: 22 were refused with "Error
  code: 400 - The requested model 'deepseek-ai/DeepSeek-V4-Flash-0..." (the message cut by `llm.py`) and one
  timed out (504), and `openai/gpt-oss-120b:deepinfra` answered them. Earlier the same day the same model had
  answered 24 of 25 calls, and DeepInfra's model page still lists it (seen 2026-12-17): a refusal for a time,
  cause unknown.
  So this run measures mostly gpt-oss-120b, not the main model, and is not compared with the first run.
  Notice 1: 51 proposed, 13 dropped, 38 kept, 23 rows, 230.2 s, 45,803 tokens in and 8,625 out; notice 2: 40,
  8, 32, 24 rows, 110.2 s, 15,628 in and 5,829 out; 340.4 s in all; between $0.0049 (all at gpt-oss-120b's
  price) and $0.0063 (all at DeepSeek's).
  * Of the 21 dropped rows, 18 were rightly dropped: gpt-oss-120b left out or added words without "..."
    ("FAR 52.204-10" where the passage has "52.204-10" in a list; a parenthesis left out), joined the
    checkbox lines of a form, or named a passage that does not hold the quote (one found only in a passage
    of another batch). 3 were code's fault: a non-breaking hyphen (U+2011) in "third‑party" and
    "service‑disabled" (now read as a hyphen), and a quote that is in another passage of the same batch (P203
    for P201; now kept there). The inspector-independence rule of amendment 0005 was one of the 3.
  * Notice 1's 21 model rows: 10 right (SF 30 acknowledgment, SAM, the 852.219-75 certificate, QEI
    certificates, the $22 Million size standard now found on the SF 1449, certified SDVOSB listed by SBA,
    signed SF 1449, the Capability Statement now found, past performance, 52.240-90 with 3 more parts);
    6 duplicates (the QEI row again under another kind, the SDVOSB certification three more times, "NAICS:
    238290" beside code's NAICS row, the SF 30's block E); 5 not criteria (calibration certificates "upon
    request", training certificates, a rule for subcontractors, the 50 % subcontracting limit as a duty, the
    72-hour disclosure of 52.240-90).
  * Notice 2's 22 model rows: 14 right; 3 not criteria (insurance certificates sent to the airport after
    the award, the 52.228-5 title, escorts and site access); 5 disclosures that 52.204-24 asks for only if the
    offeror answers "does". Missed against the first run: 2 of the 7 Technical Statements, the cleaning
    schedule to fill in, the Quoter Confirmation.
* 2026-12-17, changed for these (zip19, `criteria.py` 2026-12-17c): the hyphens, the quote kept in another
  passage of its batch, merging across kinds for alike words, disclosures joined to their representation,
  set-aside sentences of one clause merged, two more "NOT criteria" lines in the prompt (staff duties during
  the work, rules for subcontractors; disclosures that belong to a representation) and "never add a word
  such as FAR". `run_criteria.py` now first asks the main model alone for one word and shows its full error,
  and stops, as it does after a notice that a backup model answered in part, unless `--allow-fallback`:
  development runs measure one model (D7). Replaying the second run's kept rows through the new merging (no
  model call): notice 1's 23 rows become 20, notice 2's 24 become 19.
* 2026-12-17, `run_criteria.py --positions 1,2` on Animesh's laptop, third run (`criteria.py` 2026-12-17c,
  zip19): the one-word check passed and DeepSeek-V4-Flash answered all 24 calls. Notice 1: 44 proposed, 7
  dropped, 1 moved, 37 kept, 18 rows (2 of them code's), 273.3 s, 47,736 tokens in and 49,984 out; notice 2:
  30, 2, 7 moved, 28 kept, 21 rows, 120.5 s, 16,179 in and 22,529 out; 393.8 s in all (6 min 34 s); $0.0169
  at the prices of 2026-11-23, plus the one-word check. Against the first run with the same model (zip17):
  drops 17 of 47 and 3 of 32 then, 7 of 44 and 2 of 30 now; rows 25 and 23 then, 18 and 21 now.
  Claude's check of every row against the documents:
  * Notice 1's 16 model rows: 13 right (the SF 30 acknowledgment once, with the 6 other amendments in its
    Notes; the SDVOSB set-aside sentence; SAM and SBA certification; the signed SF 1449; "OFFEROR TO COMPLETE
    BLOCKS 12, 17, 23, 24, & 30"; the 852.219-75 certificate; the Capability Statement, with its "not
    technically acceptable"; QEI certificates; three references within three years; listed in the SBA
    certification database; small under the NAICS size standard; the SDVOSB representation; 52.240-90 with 5
    more parts); 1 duplicate (the amendment acknowledgment again in the offer instructions, marked
    "mandatory No ... Conditional on amendments being issued", although 7 amendments were issued); 2 weak
    ("FAR 52.212-3 AND 52.212-5 ARE ATTACHED.", and unit prices rounded to the nearest hundredth, a
    formatting rule). Missed: the "$22 Million" printed on the SF 1449 (its quote joined form lines that are
    apart in the text, rightly dropped) and the inspector-independence rule of amendment 0005 (not proposed).
  * Notice 2's 19 model rows: 18 right (all 7 Technical Statements, now; the technically-acceptable standard
    of the cleaning schedule; the staff numbers and frequencies to fill in, under the kind "other"; the
    Quoter Confirmation; the 52.204-26 representation; the rest as before), 1 weak (3052.209-70, a rule on the
    Government, with Notes drawn from it). Missed: the 52.209-2 and 52.204-24 representations, both quoted
    without the form's check boxes ("It is, is not" for "It ☐☐ is, ☐☐ is not") and so dropped: code's
    fault, now fixed.
  * All 9 dropped rows were checked: 6 rightly dropped (form lines joined, a clause list in columns, an
    SF 30 line with its "is not, X" left out); 3 were code's fault: the 2 check boxes, and a 52.240-90 quote
    crossing a web address broken at a hyphen ("resource-" at a line end, "center/..." on the next).
* 2026-12-17, changed (zip20, `criteria.py` 2026-12-17d): check boxes count as spaces in the quote check,
  and a hyphen at a line end before a small letter joins the lines;
  the moved rows are listed in the `.txt`, as the dropped ones are (8 moved in this run could not be
  read).
* 2026-12-18, `run_criteria.py --positions 3,4,5,6,7,8 --ocr` on Animesh's laptop (`criteria.py`
  2026-12-17d, zip20; run in the evening of 2026-12-17 or the morning of 2026-12-18, after the refusal of
  2026-12-17 about 19:20, whose full message was "The requested model 'deepseek-ai/DeepSeek-V4-Flash-0731' is
  not supported by provider 'deepinfra'"): DeepSeek answered all 59 calls (20, 8, 5, 15, 2, 9). 174 rows
  proposed, 51 dropped (29 %), 123 kept, 99 rows after merging (11 of them code's); 1,283.1 s (21 min 23 s);
  153,114 tokens in and 229,408 out, $0.0505 at the prices of 2026-11-23 (Claude had said about 4 cents and
  15 to 20 minutes). OCR added passages to notices 4 (62 to 70) and 6 (81 to 215); Tesseract printed
  "Image too small to scale!!" and "Line cannot be recognized!!" once, on a tiny image of notice 4. One reply
  of notice 3 was cut off and its batch split (20 calls for 18 batches).
  Claude's check of the 88 model rows against the documents: 42 right, 7 duplicates, 39 weak or not criteria.
  Per notice (right / duplicate / weak): 3: 10 / 3 / 11; 4: 9 / 3 / 6; 5: 3 / 0 / 1; 6: 10 / 1 / 7; 7: 3 / 0 /
  8; 8: 7 / 0 / 6. The weak rows were mostly of four sorts: 14 lines that only name a clause in a list (most
  of notice 7's rows, the OCR'd Section K lists of notice 6, which D13's own rule let in); 12 extra rows from FAR
  52.212-1(b)'s standard list of what an offer must show (7 rows each in notices 3 and 8, where 1 would do); 6 general warnings
  that an incomplete offer will be removed (notice 4); formatting and validity rules (PDF only, quotes valid
  60 days, the price schedule's form).
  Right and useful, among others: notice 3's insurance certificate with its amounts, required before award;
  notice 3's SDVOSB rule naming SBA certification or an application by 2023-12-31; notice 6's 1250 size
  standard and its Authorized Distributor Letter from the manufacturer; notice 8's security clearance and the
  Incident Command training of its role players; notice 4's fill-in clauses and blocks.
  Missed: the size standards printed on the SF 1449 of notices 3 and 4 ("$19 Million") and 5 ("USD
  40,000,000.00"), whose label and value a PDF of the form puts up to about 200 characters apart, with other
  boxes between (the model's "SIZE STANDARD: $19 Million" was dropped); notice 5's "The event venue must be
  at a location within 20 miles of 32806 Orlando, FL." (a candidate passage; not proposed).
  Faults found in code: `mask()` printed DFARS clause numbers such as 252.225-7066 as "[phone]"; notice 6's
  "Size Standard is 1250" was given the unit "employees", which the quote does not show (D3: a number without
  a unit gives Unclear); a representation and its disclosure merged only when the representation came first
  (notice 4's 852.219-75); notice 3's "C.18 52.219-27 NOTICE OF SET-ASIDE FOR, OR SOLE-SOURCE AWARD TO," was
  not a heading (it ends with a comma), so the passages after it carried C.17's; table rows such as notice 8's
  "1.4.10 Identification    Return within 14 days ..." were headings.
  Open point: the quote check keeps a contracting officer's name if a model quotes one (an SF 1449 block of
  notice 5 holds one beside "SIZE STANDARD:"); `mask()` hides e-mails and phone numbers only. The results
  files are git-ignored and stay on Animesh's laptop; a check for names is still to be decided.
* 2026-12-18, changed (zip21, `criteria.py` 2026-12-18a, `passages.py`): D13's rule on clause lines narrowed: a
  line that only names a clause is a criterion only for a set-aside, a size standard or SAM registration (it
  then merges into the row in words); others are dropped ("only names a clause"); 52.212-1(b)'s list is one
  row ("N more items of the same list of what an offer must show"); the prompt adds that general warnings,
  file types and quote validity are not criteria, and that a required location ("within 20 miles of ...") is;
  a form's "LABEL: value" quote is kept as "LABEL: ... value" when the value is within 500 characters after
  the label; a unit the quote does not show is left out, with a note; DFARS numbers are no longer masked; a
  representation and its disclosure merge in either order, the representation kept; numbered headings with a
  wide gap or a "|" are text, and a numbered clause heading may end with a comma. Round 2's development
  notices without OCR: 3,279 passages, 2,760 under a heading (section 551, form 141, clause 544, numbered
  1,505, synopsis 19, none 519). Replaying this run's rows of notices 3, 5, 7 and 8 (those that need no OCR)
  through the new dropping and merging, with no model call: 26 rows become 18, 6 become 5, 12 become 6, 15
  become 9.
* 2026-12-18, `run_criteria.py --positions 3,4,5,6,7,8 --ocr` again (`criteria.py` 2026-12-18a, zip21):
  `passages_report.py` gave exactly Claude's totals; DeepSeek answered all 57 calls (18, 8, 5, 15, 2, 9). 88
  rows proposed (174 in the run before), 16 dropped (18 %), 72 kept, 61 rows (11 code's); 941.2 s (15 min 41
  s); 157,870 tokens in and 150,230 out, $0.0365 (Claude had said about 60 calls, 20 to 25 minutes and about 5
  cents). No row was dropped as "only names a clause": the model followed the new prompt.
  Claude's check of the 50 model rows: 39 right, 5 duplicates, 6 weak (against 42, 7 and 39 of 88 before).
  Per notice (right / duplicate / weak): 3: 11 / 2 / 3; 4: 5 / 1 / 1; 5: 4 / 0 / 1; 6: 9 / 1 / 0; 7: 3 / 0 / 1;
  8: 7 / 1 / 0. Found now: notice 3's "SIZE STANDARD: ... $19 Million" (the form rule), its wheelchair-
  transport experience narrative, notice 5's venue within 20 miles (threshold 20, miles), notice 8's
  "Size Standard: $16,500,000.00"; 52.212-1(b)'s list is one row (notice 8). Still weak: PDF only and the
  price schedule's form (notice 3), the SF 1449's set-aside box without its tick (notice 5).
  Lost against the run before (the same model, other answers): notice 8's Incident Command training of its
  role players, notice 4's acknowledgment of amendments in B.1, notice 6's location of work and plan of action
  (its quote taken from an OCR'd copy whose words differ, and rightly dropped).
  Faults found in code: notice 4's "NAICS: 238220 ... SIZE STANDARD: $19 Million" was dropped (the form rule
  did not apply to a quote with "..."), and its "SUB-CONTRACTORS UEI" (a hyphen at a line end before a
  capital); notice 3's JV certification took "3 more parts of 52.212-1", because 52.212-1 counted as a
  provision to sign; notice 5's "1.3 The on-site representative is responsible for ..." was a heading (a
  numbered sentence wrapped at the line end). Notice 5's size standard ("USD 40,000,000.00") is in the next
  passage, apart from its label; the model quoted the label alone, rightly dropped.
* 2026-12-18, changed (zip22, `criteria.py` 2026-12-18b, `passages.py`): those four faults. Round 2's
  development notices without OCR: 3,238 passages, 2,716 under a heading (section 551, form 141, clause 546,
  numbered 1,459, synopsis 19, none 522); headings such as "5.6 Task 6, EXEVAL Ambulance Support Services:
  Provide ..." are now cut at the colon.
* 2026-12-18, `run_criteria.py --positions 9,10,11,12,13,14 --ocr` (`criteria.py` 2026-12-18b, zip22), the
  first run on development notices the checker had not been changed for: DeepSeek answered all 127 calls (7,
  13, 12, 18, 31, 46; Claude had counted 126 without OCR). 195 rows proposed, 39 dropped (20 %), 156 kept, 116
  rows (10 code's); 1,654.1 s (27 min 34 s); 345,055 tokens in and 327,875 out, $0.0797 (Claude had said 35
  to 45 minutes and about 8 cents).
  Claude's check of the 106 model rows: 63 right, 18 duplicates, 25 weak (59 % right, against 78 % on the
  notices tuned before: as expected, lower on new notices). Per notice (right / duplicate / weak): 9: 2 / 0 /
  0; 10: 5 / 1 / 2; 11: 6 / 1 / 1; 12: 5 / 0 / 1; 13: 20 / 5 / 12; 14: 25 / 11 / 9.
  Right and useful, among others: CMMC status in SPRS and the CMMC unique identifiers (notice 10); the
  approved-source rule (Screening Analysis Worksheet Form 761 or 762, notice 12); the OCI certification, the
  exclusivity between the BOIAS and Base Operations contracts and the key personnel's 22 GFEBS roles (notice
  13); ten years of commissioning experience, the BCxA Certified Commissioning Firm credential, the mandatory
  pre-proposal meeting and EMR below 1.0 (notice 14, a non-FAR subcontract of Fermilab's operator).
  Duplicates: notice 14's forms named one by one beside the checklist that names them all (7 rows), notice
  13's OCI certification 3 times and its key personnel resumes 3 times. Weak: boilerplate of 52.209-1 qualification requirements (4 rows, notice 13),
  general warnings, representations that do not bear on eligibility (WOSB status under an SDVOSB set-aside),
  insurance to carry after award.
  Missed (dropped by code's faults): notice 10's size standard (its label "NORTH AMERICAN INDUSTRY
  CLASSIFICATION STANDARD (NAICS):" split over 4 lines, longer than 40 characters), notice 12's "CMMC Level 2
  (Self)" (a running footer with its page number, "2/10", inside the quote), notice 12's CMMC eligibility
  sentence and notice 10's required CMMC level (ligatures "ﬁ" in "afﬁrmation", "Ofﬁcer"). Notice 13's "up to
  three (3) ... past performance references" got threshold 3, a maximum read as a minimum. Notice 11's
  "4 more parts of 5652.204-9006" grouped representations 3 pages apart under a heading that ran on for 24
  passages; notice 11's two size-standard rows ("USD 16,500,000.00", "$16.5 million") did not merge.
* 2026-12-18, changed (zip23, `criteria.py` 2026-12-18c, `passages.py`): text NFKC-normalised for the quote
  check; form labels up to 70 characters and split over lines; running footers found with their digits
  blanked; a maximum threshold left out, with a note; thresholds compared with their scale; provision parts
  grouped only within 4 passages; merging repeated until stable; general warnings dropped. Passages and
  headings of round 2's development notices are unchanged (3,238 and 2,716); 1,306 passages now have a
  quotable text (1,148 before). Replaying this run's rows through the new dropping and merging, with no model
  call: notice 11's 10 rows become 9, notice 13's 39 become 37, notice 14's 46 become 39; notices 9, 10, 12
  unchanged.
* 2026-12-18, round 3 made (`pool.py`, 2 requests): window 12/16/2026; ptype=o 240 and ptype=k 302 notices;
  80 of earlier rounds left out; 88 candidates (candidates.json SHA-256 e62adf425b2d8a5bcb738904ca527aae01f811a0edf3476fc896d8fef12da528);
  0 development, 10 held out (held-out IDs SHA-256 192ec3a751a27e607107334c559d2d54e637dd18ad53ff655739a86020fb97b6),
  10 reserves; held out by PSC letter: 5 J, 1 M, 1 N, 1 V, 1 W, 1 D; `--offline` reproduced it. Round 3's 49
  attachments fetched (90,039,383 bytes; 39 PDF, 6 Word, 2 PowerPoint, 2 Excel). 8 descriptions of round 2's
  development notices 9 to 16 fetched (8 requests); waiting: development 17 to 20 (4), round 2's held out (10),
  round 3's held out (10).
* 2026-12-18, `run_criteria.py --positions 15,16,17,18,19,20 --ocr` (`criteria.py` 2026-12-18c, zip23; notices
  15 and 16 now with their descriptions): DeepSeek answered all 78 calls (2, 2, 8, 9, 8, 49; Claude had
  counted 76). 165 rows proposed, 25 dropped (15 %), 140 kept, 76 rows (9 code's); 1,352.6 s (22 min 33 s);
  216,092 tokens in and 248,456 out, $0.0577.
  Claude's check of the 67 model rows: 43 right, 10 duplicates, 14 weak (64 %). Per notice (right / duplicate
  / weak): 15: 2 / 0 / 0; 16: 3 / 1 / 0; 17: 4 / 1 / 3; 18: 10 / 1 / 0; 19: 6 / 1 / 0; 20: 18 / 6 / 11.
  Right and useful, among others: notice 18's FAA Part 145 certification, ISO 9000 or an accepted quality
  system, 50 % of the work at the firm's FAA-certified facility and the Coast Guard's capability approval;
  notice 19's letter from the software maker naming the vendor an authorized reseller (from the Q&A
  amendment); notice 20's 5 years of experience with the analytical tool. Notice 16's "up to three (3)
  previous contracts" kept no threshold, with the new note. Notice 18's "52.219-6 Notice of Total Small Business
  Set-Aside" is a line of a clause list in a sole-source repair whose record names no set-aside: quoted as
  written; the Writer must show such a conflict with the notice's record.
  The quote check stopped one wrong reading: notice 20's model rows "SET ASIDE: 100.00 % FOR WOMEN-OWNED
  SMALL BUSINESS" were dropped; the SF 1449's X is beside SMALL BUSINESS, and the WOSB box is a column apart.
  Missed: notice 17's size standard on its SF 1449 (not proposed); notice 20's "HR/OE will need companies that
  own the tool and can perform any needed customizations without referring to a third-party", which is only
  in a two-column Q&A table that the PDF reader joined line by line (dropped). Faults: notice 20's pages that
  name "Standard Form 312" in a provision were taken for form pages; one of notice 20's notes was written in
  Chinese; notice 20's "within the last five (5) years" got threshold 5 years; notice 18's group "5 more parts of
  52.222-52" carries the wrong clause, because a heading ran on (not fixed).
* 2026-12-18, changed (zip24, `criteria.py` 2026-12-18d, `passages.py`): the column-by-column reading for
  the quote check, notes in other languages left out, a period's number no longer a threshold, form pages
  need a form's printed marks. Round 2's development notices without OCR, with the descriptions of notices 1
  to 16: 3,252 passages, 2,721 under a heading (section 551, form 128, clause 557, numbered 1,464, synopsis 21,
  none 531).
* 2026-12-18, `fetch_documents.py --round 2 --max-requests 10` run on 18 December, not after the 05:30 IST
  reset of 19 December: the day's 10 requests were already spent, so its 1 request got 429 and stopped.
  Development notice 17's description is marked "failed (429)", which is asked again on the next run (429 is
  not a lasting failure); 18 to 20 and round 2's 10 held out still wait. Nothing else changed.
* 2026-12-18, `run_criteria.py --positions 1..20 --ocr` (`criteria.py` 2026-12-18d, zip24; descriptions of notices
  1 to 16, not 17 to 20). A first start was cut when the laptop went to sleep: notice 2's sixth call failed on
  every provider and was answered after 1,848 s by Groq's gpt-oss-20b; the fallback check stopped the run as
  meant. The second start ran all 20 notices on DeepSeek only: 296 calls (Claude had said about 280); 578 rows
  proposed, 70 dropped (12 %), 508 kept, 329 rows (34 code's); 3 quotes moved; 4 replies cut off and asked
  again in halves; 4,545.1 s (75 min 45 s; Claude had said 80 to 90 minutes); 811,948 tokens in and 831,665
  out, $0.1984 (Claude had said about $0.18). Passages with OCR: 3,452 (notice 4 gives 70 on the laptop and 69
  in Claude's workspace: Tesseract versions).
  Claude's check of the 295 model rows: 195 right, 65 duplicates, 35 weak (66 %). Per notice (right /
  duplicate / weak): 1: 9/6/0; 2: 15/1/0; 3: 11/7/0; 4: 6/3/1; 5: 4/0/2; 6: 9/1/2; 7: 4/0/0; 8: 6/2/4; 9: 4/2/1;
  10: 6/3/1; 11: 8/1/0; 12: 7/2/1; 13: 21/20/11; 14: 34/8/4; 15: 2/0/0; 16: 2/1/0; 17: 5/0/1; 18: 10/2/0;
  19: 7/1/1; 20: 25/5/6. (Judged again from the start; not comparable row for row with the earlier checks.)
  Weak: SF 1449 block 28 ("CONTRACTOR IS REQUIRED TO SIGN THIS DOCUMENT ...") quoted where its box is not
  marked (notices 6, 9, 13, 17, 20; only notice 4 marks it); Section I's post-award rerepresentations (notice
  13, 3 rows); fragments ("If an offeror fails to provide the certification", "execute the certification in
  paragraph (k)(1) ..."); boilerplate that does not apply (52.209-1 qualification, a nonmanufacturer size rule
  in a services buy, a size-standard blank "_______"); role players' physical conditions (notice 8, 4 rows);
  "references upon request"; a permission ("Bids will be accepted from vendors with worldwide portfolios").
  Duplicates: notice 13's OCI certification and exclusivity (8 rows), the set-aside stated again in the
  documents, the size-standard sentence beside its number, the 852.219-75 certificate twice (instructions and
  clause), the parts of 52.212-3 in both copies of notice 20's solicitation.
  Missed through code's faults: SAM registration in notices 4, 5 and 8 (clause-list lines whose title wraps
  past the date column failed the quote check); notice 14's "three-year OSHA safety record equal to or less
  than 85%" and notice 12's CMMC unique identifiers (the quote starts at the end of the passage before).
  Other faults: clause headings carried on past "(End of provision)" (notice 2's quoter confirmation under
  3052.209-70, notice 11's rows under 5652.204-9006, notice 18's rows under 52.222-52 and 52.247-64, notice 20's
  pricing under 52.204-7); dated clause titles ("52.225-2 Buy American Certificate   OCT 2022") never taken as
  headings; passage ids in the model's notes ("see P453"); "also in" notes with raw line breaks or cut in a
  word, and one note twice; numbers in representations given as thresholds ("exceed $7 million", "$700,000").
  A correction: notice 17's SF 1449 prints "SIZE STANDARD:" with no value, so nothing was missed there (the
  2026-12-18 entry above said it was).
* 2026-12-18, changed (zip25, `criteria.py` 2026-12-19a, `passages.py`): a clause's heading ends at "(End of
  provision)" or "(End of clause)", and a clause heading never sits inside another; a clause title ending with
  its date is a heading when its "(a)" follows within 4 lines before any other clause line or heading; the quote
  check also joins the passage before, and reads a clause list without its date column (with the raw text, as
  "(DEVIATION)" repeated on 3 pages is not page furniture there); a hyphen at a line end after a digit joins,
  and "Management- Registration" reads as "Management-Registration"; SF 1449 block 28 is kept only when its box
  shows an X; a representation's number goes to Notes ("says when the representation applies"); passage ids
  in notes become places; notes joined once each, "also in" text cut at a word; set-aside rows naming the same
  program merge (two different programs stay apart, a conflict to show); a size-standard sentence merges into
  the row with the number; a representation that names a clause merges with one under that clause's heading.
  Round 2's development notices without OCR: 3,360 passages, 2,789 under a heading (section 541, form 128,
  clause 637, numbered 1,462, synopsis 21, none 571). Replaying this run's rows and dropped rows through the
  new code, with no model call: 329 rows become 301; registration rows come back in notices 4, 5 and 8,
  notice 14's OSHA rate and notice 12's CMMC identifiers come back, 5 block-28 rows drop.
* 2026-12-19, `fetch_documents.py --round 2 --max-requests 10` after the 05:30 IST reset: 10 requests, the
  descriptions of development notices 17 to 20 and of 6 of round 2's held out. Waiting: 4 of round 2's held
  out and round 3's 10.
* 2026-12-19, the Phase 2 baseline: `run_criteria.py --positions 1..20 --ocr` with zip25 (`criteria.py`
  2026-12-19a) and the descriptions of all 20 notices. DeepSeek only, 297 calls; 585 rows proposed, 64 dropped
  (50 quotes not in the passage, 8 SF 1449 block 28 not marked, 3 only naming a clause, 3 general warnings),
  521 kept, 318 rows (34 code's); 3 quotes moved; 5 replies cut off and asked again in halves; 4,732.9 s
  (78 min 53 s; Claude had said about 80); 813,889 tokens in and 882,251 out, $0.2076 (Claude had said about
  $0.20). Passages with OCR: 3,583 (notice 4: 72 on the laptop, 71 in Claude's workspace, as before).
  Claude's check of the 284 model rows: 192 right, 58 duplicates, 34 weak (68 %; 2026-12-18: 66 %). Per
  notice (right / duplicate / weak): 1: 9/2/0; 2: 17/2/0; 3: 8/3/5; 4: 6/3/1; 5: 5/0/1; 6: 11/1/1; 7: 4/0/0;
  8: 6/1/4; 9: 4/2/0; 10: 6/0/1; 11: 7/0/0; 12: 8/2/1; 13: 19/16/8; 14: 29/8/7; 15: 1/0/0; 16: 3/1/1;
  17: 5/1/1; 18: 13/4/1; 19: 6/0/0; 20: 25/12/2.
  What zip25 did: no block-28 row is left; set-aside rows went into the record's row (notices 1, 2, 3, 6, 8,
  11, 15, 19); the 852.219-75 certificate is one row in notices 1, 3 and 4; the size sentence went with its
  number; no "under" label carries past "(End of provision)" (notices 2, 11, 18, 20); notice 10's document
  says "issued as a total small business set aside" while its record says SDVOSB, and the two stay apart.
  New finds from the descriptions: notice 17's OEM or authorised-reseller letter, notice 18's $40 million size
  standard and its OEM-parts condition. New in this run: notice 11's "Vendors must be SOCOM approved".
  Weak: boilerplate that does not fit the buy (notice 3's clearance, US-location and training rules, 52.209-1,
  a nonmanufacturer size rule); SDSTA's insurance checklist for its Risk Manager (notice 14, 5 rows); Section I
  rerepresentations (notice 13, 3 rows); role players' physical conditions (notice 8, 4 rows); fragments
  ("certifies to...", "indicate which option applies by checking one of the following boxes:"); format rules
  (PDF only, a redacted copy, no price in the technical proposal).
  Code's faults: notice 5's "52.204-7 System for Award Management- Registration." named the wrong passage and
  the search of the batch did not use the clause-list reading, so no registration row; notice 20's Buy
  American row took a note of the SF LLL row merged into it ("Applies only if there are registrants who made
  lobbying contacts"). Model variance: rows found on 18 December and missed now (notice 14's OSHA rate and
  52.209-5, notice 20's proprietary databases), some because the model corrected the document's spelling
  ("similiar" quoted as "similar") or quoted a form without its boxes. Notice 20 closed on 18 December 2026,
  as its description says: the Scout must leave out closed notices (Phase 5).
* 2026-12-19, changed (zip26, `criteria.py` 2026-12-19b): a quote not in the passage the model named is
  looked for in the rest of its batch with every check of `to_row` (clause lists included), preferring the
  passage that holds it by itself; when a representation takes the place of another part of its provision,
  only that part's "also in" notes are kept.
* 2026-12-19, Phase 3 begun (zip27): `company_profile.py` (D3 fixed; Excel template and JSON, checked by sheet,
  row and field, never a value), `profiles\firm_a.json`, `firm_b.json`, `firm_c.json` (D7's three invented
  firms: A an established small firm with ISO 9001, CMMC Level 2 and a Bluebeam reseller letter; B a certified
  SDVOSB; C the near misses: receipts of $22.6 million, not small under 561720, SDVOSB applied for, contracts
  just outside a three-year window, SAM.gov registration expiring on 2027-01-10, ISO 9001 lapsed, CMMC Level
  1), `matching.py` (code checks by kind; the similarity of past work is left as Unclear until a judge is
  added, as in project 5) and `run_matching.py` (development notices by position, no request, no model call).
  Tried in Claude's workspace on the baseline's rows rebuilt from the 20 `.txt` files, with every notice
  checked as of 2027-01-15 (the laptop uses each notice's own response deadline): firm A 59 Met, 7 Not met,
  89 Unclear, 98 Declare, 61 To submit, 4 Not applicable of 318 rows. The Unclear rows are mostly conditions
  code does not check (18), NAICS codes A states nothing for (20: A is not in those industries), staff (15),
  insurance (7) and similarity (6). These numbers are a trial, not a measure: the verdicts are not yet
  checked against the documents.
* 2026-12-19, `run_matching.py` on the laptop (zip27; each notice checked as of its own response deadline, 16
  December 2026 to 26 February 2027): firm A 59 Met, 7 Not met, 89 Unclear, 98 Declare, 61 To submit, 4 Not
  applicable; B 52, 6, 97, 98, 61, 4; C 37, 16, 102, 98, 61, 4 (318 rows each). Claude checked every verdict
  against the row's quote and the three profiles. Faults: notice 14's contracting officer's e-mail was
  printed in the matching report (the report did not mask, as `run_criteria.py`'s does); 11 false Met:
  notice 14's "three (3) completed projects within the past ten (10) years" of commissioning (A, B, C: any
  contract counted, ongoing ones too), notice 20's three references "for each subcontractor" (A, B, C: the
  firm's own contracts counted), CMMC rows that name no level (notice 12, C at Level 1 where the notice asks
  Level 2; notice 10, A and C), notice 1's "certified in by SBA in Small Business Search" (A and C: only the
  SAM.gov part checked); 3 wrong Not applicable (notice 13's exclusion of "An entity (including ... joint
  venture partners ...)" binds every offeror). Missed: notice 3's certification by "each partner to the joint
  venture" (Not applicable for a firm bidding alone), notice 2's DHS prohibition on inverted domestic
  corporations (the profile answers No), notice 1's QEI certificates (B's inspectors hold them), notice 4's
  SDVOSB listing (B Met, A Not met), notice 16's "projects ... successfully completed" (B and C have 2).
  Right, as meant: the near misses of C (receipts above $22 million, $19 million, $16.5 million and
  $12.5 million; SAM.gov lapsing before notice 13's deadline; CMMC Level 1 where Level 2 is asked), the SDVOSB
  set-asides (A Not met, B Met, C Unclear), notice 11's SOCOM approval, notice 14's BCxA credential.
* 2026-12-19, changed (zip28, `matching.py` 2026-12-19b, `run_matching.py`): the report masks e-mails and
  phones; every past-performance row needs the similarity judgement for Met (code counts contracts by date,
  role and "completed"; too few is Not met; enough is Unclear until judged), and a row asking years goes to
  the firm's age; a CMMC row that names no level takes the highest level any row of the notice names, and is
  Unclear for a firm holding CMMC when no row names one; another way to meet a certification is read only
  from "acceptable", "equivalent", "OEM", "or have" and "or ... approv(al)"; a licence row naming an acronym
  the profile's certifications or staff licences show (QEI) is Met; a registration row that asks for SBA's
  certification also checks the notice's set-aside program; Not applicable only for a row whose subject is a
  joint venture, not one listing joint venture partners among others, and also for a representation with
  no is / is not choice; a prohibition of kind "other" that a profile declaration answers No is Met.
  Replayed in Claude's workspace on the rows rebuilt from the `.txt` files with each notice's deadline: 26
  verdicts change, all of them those above; A 56 Met, 9 Not met, 91 Unclear, 97 Declare; B 53, 9, 94, 97;
  C 33, 19, 104, 97 (61 To submit and 4 Not applicable each).
* 2026-12-20, `run_matching.py` with zip28 on the laptop: firm A 56 Met, 9 Not met, 91 Unclear, 97 Declare; B 53,
  9, 94, 97; C 33, 19, 104, 97 (61 To submit and 4 Not applicable each): exactly the replay's counts, and the
  same 20 summaries.
* 2026-12-20, added (zip29, `similarity.py`, `matching.py` 2026-12-20a, `run_matching.py --judge`): the
  similarity judge, as in project 5. One call per notice and firm with past-performance rows (7 development
  notices have them, so 21 calls): the model reads the notice's title and those rows as quoted (e-mails and
  phones hidden) and each contract's description, never the client, value, dates or role, and answers
  similar / not similar / unclear with a reason; a missing or odd answer is unclear. Code then counts: enough
  judged similar gives Met, unless the row also asks for a similar size (no value to compare: Unclear); too
  few even counting the unclear ones gives Not met; otherwise Unclear. The report shows the work the judge
  read and each contract's judgement with its reason. Without --judge, no model call, as before.
* 2026-12-20, `run_matching.py --judge` with zip29 on the laptop: 21 calls, all answered by DeepSeek V4 Flash;
  10,188 tokens in and 9,186 out, about $0.0023. Firm A 56 Met, 17 Not met, 83 Unclear, 97 Declare; B 53, 14,
  89, 97; C 33, 23, 100, 97 (61 To submit and 4 Not applicable each). The 17 new Not met (8 for A, 5 for B, 4
  for C) are all past-performance rows that the judge's "not similar" decided, and they turned notices 2 (A, B),
  9 (A, B, C), 13 (B), 16 (A) and 20 (A, B, C) into No-bid. Claude's check of the 77 judgements: every one is
  a fair reading of the description against the work (the electrical inspection contract is unclear for
  elevator inspection and for MEP commissioning; janitorial and custodial are similar to janitorial). But 9 of
  the 17 Not met are wrong for reasons other than the judgement: notice 20 row 26 asks references "for each
  subcontractor" only "if subcontractors are proposed" (3), and notice 13 rows 13 and 29 ask "up to three", a
  maximum (6). Notice 2 rates quoters without relevant past performance as Neutral, so its Not met for A and B
  overstates too. Hence D15.
* 2026-12-20, changed (zip30, `matching.py` 2026-12-20b): D15; a past-performance row asking references "for
  each subcontractor" or "if subcontractors are proposed" is Unclear (the profile records no subcontractors);
  the evidence lists the contracts left out, with why (not as prime, not completed, ended before the period)
  and the judge's reading of each. Replayed in Claude's workspace with the laptop's 77 judgements: the counts
  and the 20 summaries are those of zip28 (A 56 Met, 9 Not met, 91 Unclear; B 53, 9, 94; C 33, 19, 104): with
  these firms the judge now changes no verdict, only the reasons shown.
* Open, 2026-12-20: a Not met by count can still overstate where a notice rates firms without past performance
  as Neutral (notice 2 row 16, firm C, which is No-bid there anyway on the size standard). The criteria step
  should keep such a sentence with the past-performance row; to do at the next criteria run.
* 2026-12-20, `run_matching.py --judge` with zip30 on the laptop: 21 calls, all answered by DeepSeek V4 Flash;
  10,188 tokens in and 8,248 out, about $0.0021. Firm A 56 Met, 9 Not met, 91 Unclear, 97 Declare; B 53, 9,
  94, 97; C 33, 19, 104, 97 (61 To submit and 4 Not applicable each), and the same 20 summaries as zip28:
  exactly the replay's prediction. The judgements in development notices 13 and 20 were the same as zip29's,
  contract by contract; only the reasons' wording changed.
* 2026-12-20, added (zip31, `matrix.py` 2026-12-20a, `run_matching.py --excel`): the matrix and its Excel
  file (D4, changed the same day), one per notice and firm, in results\matrices\, written over the last
  run's. No model call and no request. Written in Claude's workspace for the 60 pairs from the replayed rows
  and the laptop's judgements: every Summary agrees with its Why line, and no cell is a formula.
* 2026-12-21, `run_matching.py --judge --excel` with zip31 on the laptop: 21 calls, all answered by DeepSeek V4
  Flash; 10,188 tokens in and 10,091 out, about $0.0024; the same counts and 20 summaries as zip30. Claude
  checked two workbooks (development 1, firm B; development 13, firm A): six sheets, no formula, Summary and
  Why agree, the Sources hashes are the manifests'. Two display faults: Buyer repeated when the department
  and the agency are the same ("VETERANS AFFAIRS, DEPARTMENT OF / VETERANS AFFAIRS, DEPARTMENT OF"), and a
  threshold shown as "3 number"; both fixed in zip32. The judge gave development 13's contract 4 of firm A
  (administrative support) "unclear", where zip29 and zip30 gave "similar", with the same input and
  temperature 0: judgements can change from run to run, so a measurement keeps the judgements it measured.
  The Sources link is the API's uiLink (sam.gov/workspace/contract/opp/<id>/view); whether it opens without
  signing in is not checked yet.
* 2026-12-21, added (zip32): `writer.py` 2026-12-21a and `run_matching.py --write` (implies --excel; writes
  results\writer-r2-devNN.txt too); matrix.py's Buyer and threshold fixed, and the Memo and Questions and
  checks sheets. Tested with a stub in place of the model; not yet run with one.
* 2026-12-21, `run_matching.py --judge --write` with zip32 on the laptop: 81 calls (21 judge, 60 Writer), all
  answered by DeepSeek V4 Flash; 112,527 tokens in and 191,008 out, about $0.041. Verdicts and the 20
  summaries as zip31. Writer: 184 memo sentences kept, 39 dropped; 159 items by the model, 130 by code (289,
  every Unclear row); "no answer 0". In the three files Claude read (development 1, 13 and 20), 6 of the 9
  firm-notice pairs got no memo and no item at all from the model (1 C; 13 A, B, C; 20 A, C), with no error
  shown: the reply could not be parsed, most likely cut off at MAX_TOKENS 4000 (the Writer's calls averaged
  about 3,000 output tokens, reasoning included). The 13 kept sentences in those files are each supported by
  the rows they cite; two are worded beyond the rows: "The firm does not hold SDVOSB certification" (the row
  says the profile does not show it), and development 1 firm B's Not met put down to similarity, where code's
  reason is the count (2 contracts as prime in the period, 3 asked). The 11 items by the model are all checks
  for the firm, fair to their rows; none was a question for the contracting officer. Two sentences or items
  were lost to code's own limits: a citation range [R7-R18] was not read as citing rows, and "100" was not
  matched to the row's "100.00 %".
* 2026-12-21, Animesh opened the API's uiLink (sam.gov/workspace/contract/opp/<id>/view) in a private browser
  window: SAM.gov shows the notice without signing in. Its page shows the solicitation number (36C25727Q0027)
  as "Notice ID"; the matrix's Summary now labels the API's notice ID and the solicitation number so.
* 2026-12-21, changed (zip33, `writer.py` 2026-12-21b, `matrix.py` 2026-12-21b): MAX_TOKENS 16,000; a reply
  that cannot be read is an error, shown in the Memo sheet and the Summary and counted as "no answer"; the
  replies are saved as results\writer-r2-devNN-replies.json; citation ranges [R7-R18] read (60 rows at most);
  "100.00" counts as 100 in the small-number check; the prompt asks for "the profile does not show"; the
  Summary's Memo line says how many sentences were kept and dropped.
* 2026-12-21, `run_matching.py --judge --write` with zip33 on the laptop: 81 calls, all answered by DeepSeek V4
  Flash; 114,389 tokens in and 211,920 out, about $0.045. Verdicts and summaries as before. Writer: 247 memo
  sentences kept, 36 dropped; 284 items by the model, 5 by code (289); no answer 0. Every firm of development
  1, 13 and 20 got a memo and the model's items. Claude read all of them: the kept sentences rest on the rows
  they cite, and the items are fair to their rows, with 6 questions for the contracting officer in development
  13 (rows 4, 17 and 21: what "both contracts" means, whether past performance is evaluated for the
  lowest-priced offeror only, which supplies need qualification). Faults: (1) a sentence that repeated code's
  summary word for word was dropped as "says whether to bid", and with it development 1 firm B's only sentence
  on its Not met row; (2) three sentences say more than their rows, and no check caught them: "so it will not
  be active for award" (13 C, a registration that expires before the deadline: it can be renewed), "The firm's
  set-aside and registration status is confirmed" (20 C: the Met rows rest on the profile's statements), and
  "the profile only lists a Contract Manager ... and a Quality Control Manager" (13 A: it lists electricians
  too).
* 2026-12-21, changed (zip34, `writer.py` 2026-12-21c): a sentence may repeat code's summary word for word; one
  that says "is confirmed" or "verified" is dropped; the prompt asks for "the profile states", and for no
  predictions (an award, a renewal, an evaluation). The third fault ("only") is left to the reader: the check
  sees numbers, quotations and verdict words, not omissions.
* 2026-12-21, `run_matching.py --judge --write` with zip34 on the laptop: 81 calls, all answered by DeepSeek V4
  Flash; 117,864 tokens in and 248,564 out, about $0.052. Verdicts and summaries as before. Writer: 282 memo
  sentences kept, 21 dropped; 283 items by the model, 6 by code (289); no answer 0. Claude read development 1,
  2 and 14: 46 kept memo sentences and 53 items. Development 1 firm B's memo now explains its Not met row.
  The counts in the sentences are right (11 declarations in 2, 18 in 14; 13 rows to check for 14 B). Wrong or
  unsupported, and not caught: memo 1 C "only one similar contract" (its one contract in the period was judged
  not similar); memo 14 A "No-bid because of the unmet certification and the many unclear conditions" (only
  Not met rows make a No-bid); memo 14 B "none meeting the $100,000 commissioning scope" (no row gives the
  contracts' values) and "only two contracts within the past ten years" (the third is ongoing, left out as not
  completed); item 2 B row 12 "The profile does not show any past performance references" (it lists three).
  Caused by the checker: the prompt cut requirements at 600 characters, and two questions asked the
  contracting officer for the rest of a list "that appears to be truncated" (development 2, row 4); a sentence
  quoting code's summary in double quotation marks failed the quote check (the summary was not a source).
* 2026-12-21, changed (zip35, `writer.py` 2026-12-21d, `matrix.py` 2026-12-21c): the prompt gives every cell
  whole (a cell over 3,000 characters is cut and says so); code's summary is a source the memo may quote; a
  sentence that gives a No-bid a reason other than Not met rows is dropped, and so is one that calls a contract
  similar when no contract in the rows it cites was judged similar; the prompt asks for the profile only as the
  rows' evidence shows it, and never the value of the firm's contracts. The Memo sheet says that code cannot
  check everything a sentence means, and that where a sentence and the matrix differ, the matrix is right.
* 2026-12-21, `run_matching.py --judge --write` with zip35 on the laptop: 81 calls, all answered by DeepSeek V4
  Flash; 122,111 tokens in and 238,160 out, about $0.050. Writer: 254 memo sentences kept, 24 dropped; 287 items
  by the model, 2 by code. Claude read 19 of the 20 files (development 17 not sent). Memo sentences wrong and not
  caught: 14 B "one ongoing to 2025-05-31" (that contract ended then; the ongoing one was left out); 14 C "does
  not hold the required ... credential" (the profile does not show it); 1 B "The profile also shows that the
  references must be ..." (the requirement says so, not the profile); and 8 C's memo has no sentence on its Not
  met row (dropped for naming a NAICS code its row does not give). Items wrong: 14 A row 9 "only one of four
  listed contracts is similar" (no check on items); 3 C row 8, a question telling the contracting officer that
  paragraphs "are not included in the provided text" (the checker's quote, not the solicitation). The checks
  also dropped true sentences: "whether ... meets" read as a claim of Met (4), "none are judged similar" (1),
  "no row is Not met" (6), and the summary quoted in double quotation marks (7).
* 2026-12-21, changed (zip36, `writer.py` 2026-12-21e, `matrix.py` 2026-12-21d): the memo by code, as above.
  Animesh asked to spend DeepSeek tokens only where needed: from here, runs with the model cover only the
  notices a change needs.
* 2026-12-21, `run_matching.py --judge --write --positions 3,13,14` with zip36 on the laptop: 15 calls (6 judge,
  9 Writer), all answered by DeepSeek V4 Flash; 15,174 tokens in and 36,321 out, about $0.0074. Writer: 36 memo
  sentences by code, 100 items by the model, 0 by code, no answer 0; the 100 items are every Unclear row of the
  three notices (33 for A, 31 for B, 36 for C, as the verdict counts). Claude read all of them. The memo says
  only what the verdicts say. 97 items are fair to their rows; 3 questions for the contracting officer claim
  what the solicitation lacks: 3 A row 9 "references 'those below stipulated' but does not list them" (row 5 of
  the same notice lists the limits), 14 A row 26 "as the solicitation does not define them" (the model saw one
  passage), 14 A row 28 "as they are not stated in the quoted requirement" (the checker's quote).
* 2026-12-21, changed (zip37, `writer.py` 2026-12-21f, `matrix.py` 2026-12-21e): the prompt forbids claiming that
  the solicitation does not state, define or list something; an item naming "the quoted requirement" (text,
  passage, row) is dropped; the Questions and checks sheet ends with a note that the items are drafts written
  from the quoted rows only. Tested with a stub; not run with the model (to spare tokens).
* 2026-12-21, added (zip38, Phase 5): `scout.py` 2026-12-21a and `run_scout.py` (the Scout on the laptop, the key
  from .env); D16. Tested offline with a fake SAM.gov; not yet run against SAM.gov.
* 2026-12-21, `run_scout.py --naics 561720` with zip38 on the laptop: 1 request at 11:17 UTC; SAM.gov returned 25
  notices, 22 kept (all open: Claude converted every deadline to UTC; sorted soonest first), 3 left out as not
  solicitations, none closed (rdlfrom already left those out). Three are performed abroad (a State Department BPA
  in Brazil, Germany, Italy) and six have no attachment; one, "Janitorial Services for TSA at Pensacola
  International Airport (PNS)", has the title of development notice 2 under another notice ID and a later
  deadline (2026-12-28, the development notice's was 2026-12-21).
* 2026-12-21, added (zip39, Phase 5): `pipeline.py` 2026-12-21a (fetch one notice's description and attachments;
  check it for one profile: criteria, verdicts with the judge, the memo and the questions, the Excel file) and
  `run_check.py` (one notice from the Scout's results, on the laptop; the folder documents\check\<id>\ is reused,
  with no request, on a later run); `scout.py` 2026-12-21b shows the place of performance and marks a notice with no
  attachment. Tested offline with a fake SAM.gov and a stub model.
* 2026-12-21, `run_check.py --notice cd23ec57f77e42bba298ac508417e1ab --profile profiles\firm_a.json` with zip39 on
  the laptop (Recreation Area Janitorial Services, Townshend Lake; Army; total small business set-aside): 1
  SAM.gov request (the description), 3 of 3 attachments; 127 passages, 61 candidates, 12 criteria calls, 31
  proposed, 27 kept, 25 rows; 13 model calls in all (no judge call), all DeepSeek V4 Flash; 32,842 tokens in and
  44,179 out, about $0.0099; 210 s. Summary for firm A: Bid only after checking. Claude read the three files
  (staged from the laptop, read only). Wrong: row 23 ("Contracts shall be within the past three years") was
  checked as three years of the firm's experience (17.8 years old), and so the Writer's item said "The profile
  does not show any past contracts within the past three years" (it lists five); row 24 (a SAM.gov
  "Responsibility /Qualification record due to termination for cause or default") was Met by the registration
  check (it is marked Mandatory No, so it was not in the summary). The Excel file's Sources said "Amendments: not
  tracked", although the notice's amendment 0001 was among the files read. Right but improvable: row 6's question asked the contracting officer which certification areas apply,
  where the survey itself marks only First Aid/CPR with an X (and the solicitation's Q&A says only the marked ones
  apply): the row's quote stops before the list. Not proposed by the model (criteria recall): the survey's
  questions 5 to 7 (a subcontractor must be named, or the quote is non-responsive), two First Aid/CPR certified
  employees per shift, and the Site Safety and Health Officer's designation (ENG Form 6282). The solicitation's
  own Q&A says there are no insurance or bonding requirements unless their clauses are included; no such row was
  made, rightly. Section M says a vendor with no past performance "may be rated as 'neutral'" (as development
  notice 2: D15's open point).
* 2026-12-21, changed (zip40, `matching.py` 2026-12-21a, `pipeline.py` 2026-12-21b): a past-performance row whose
  years are a period ("within the past three years", the number the threshold gives) is not experience: its
  contracts in the period are listed and judged, and with no number asked it is Unclear; a registration row about a
  Responsibility/Qualification record, a termination for cause or default, or an administrative agreement is
  Unclear (the profile does not record one). `run_check.py --reuse-rows` checks a notice again from the rows its
  last run saved (results\check-<id8>-rows.json): no criteria call. The 20 development notices replayed with
  no change of verdict. The Sources sheet now says that the files attached when the notice was fetched were read,
  amendments among them, and that later changes are not followed (`matrix.py` 2026-12-21f); run_check's text file
  marks Mandatory No rows.
* 2026-12-21, added (zip41, Phase 5): `app.py` 2026-12-21a, the web page (Gradio 5): a firm (invented A, B, C or the
  user's own profile); tab "Find an open notice on SAM.gov" (the user's own key, D16: the Scout, then one notice
  fetched and checked); tab "Upload a solicitation" (the files, and optionally its title, NAICS code, set-aside code
  and response deadline, which make the record the code rows read). Every check runs in a temporary folder deleted
  when it ends, uploads too; the Excel file is swept within 1.5 hours. Limits: 20 files, 20 MB a file, 150 PDF
  pages. Tested offline with a fake SAM.gov and a stub model; the MCP tool comes next.
* 2026-12-25, changed (zip42): the app moves to Gradio 6 (requirements `gradio[mcp]>=6.34,<7`; Gradio 5.50 made pip
  downgrade pillow, pydantic and websockets on the laptop). Every event is `api_visibility="private"` (Gradio 6
  removed `show_api`); the spinner shows on the summary or status only. Search table: deadline as "2026-12-28 14:00
  (UTC-05:00)", fixed column widths, a place the record lacks is "not given" (city or state without a country:
  "VT (country not given)"). Uploads: the summary names "the uploaded solicitation (N files)" when no title is
  given; a file already numbered ("01_name.pdf") is numbered once. `matching.py` 2026-12-25a: a past-performance row
  that names a period in its text ("within the past three (3) years") is a period row even when its Unit is not
  "years"; a row about the offer agreeing with the SAM.gov registration's assertions is Unclear (code does not
  compare them); a telecommunications disclosure that applies only "if the Offeror has represented" that it
  provides covered equipment is Not applicable when the profile answers No; a period row that asks for completed
  work says "completed after", not "ended or ongoing after". `passages.py`: "Section L. If the quote schedule is
  not completed, ..." (a wrapped sentence: ends with a comma, or more than 12 words) is text, not a heading. The 20
  development notices' verdicts with the saved rows are unchanged (A 56/9/91, B 53/9/94, C 33/19/104).
* 2026-12-26, D17 (Animesh chose both options): the app's MCP server (`launch(mcp_server=True)` with the mcp extra)
  offers two tools, built with `gr.api` from `app.search_notices` and `app.check_solicitation` (the only public
  endpoints). `search_notices` takes the caller's own SAM.gov key, used for that search only and never stored,
  logged or returned (redacted from every answer); its description says the key passes through the assistant that
  calls it. It returns open service solicitations with their public SAM.gov attachment links, NAICS, set-aside code
  and deadline, which the assistant gives to `check_solicitation`; the description is not fetched. 
  `check_solicitation` takes base64 data: URLs (PDF, .docx, .xlsx, .txt) or https links on sam.gov only, so the
  server never fetches an address someone else chose; at most 20 documents; the same check as the page, in a
  temporary folder deleted at the end, returning JSON (summary, why, memo, questions and checks, rows, notes) and
  keeping no Excel file. Both the page and the tool give no verdict when no requirement is found (zero rows), instead
  of "Bid". `try_mcp.py` calls both tools as an assistant would (the key from .env; held-out files refused by folder
  and SHA-256); `samples/tiny_solicitation.txt` is an invented three-line solicitation for a cheap end-to-end check.
  The search table's time zone uses a non-breaking hyphen (U+2011) so it stays on one line.
* 2026-12-26, D18 (Space preparation; the numbers are Space variables and can be changed there): each visitor may
  start CHECKS_PER_VISITOR = 3 checks per UTC day on the Space (no limit on a computer), on the page and through the
  MCP tool; only checks that reached the model count; a visitor is known only by a SHA-256 of a random per-start salt
  and the address (the first X-Forwarded-For entry on a Space), kept in memory for the day. llm.py's DAILY_HF_CALLS =
  150 caps the model calls of all visitors together (about 10 checks a day at 13 to 15 calls each). Searching SAM.gov
  is not limited by the app (the visitor's own key and SAM.gov's own limits). Telemetry is off: GRADIO_ANALYTICS_ENABLED
  = False and HF_HUB_DISABLE_TELEMETRY = 1 (traced 2026-12-26: on its first tool call, Gradio's MCP server made
  huggingface_hub fetch huggingface.co/api/agent-harnesses; with the setting, no outside connection was made).
  `deploy_space.py` (from project 5): a whitelist of the 21 modules the app imports plus the three invented profiles,
  profiles/README.md and LICENSE (AGPL-3.0); every staged file is scanned for key patterns and for every value in
  .env (corrected the same day: only the values of secrets, by name: ..._KEY, ..._TOKEN, SECRET, PASSWORD, PASS; the
  first dry run on the laptop stopped on README.md and llm.py, most likely the value of a model setting such as
  HF_MODEL, which rightly appears there; a stop now names the file and the secret, never its value); secrets HF_TOKEN and GROQ_API_KEY only; OPENAI_API_KEY, GOOGLE_API_KEY and SAM_API_KEY are never sent; the
  card is generated and parsed as YAML before any upload; no public upload while MEASURED is empty (working rule 16).
* 2026-12-26, changed (zip46), after the private test Space (first check there: the invented sample, 3 model calls,
  the same 5 rows as on the laptop): Animesh saw no sign of work after "Check these files". Each of the three
  buttons now shows a line at once ("Checking…" or "Searching SAM.gov…") and is disabled until the work ends (a second
  click cannot start a second check), with Gradio's spinner and timer on the results table; seen in a headless
  browser with a slow stand-in for the check. On the Space the page's opening text also says how many checks a
  visitor may start per day and how visitors are counted. The memo says "It has a question" for one row to check.
* 2026-12-26, Phase 6 prepared (zip47), before any held-out answer or run; adapted from project 5 (2026-12-07 to
  2026-12-12). The held-out set is round 2's 10 then round 3's 10, positions H01 to H20 (`answers.held_out_ids`);
  every command prints positions and counts, never a notice ID or a row's text. `answers.py --template/--check/
  --freeze` (the criterion form of D13, a Read me with D13's rules for the drafter, a Notices sheet; --check also
  refuses a File not in the notice's folder); `verdicts.py --form/--check/--freeze` (one row per frozen answer and
  firm A, B, C; verdicts Met, Not met, Unclear, Declare, To submit, Not applicable; the right summary follows by
  the checker's rule: only Mandatory rows with one of the four counted verdicts count); `score.py` (project 5's
  rules: found by the same kind and overlapping words, or for the size standard by kind alone; recall, precision,
  repeats, threshold and unit agreement); `measure.py --run/--score` (refuses unless both files are frozen and
  unchanged; the checker as it is, with the similarity judge, without the Writer; saves after each notice and never
  runs a saved notice again; a notice answered in part by a backup model is not saved and the run stops; the score:
  criteria, verdicts on the answers found with false Met on its own line, answers missed whose right verdict is Not
  met, summaries with false Bid, and calls, tokens and seconds per notice). `HELD_OUT_PROTOCOL.md`: the prompts for
  the six fresh agents (criteria and verdicts: draft, review with a Review sheet, blind spot-check of three notices
  fixed by `sorted(random.Random(20261226).sample(range(1, 21), 3))` = H04, H06, H14 for the criteria and seed
  20261227 = H03, H04, H12 for the verdicts) and Animesh's freezing steps. Waiting first: the descriptions of 4 of
  round 2's and 10 of round 3's held-out notices (14 SAM.gov requests).
* 2026-12-27, the held-out criteria frozen (the builder saw only these counts): draft 369 rows; review 364 (27
  changes: 7 rows removed, 2 added, 5 kinds, 6 wordings, 1 period, 1 Mandatory, 5 notes; 31 rows renumbered only);
  blind spot-check of H04, H06, H14 (its draft's SHA-256 463ccb0a...399b77, confirmed by certutil afterwards): 40
  criteria agreed and 8 differed (H04 17/0, H06 8/5, H14 15/3; words, file and place not counted), 1 change (a row
  removed in H06). Frozen file: 363 rows (H01 47, H02 25, H03 14, H04 17, H05 22, H06 11, H07 18, H08 25, H09 12,
  H10 12, H11 7, H12 14, H13 22, H14 18, H15 18, H16 20, H17 18, H18 7, H19 17, H20 19), SHA-256
  c88521df4000f8d0388f6dbba8df39649ba5a270f46df60897b4572ed99816ca, documents\answers_frozen.json. The verdict
  prompts are written out in HELD_OUT_PROTOCOL.md, with a caution: workbooks are read with Python, never opened in
  Excel (the folder is on OneDrive, and AutoSave could change the frozen file).
* 2026-12-27, the held-out verdicts (the builder saw only these counts): the agents ran in the desktop app's Linux
  workspace (Python 3.10, openpyxl 3.1.5), which cannot reach `gov-bid`; every check was repeated by Animesh in
  `gov-bid` with the same counts. Draft (V1), 1,089 rows: A Met 40, Not met 49, Unclear 68, Declare 92, To submit
  107, Not applicable 7; B 38, 43, 76, 92, 107, 7; C 22, 63, 70, 99, 107, 2. Review (V2): 61 rows changed (Not met
  to Unclear 49, Not met to To submit 3, Why only 9): A 40, 31, 85, 92, 108, 7; B 38, 26, 92, 92, 108, 7; C 22, 46,
  86, 99, 108, 2. Blind spot-check (V3) of H03, H04, H12 (its draft's SHA-256 ef64afd1...865bc4, confirmed by
  certutil afterwards): 127 verdicts agreed and 8 differed of 135; 0 changes (it kept the reviewed verdict on all 8).
  It reported two departures: before drafting it read DECISIONS.md D7 to D9 and HELD_OUT_PROTOCOL.md (no verdict,
  and no rule of the checker's matching, is in them; D7 describes the three firms' design), and it ran two web
  searches on the standard provisions FAR 52.240-90 and 52.204-7, which the solicitations cite by title only; it
  did not search for the notices.
* 2026-12-27, the verdicts frozen: SHA-256 b03672e3f3f4ce30648c9e6873ed110e16d9e096e9ad777f2789af585c510590
  (documents\verdicts_frozen.json), with the counts of the spot-checked file; the frozen answers' SHA-256 unchanged.
* 2026-12-27, changed (zip50), before any held-out notice was saved: the measurement now stays within the published
  app's limits. The first `measure.py --run` worked on H01 with all its 23 attachments: 396 model calls (300 to
  DeepSeek, the laptop's cap per run, then 96 to Groq), 1,163,506 input and 263,527 output tokens, 2,342 s; a backup
  had answered, so nothing was saved, and no result of it was seen. The app's search fetches at most 20 attachments
  and app.limits() refuses PDFs over 150 pages together or a file over 20 MB, so H01 as run was a check the app never
  makes. `measure.py` now copies what the app's search would have (notice.json, description.json, the first 20
  attachments in their saved order), applies app.limits() through the same constants, and records a notice over
  them as refused (no model call; its answers count as not found; its summaries reported apart), with recall also
  given on the notices checked. The reason is cost and fidelity to the published app, not any accuracy result.
  Hugging Face credit before the next run: $0.45 of the PRO period's $2.00, the period ending 2027-01-01.

## D19. Published as measured (Settled 2026-12-27, Animesh's choice of the recommendation)
* The one scoring of the held-out measurement (documents\measure_held_out.txt, 2026-12-27): 20 of 20 notices run,
  4 refused by the app's limits (H01 PDFs of 2,230 pages, H05 284, H08 226, H14 a file over 20 MB). Criteria: recall
  103/363 (28 %), on the 16 checked 103/251 (41 %); precision 111/167 (66 %); repeats 23; found with another kind 2;
  threshold and unit agreement 10/17 (59 %) each. Verdicts on the answers found: A 74/103, B 76/103, C 66/103, all
  216/309 (70 %); false Met 25 (A 6, B 7, C 12), every one where the right verdict is Unclear; Not met where the
  right verdict is Met: 1 a firm; answers not found whose right verdict is Not met: A 17, B 16, C 24. Summaries
  (16 x 3): right 26/48 (54 %); false Bid 1 (Bid where the right summary is No-bid); Bid only after checking where
  No-bid is right 16; No-bid where Bid only after checking is right 5; no right summary is Bid or Bid after signing.
  Cost: 142 calls (all DeepSeek-V4-Flash, none by a backup), 8.9 a notice; 22,881 input and 24,620 output tokens a
  notice; 156 s a notice; about $0.09 in all (the HF credit went from $0.45 to $0.35).
* Choice: publish this version as measured, with these numbers on the Space card, the README, the page and the MCP
  tool's description, and the plain advice to read the solicitation in full; no change on the strength of the
  held-out results (working rule 12). Improving the checker is left to a later version, developed on the
  development notices only and measured on a fresh held-out round (this one is spent).
* 2026-12-27, published (Animesh, from his computer): the private Space animeshQKD/gov-bid-checker updated with the
  measured card (`deploy_space.py --private --github ...`); the code pushed to the GitHub repository
  animeshQKD/gov-bid-checker (commit 151d79a, the first; 2169142, the README table's header row), its About box
  filled; then the repository and the Space made public. On the public Space, `try_mcp.py check` with the invented
  sample listed the tools as gov_bid_checker_search_notices and gov_bid_checker_check_solicitation and gave the same
  result as on the laptop: Bid only after checking, 5 rows (3 Met, 1 Unclear, 1 To submit), 3 model calls. No
  search was run on the Space (D16: Animesh's SAM.gov key stays on his laptop).

# The held-out answers and verdicts: how they are written (Phase 6)

DECISIONS.md, D7 and working rule 12: the right answers for the 20 held-out notices are drafted by a fresh agent,
reviewed by a second, spot-checked blind by a third, checked by Animesh, and frozen by SHA-256 before any run. The
Claude that builds the checker never sees a held-out answer or verdict: Animesh passes it only what `answers.py` and
`verdicts.py` print (counts by position H01 to H20, problems by sheet row, SHA-256). The same three steps are done
twice: first for the criteria (`answers_held_out.xlsx`), then, once those are frozen, for the verdicts
(`verdicts_held_out.xlsx`).

Each agent is a **new Claude conversation** (not the one that builds the checker), with the project folder
connected. Animesh pastes the prompt below into it, and keeps its answers to himself.

## Before the first agent (Animesh, in the gov-bid env)

1. Fetch the descriptions still waiting (each is one SAM.gov request; at most 10 a day, new after 05:30 IST):
   `python fetch_documents.py --round 2 --max-requests 4`, then `python fetch_documents.py --round 3 --max-requests N`
   with N the requests left that day, until both say no description is waiting.
2. `python notice.py --round 2` and `python notice.py --round 3` (no request): notice.json in every folder.
3. `python fetch_ocr_data.py --check` (Tesseract's English data, for scanned pages).
4. `python answers.py --template documents\answers_held_out.xlsx`

## Prompt 1: draft the criteria (a fresh conversation)

> You are drafting the right answers for a measurement. Open `documents\answers_held_out.xlsx` in the connected
> folder `Government Bid Checker`. Its sheet "Read me" is your instruction: follow it exactly. Its sheet "Notices"
> lists 20 notices (H01 to H20) and their folders `documents\<Notice ID>\`. Read every file in each folder
> (description.json, every attachment 01_, 02_, ..., and notice.json); scanned pages need OCR, and spreadsheets
> every sheet. Fill the sheet "Criteria", one row per criterion, all 20 notices, and save the workbook under the
> same name. Rules: use only the files in those folders (no web search about the notices, no other project file
> except the Read me); copy the solicitation's words exactly; never write a person's name, phone number or e-mail
> into the file; change no other file. When done, run `python answers.py --check documents\answers_held_out.xlsx`
> in the `gov-bid` conda env, put right every problem it lists, and tell me only its output and the files you could
> not read, if any.

## Prompt 2: review the criteria (another fresh conversation)

> You are reviewing drafted answers for a measurement. In the connected folder `Government Bid Checker`, copy
> `documents\answers_held_out.xlsx` to `documents\answers_held_out_reviewed.xlsx` and work on the copy only (the
> draft stays as it is). Its sheet "Read me" says what a right row is. For each of the 20 notices (sheet "Notices"),
> read every file in its folder yourself and check the rows: missing criteria, rows that are not criteria, wrong
> kind, words not copied exactly, wrong file or place, wrong threshold, unit or Mandatory. Correct the copy, and
> list every change on a new sheet "Review" (sheet row, what changed, why). Do not keep a row only because the
> draft has it. Rules as in the Read me; no web search about the notices; no person's name, phone or e-mail; change
> no other file. When done, run `python answers.py --check documents\answers_held_out_reviewed.xlsx` in the
> `gov-bid` env, put right every problem, and tell me only its output and the number of changes, by kind of change.

## Prompt 3: the blind spot-check of the criteria (a third fresh conversation)

> You are spot-checking reviewed answers for a measurement, without looking at them first. In the connected
> folder `Government Bid Checker`, run `python answers.py --template documents\answers_spotcheck_draft.xlsx` in the
> `gov-bid` env. Follow its "Read me" and draft the rows of three notices only: H04, H06 and H14 (picked by the fixed
> rule `sorted(random.Random(20261226).sample(range(1, 21), 3))`). Do not open
> `documents\answers_held_out_reviewed.xlsx` or the draft before your own draft is finished. Then record your draft's
> SHA-256 (`certutil -hashfile documents\answers_spotcheck_draft.xlsx SHA256`). Only then open the reviewed file,
> compare its rows for those three notices with yours, and decide each difference from the documents. Copy the
> reviewed file to `documents\answers_held_out_spotchecked.xlsx`, make there the changes you judge right, and list on
> a new sheet "Spot-check" every difference (sheet row, yours, theirs, which you kept and why). Tell me only: your
> draft's SHA-256, the number of rows that agreed and differed, how many changes you made, and the output of
> `python answers.py --check documents\answers_held_out_spotchecked.xlsx`.

## Freezing the criteria (Animesh)

Keep the draft and the reviewed file as they are. Rename the spot-checked file `answers_held_out.xlsx` (after
renaming the first draft `answers_held_out_draft.xlsx`), then `python answers.py --check documents\answers_held_out.xlsx`
and `python answers.py --freeze documents\answers_held_out.xlsx`; confirm the SHA-256 with `certutil`. From now on
the file must not change: measuring refuses a file whose SHA-256 differs.

## The verdicts: three prompts (written out 2026-12-27, after the criteria were frozen)

First (Animesh): `python verdicts.py --form documents\verdicts_held_out.xlsx`. It needs the frozen criteria. A
caution for every agent: read the workbooks with Python (openpyxl), never in Excel. The folder is on OneDrive, and
Excel's AutoSave could change a file. `answers_held_out.xlsx` is frozen, and measuring refuses it if one byte
changes.

### Prompt V1: draft the verdicts (a fresh conversation)

> You are drafting the right verdicts for a measurement. In the connected folder `Government Bid Checker`, fill
> `documents\verdicts_held_out.xlsx`, working on it with Python (openpyxl) and never opening a workbook in Excel. Its
> sheet "Read me" is your instruction: follow it exactly. The sheet "Verdicts" has one row per criterion and per
> invented firm (A, B, C): fill only "Verdict" and "Why"; the other columns are copied and must not change. For each
> row, read the solicitation's files in `documents\<Notice ID>\` (description.json, every attachment, notice.json)
> and the firm's profile (`profiles\firm_a.json`, `firm_b.json` or `firm_c.json`, with `profiles\README.md`).
> Rules: use only those files (no web search about the notices; do not open `results\` or any other project file);
> never write a person's name, phone number or e-mail into the file; change no other file. When done, run
> `python verdicts.py --check documents\verdicts_held_out.xlsx` in the `gov-bid` conda env, put right every problem
> it lists, and tell me only its output.

### Prompt V2: review the verdicts (another fresh conversation)

> You are reviewing drafted verdicts for a measurement. In the connected folder `Government Bid Checker`, copy
> `documents\verdicts_held_out.xlsx` to `documents\verdicts_held_out_reviewed.xlsx` and work on the copy only, with
> Python (openpyxl), never opening a workbook in Excel; the draft stays as it is. Its sheet "Read me" says what each
> verdict means. Check every row yourself against the solicitation's files in `documents\<Notice ID>\` and the
> firm's profile (`profiles\firm_a.json`, `firm_b.json`, `firm_c.json`, with `profiles\README.md`): the verdict, and
> whether "Why" names the deciding words and the profile's fact. Correct the copy (only "Verdict" and "Why"), and
> list every change on a new sheet "Review" (sheet row, old verdict, new verdict, why). Do not keep a verdict only
> because the draft has it. No web search about the notices; do not open `results\`; no person's name, phone or
> e-mail; change no other file. When done, run `python verdicts.py --check documents\verdicts_held_out_reviewed.xlsx`
> (in the `gov-bid` env if your shell can reach it; otherwise any Python with openpyxl, and say so), put right every
> problem, and tell me only its output and the number of changes, counted by
> old and new verdict (for example "Met to Unclear: 4") and "Why only".

### Prompt V3: the blind spot-check of the verdicts (a third fresh conversation)

> You are spot-checking reviewed verdicts for a measurement, without looking at them first. In the connected folder
> `Government Bid Checker`, run (in the `gov-bid` env if your shell can reach it; otherwise any Python with openpyxl)
> `python verdicts.py --form documents\verdicts_spotcheck_draft.xlsx` (a new, empty form) and
> `python -c "import answers; i = answers.held_out_ids(); print({f'H{n + 1:02d}': i[n] for n in (2, 3, 11)})"`,
> which prints the Notice IDs of H03, H04 and H12 (picked by the fixed rule
> `sorted(random.Random(20261227).sample(range(1, 21), 3))`). Work with Python (openpyxl), never opening a workbook
> in Excel. Follow the form's "Read me" and fill "Verdict" and "Why" only on the rows of those three notices (for all
> three firms), from their files in `documents\<Notice ID>\` and the profiles (`profiles\firm_a.json`, `firm_b.json`,
> `firm_c.json`, with `profiles\README.md`). Do not open `documents\verdicts_held_out_reviewed.xlsx` or the draft
> before your own draft is finished. Then record your draft's SHA-256
> (`sha256sum`, or `certutil -hashfile ... SHA256` on Windows). Only then open the reviewed file, compare its
> verdicts on those rows with yours, and decide each difference from the documents and the profile. Copy the reviewed
> file to `documents\verdicts_held_out_spotchecked.xlsx`, make there the changes you judge right (only "Verdict" and
> "Why"), and list on a new sheet "Spot-check" every difference (sheet row, yours, theirs, which you kept and why).
> Tell me only: your draft's SHA-256; for each of H03, H04 and H12 and each firm, the number of rows where the verdict
> agreed and differed; how many changes you made; and the output of
> `python verdicts.py --check documents\verdicts_held_out_spotchecked.xlsx`.

(V2 and V3 as above are the texts used on 2026-12-27: the agents' shell, a Linux workspace of the desktop app,
could not reach the `gov-bid` env, so each check was repeated by Animesh in `gov-bid`, and the draft's SHA-256 was
confirmed with certutil.)

### Freezing the verdicts (Animesh)

`Rename-Item documents\verdicts_held_out.xlsx verdicts_held_out_draft.xlsx`, then
`Rename-Item documents\verdicts_held_out_spotchecked.xlsx verdicts_held_out.xlsx`, then `python verdicts.py --check
documents\verdicts_held_out.xlsx` and `python verdicts.py --freeze documents\verdicts_held_out.xlsx`; confirm the
SHA-256 with `certutil`.

## Then the measurement (Animesh)

`python measure.py --run` (about 15 model calls a notice; it saves after each notice and goes on from there if it
stops), then `python measure.py --score`. Both print positions and counts only, which go to the Claude that builds
the checker. Nothing is fixed on a held-out failure (working rule 12).

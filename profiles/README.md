# The three invented firms

Invented US firms, for testing and for trying the checker (DECISIONS.md, D3 and D7). Any likeness to a real
firm is not meant; clients are written as "Federal agency A (invented)" and staff as roles, never names.
Each is a JSON file of `company_profile.py`; to see one as a workbook:
`python company_profile.py --to-excel profiles\firm_a.json documents\firm_a.xlsx`.
Written on 2026-12-19, before any verdict was drafted for them. The facts below are checked by
`tests/test_matching.py`.

## Firm A: established, small, no set-aside status
* Established 2009-03-02; SAM.gov active until 2027-09-30; average annual receipts $9.5 million, 85 employees.
* Small (its own representation) under 8 NAICS codes, primary 561720; no socio-economic status.
* 5 contracts: 4 within three years of 2027-01-15, all as prime; the fifth, as a subcontractor, ended on
  2024-01-14, one day outside such a window.
* ISO 9001:2015, CMMC Level 2 (Self); an authorised reseller of Bluebeam; a Contract Manager (16 years), a
  Quality Control Manager (12 years), 4 licensed electricians (8 years).

## Firm B: a certified service-disabled veteran-owned small business
* Established 2019-05-15; SAM.gov active until 2027-05-31; receipts $3.2 million, 24 employees.
* SDVOSB and VOSB, certified by SBA, valid until 2028-02-28; small under 5 NAICS codes.
* 3 contracts, all recent; two as prime. Two QEI-certified inspectors (6 years); no certifications.

## Firm C: near misses
* Established 2021-08-01 (5.5 years before 2027-01-15); SAM.gov active but expiring on 2027-01-10.
* Receipts $22.6 million (above a $22 million standard); not small under 561720, not sure under 561990.
* SDVOSB applied for, with no decision; ISO 9001 lapsed on 2026-10-31; CMMC Level 1 only.
* 3 contracts: two ended in 2023 (outside a three-year window from 2027-01-15), one ongoing commercial.
* Does not answer the covered-telecommunications declaration.

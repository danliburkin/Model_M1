# SEC checks

Acceptance compares the Item 2.02 submission header with acceptance_json.
acceptance_json is UTC and is converted to America/New_York before the comparison.
The Acceptance section starts with compared, equal, different and unreadable counts.
Only rows that are not equal are listed.
Missing documents are F7.2 Item 2.02 filings with no stored document.
A holdout header drop is not listed as missing.
CIK gaps are member symbols with at least one membership day outside cik_map.
404 no data lists member CIKs whose latest pull_sec request returned HTTP 404.

## Acceptance

Compared 5872, equal 5872, different 0, unreadable 0.
No acceptance disagreements.

## Missing documents

No Item 2.02 filing is missing a document.

## CIK gaps

No CIK gaps.

## 404 no data

No member CIK returned HTTP 404.

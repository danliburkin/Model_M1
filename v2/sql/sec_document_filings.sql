-- Item 2.02 candidates in the F7.2 window whose CIK maps to a member
-- ticker on a membership day within DOCUMENT_MEMBER_DAYS of the filing date.
-- Python keeps a row only when items lists 2.02 as its own token.

SELECT DISTINCT
    sec_filing.cik,
    sec_filing.accession,
    sec_filing.items
FROM sec_filing
JOIN cik_map
  ON cik_map.cik = sec_filing.cik
JOIN member_day
  ON member_day.ticker = cik_map.ticker
 AND cik_map.valid_from <= member_day.date
 AND (
        cik_map.valid_to IS NULL
        OR member_day.date <= cik_map.valid_to
     )
 AND abs(date_diff('day', member_day.date, sec_filing.filing_date))
     <= __DOCUMENT_MEMBER_DAYS__
WHERE sec_filing.filing_date >= DATE '__DOCUMENT_START__'
  AND sec_filing.filing_date <= DATE '__DOCUMENT_END__'
ORDER BY sec_filing.cik, sec_filing.accession;

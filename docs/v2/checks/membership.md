# Membership spot-check

Source: `nasdaq-100-ticker-history` at commit `4ce85254b67f27540abedbb93a109687eafe39f0`.
Each row is the first membership change of that calendar year in the package.
Write Nasdaq's announcement in the last column.
Any mismatch: stop and record it in STATE.md.

| Year | Effective date | Added | Removed | Nasdaq announcement |
| --- | --- | --- | --- | --- |
| 2012 | 2012-01-09 | MNST | HANS | Ticker change; no Nasdaq index release. Hansen Natural release 2012-01-05: trades as MNST from market open 2012-01-09 [1]. Match. |
| 2013 | 2013-01-15 | STRZA | LMCA | Rename after spin-off; no Nasdaq index release found. Old Liberty Media was renamed Starz (STRZA); the spun-off company took the Liberty Media name; both trade regular way under the new symbols from 2013-01-14 [2]. Nasdaq OMX: Kraft Foods Group replaces STRZA before the open 2013-03-18 [3]. MISMATCH: 2013-01-14, not 2013-01-15. |
| 2014 | 2014-04-03 | GOOGL |  | Nasdaq OMX notice 2014-02-10: Class C joins NDX before the open 2014-04-03; that day Class A changes from GOOG to GOOGL and Class C takes GOOG [4]. Update 2014-06-05: Class A stays in [5]. Match. |
| 2015 | 2015-03-23 | WBA | EQIX | Nasdaq OMX release 2015-03-13: WBA joins before the open 2015-03-23, replacing EQIX (REIT conversion) [6]. Match. |
| 2016 | 2016-02-22 | CSX | KLAC | Nasdaq release 2016-02-12: CSX joins before the open 2016-02-22, replacing KLAC [7]. Match. |
| 2017 | 2017-02-07 | JBHT | NXPI | Nasdaq release 2017-01-30: JBHT joins before the open 2017-02-07, replacing NXPI [8]. Match. |
| 2018 | 2018-02-27 | BKNG | PCLN | Ticker change; no Nasdaq index release. Priceline Group release 2018-02-21: trades as BKNG from 2018-02-27 [9]. Match. |
| 2019 | 2019-11-05 | NLOK, TCOM | CTRP, SYMC | Ticker changes; no Nasdaq index release. Symantec release 2019-11-04: NLOK from 2019-11-05 [10]. OCC memo #45919, 2019-11-04: CTRP becomes TCOM on 2019-11-05 [11]. Match. Earlier in 2019 the package shows no change, but on 2019-03-19 FOXA and FOX passed from Twenty-First Century Fox to Fox Corporation (Nasdaq alert ECA2019-26) [12]. |
| 2020 | 2020-04-20 | DXCM | AAL | Nasdaq release 2020-04-10: DXCM joins before the open 2020-04-20, replacing AAL [13]. Match. |
| 2021 | 2021-07-21 | HON | ALXN | Nasdaq release 2021-07-14: HON joins before the open 2021-07-21, replacing ALXN [14]. Match. |
| 2022 | 2022-01-24 | ODFL | PTON | Nasdaq release 2022-01-13: ODFL joins before the open 2022-01-24, replacing PTON [15]. Match. |
| 2023 | 2023-06-07 | GEHC | FISV | Nasdaq release 2023-05-30: GEHC joins before the open 2023-06-07, replacing FISV [16]. Match. |
| 2024 | 2024-03-18 | LIN | SPLK | Nasdaq release 2024-03-08: LIN joins before the open 2024-03-18, replacing SPLK [17]. Match. |
| 2025 | 2025-05-19 | SHOP | MDB | Nasdaq release 2025-05-09: SHOP joins before the open 2025-05-19, replacing MDB [18]. Match. |
| 2026 | 2026-01-05 | VSNT |  | Spin-off from member Comcast. Versant 8-K 2026-01-05: regular-way trading on Nasdaq from 2026-01-05 [19]. Nasdaq-100 rule: a spin-off under 0.10% weight at the end of its second day as a member is removed [20]. No Nasdaq notice for VSNT found. Consistent, not confirmed. |

## Result (owner, 2026-12-18)
- 13 of 15 rows match.
- 2013: one-session mismatch (STRZA from 2013-01-14; the package says 2013-01-15). Recorded in STATE.md.
- 2026: consistent with Versant's 8-K and the Nasdaq-100 spin-off rule; no Nasdaq notice found.
- The package keys members by ticker and shows no change when a ticker passes to another security: GOOG on 2014-04-03, FOXA and FOX on 2019-03-19, LMCA after the 2013 spin-off. This check covers only the listed rows; it cannot show a missing change.

## Sources
1. Hansen Natural, name and ticker change, 2012-01-05. https://investors.monsterbevcorp.com/node/8011
2. Liberty Media and Starz, completion of spin-off, 8-K Ex. 99.1, 2013-01-11. https://www.sec.gov/Archives/edgar/data/0001560385/000110465913003002/a13-2940_1ex99d1.htm
3. Nasdaq OMX, Kraft Foods Group to join NDX, copy dated 2013-03-09. https://mondovisione.com/news/kraft-foods-group-inc-to-join-the-nasdaq-100-index-beginning-march-18-2013-201339
4. Nasdaq OMX, Google shares and NASDAQ OMX indexes, 2014-02-10. https://ir.nasdaq.com/node/81631
5. Nasdaq OMX, Google Class A to remain in indexes, copy dated 2014-06-05. https://mondovisione.com/media-and-resources/news/class-a-shares-of-google-inc-to-remain-in-nasdaq-omx-indexes-update-on-google-201465/
6. Nasdaq OMX, WBA to join NDX, 2015-03-13. https://www.globenewswire.com/news-release/2015/03/14/715216/6948/en/Walgreens-Boots-Alliance-Inc-to-Join-the-NASDAQ-100-Index-Beginning-March-23-2015.html
7. Nasdaq, CSX to join NDX, 2016-02-12. https://ir.nasdaq.com/static-files/006bcdab-5502-4ddb-a12d-302f622ce413
8. Nasdaq, JBHT to join NDX, 2017-01-30. https://ir.nasdaq.com/static-files/ea1498e2-90d7-49b0-a0e0-58e9d18216fb
9. Priceline Group, name change to Booking Holdings, 8-K Ex. 99.1, 2018-02-21. https://www.sec.gov/Archives/edgar/data/0001075531/000107553118000008/ex991namechangepressrelease.htm
10. Symantec/NortonLifeLock, 8-K Ex. 99.01, 2019-11-04. https://www.sec.gov/Archives/edgar/data/849399/000110465919059239/tm1921662d1_ex99-01.htm
11. OCC information memo #45919, CTRP to TCOM, 2019-11-04. https://www.miaxglobal.com/sites/default/files/alert-files/CTRP_Symbol_Name___45919.pdf
12. Nasdaq, Equity Corporate Actions Alert ECA2019-26. https://www.nasdaqtrader.com/TraderNews.aspx?id=ECA2019-26
13. Nasdaq, DXCM to join NDX, 2020-04-10. https://www.nasdaq.com/press-release/dexcom-inc.-to-join-the-nasdaq-100-index-beginning-april-20-2020-2020-04-10
14. Nasdaq, HON to join NDX, copy dated 2021-07-15. https://mondovisione.com/news/honeywell-international-inc-to-join-the-nasdaq-100-index-beginning-july-21-202-2021715
15. Nasdaq, ODFL to join NDX, 2022-01-13, copy. https://www.stocktitan.net/news/NDAQ/old-dominion-freight-line-inc-to-join-the-nasdaq-100-index-beginning-oom9ckdmn71c.html
16. Nasdaq, GEHC to join NDX, 2023-05-30, copy. https://mondovisione.com/media-and-resources/news/ge-healthcare-technologies-inc-to-join-the-nasdaq-100-index-beginning-june-7-2023531/
17. Nasdaq, LIN to join NDX, 2024-03-08. https://ir.nasdaq.com/node/107211/pdf
18. Nasdaq, SHOP to join NDX, 2025-05-09. https://ir.nasdaq.com/node/108996/pdf
19. Versant, 8-K Ex. 99.1, 2026-01-05. https://www.sec.gov/Archives/edgar/data/2067876/000095010326000080/dp239186_ex9901.htm
20. Nasdaq-100 methodology, quoted in an SEC-filed prospectus supplement (2026). https://www.sec.gov/Archives/edgar/data/200245/000095010326002640/dp241935_424b2-us13.htm


# Synthetic recovery

Mild: a + b·k + c·k² with a=0.30, b=-0.10, c=0.30. Steep: a + b·k + c·k² with a=0.30, b=-0.30, c=0.30.
k = ln(K/F). The 60-day level is the quoted level plus 0.01, so TERM is +0.01.
Spot 100, r = 0, q = 0. Each contract has volume 1.
Strikes 88 to 112 step 2. Expiries are 30 and 60 calendar days.
A noisy price is the model price times a factor drawn uniformly from 1−ε to 1+ε. Each smile and noise level uses seed 0.
Error = recovered − true. std is the sample standard deviation.

## No noise

### mild

| Feature | True | Recovered | Error |
| --- | --- | --- | --- |
| ATM30 | 0.300000 | 0.300000 | 0.000000 |
| SKEW30 | 0.011594 | 0.011594 | 0.000000 |
| TERM | 0.010000 | 0.010000 | 0.000000 |

### steep

| Feature | True | Recovered | Error |
| --- | --- | --- | --- |
| ATM30 | 0.300000 | 0.300000 | 0.000000 |
| SKEW30 | 0.034781 | 0.034781 | 0.000000 |
| TERM | 0.010000 | 0.010000 | 0.000000 |

Pass: both smiles are within 0.001. Largest absolute error is 7.3e-10.

## Price noise 2.5%

400 draws. A failed draw left that feature NULL.

| Smile | Feature | n | failed | mean | std | p05 | p25 | p50 | p75 | p95 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| mild | ATM30 | 400 | 0 | 0.000051 | 0.001214 | -0.001931 | -0.000769 | 0.000026 | 0.000831 | 0.001929 |
| mild | SKEW30 | 400 | 0 | 0.000066 | 0.000656 | -0.001033 | -0.000390 | 0.000048 | 0.000502 | 0.001154 |
| mild | TERM | 400 | 0 | -0.000024 | 0.001792 | -0.002923 | -0.001106 | -0.000051 | 0.001056 | 0.002942 |
| steep | ATM30 | 400 | 0 | 0.000053 | 0.001219 | -0.001952 | -0.000772 | 0.000053 | 0.000865 | 0.001930 |
| steep | SKEW30 | 400 | 0 | 0.000066 | 0.000689 | -0.001037 | -0.000403 | 0.000012 | 0.000523 | 0.001188 |
| steep | TERM | 400 | 0 | -0.000027 | 0.001806 | -0.003013 | -0.001166 | -0.000029 | 0.001070 | 0.002976 |

## Price noise 5%

400 draws. A failed draw left that feature NULL.

| Smile | Feature | n | failed | mean | std | p05 | p25 | p50 | p75 | p95 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| mild | ATM30 | 400 | 0 | 0.000099 | 0.002428 | -0.003864 | -0.001540 | 0.000049 | 0.001657 | 0.003852 |
| mild | SKEW30 | 400 | 0 | 0.000133 | 0.001311 | -0.002061 | -0.000780 | 0.000092 | 0.001000 | 0.002314 |
| mild | TERM | 400 | 0 | -0.000047 | 0.003583 | -0.005847 | -0.002208 | -0.000103 | 0.002115 | 0.005886 |
| steep | ATM30 | 400 | 0 | 0.000101 | 0.002438 | -0.003908 | -0.001549 | 0.000102 | 0.001726 | 0.003856 |
| steep | SKEW30 | 400 | 0 | 0.000133 | 0.001379 | -0.002065 | -0.000806 | 0.000018 | 0.001047 | 0.002387 |
| steep | TERM | 400 | 0 | -0.000052 | 0.003613 | -0.006024 | -0.002330 | -0.000059 | 0.002141 | 0.005950 |

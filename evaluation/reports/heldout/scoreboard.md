# Aegis panel scoreboard

## A. Held-out set (A2-A6, reproduced here)

| Metric | k/n | Value | 95% CI | Target | Verdict | Reproduced |
|---|---|---|---|---|---|---|
| Held-out 'where' accuracy (present + right place/room) | 8/18 | 0.444 | 0.25–0.66 | 0.70 | FAIL | yes |
| Held-out object remembered at all (presence recall) | 13/18 | 0.722 | 0.49–0.88 | — | reported | yes |
| Held-out honest 'not seen' on never-mentioned objects | 19/29 | 0.655 | 0.47–0.80 | — | reported | yes |

## B. Development benchmarks

| Metric | k/n | Value | 95% CI | Target | Verdict | Reproduced |
|---|---|---|---|---|---|---|
| Detection F1 (SAM3, 10 hand-labelled frames, 5 videos) | — | — | — | 0.80 | see report | no |
| Room segmentation accuracy (7 datasets) | — | — | — | 0.90 | see report | no |
| Room-change F1 (7 datasets) | — | — | — | 0.70 | see report | no |
| Room typing accuracy (7 datasets) | 4/7 | 0.571 | 0.25–0.84 | 0.90 | FAIL | no |
| Withhold F1, confidence calibration (EgoLife JAKE) | — | — | — | — | see report | no |
| Temporal: time correct, T4 oracle | 6/6 | 1.000 | 0.61–1.00 | 0.60 | PASS | no |
| Evidence coverage on non-abstaining answers | — | — | — | 1.00 | see report | no |

## Coverage

```
{
  "expected": 47,
  "unscored": [],
  "where_by_wearer": {
    "A2_ALICE": "1/3",
    "A3_TASHA": "1/3",
    "A4_LUCIA": "3/6",
    "A5_KATRINA": "2/3",
    "A6_SHURE": "1/3"
  }
}
```

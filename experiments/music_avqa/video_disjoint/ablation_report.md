# MUSIC-AVQA ablation results

Split mode: `video_disjoint`; videos: 9288; seeds are reported as mean +/- sample standard deviation.

| Experiment | Test Acc | Top-5 Acc | Retrieval R@1 | Parameters | Time / seed |
|---|---:|---:|---:|---:|---:|
| Q0_question_only | 0.5137 +/- 0.0023 | 0.8827 +/- 0.0022 | 0.0010 +/- 0.0003 | 1,075,755 | 0.9 min |
| A0_visual_mean | 0.6431 +/- 0.0042 | 0.9752 +/- 0.0014 | 0.0011 +/- 0.0002 | 1,075,755 | 1.3 min |
| A2_equal_mean_av | 0.6492 +/- 0.0043 | 0.9764 +/- 0.0007 | 0.0012 +/- 0.0001 | 1,075,755 | 1.2 min |
| A9_full | 0.6596 +/- 0.0014 | 0.9755 +/- 0.0019 | 0.0013 +/- 0.0008 | 7,549,276 | 3.3 min |

## Accuracy by question relation

| Experiment | Relation | Accuracy | Visual route | Audio route | Questions |
|---|---|---:|---:|---:|---:|
| Q0_question_only | Audio | 0.6131 +/- 0.0232 | 1.000 | 0.000 | 822 |
| Q0_question_only | Audio-Visual | 0.5187 +/- 0.0049 | 1.000 | 0.000 | 2483 |
| Q0_question_only | Visual | 0.4383 +/- 0.0030 | 1.000 | 0.000 | 1251 |
| A0_visual_mean | Audio | 0.6582 +/- 0.0095 | 1.000 | 0.000 | 822 |
| A0_visual_mean | Audio-Visual | 0.6134 +/- 0.0066 | 1.000 | 0.000 | 2483 |
| A0_visual_mean | Visual | 0.6922 +/- 0.0065 | 1.000 | 0.000 | 1251 |
| A2_equal_mean_av | Audio | 0.6618 +/- 0.0044 | 0.500 | 0.500 | 822 |
| A2_equal_mean_av | Audio-Visual | 0.6221 +/- 0.0064 | 0.500 | 0.500 | 2483 |
| A2_equal_mean_av | Visual | 0.6946 +/- 0.0062 | 0.500 | 0.500 | 1251 |
| A9_full | Audio | 0.6667 +/- 0.0012 | 0.025 | 0.975 | 822 |
| A9_full | Audio-Visual | 0.6292 +/- 0.0027 | 0.500 | 0.500 | 2483 |
| A9_full | Visual | 0.7152 +/- 0.0032 | 0.995 | 0.005 | 1251 |

## Paired clustered-bootstrap deltas

Positive values mean the full model is more accurate.

| Full model | Compared with | Accuracy delta | 95% CI |
|---|---|---:|---:|
| A9_full | Q0_question_only | +0.1459 | [+0.1314, +0.1611] |
| A9_full | A0_visual_mean | +0.0165 | [+0.0071, +0.0254] |
| A9_full | A2_equal_mean_av | +0.0104 | [+0.0018, +0.0195] |
| A9_full | A9_full | +0.0000 | [+0.0000, +0.0000] |

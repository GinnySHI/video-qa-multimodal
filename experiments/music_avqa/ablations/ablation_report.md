# MUSIC-AVQA ablation results

Split mode: `official`; videos: 9288; seeds are reported as mean +/- sample standard deviation.

| Experiment | Test Acc | Top-5 Acc | Retrieval R@1 | Parameters | Time / seed |
|---|---:|---:|---:|---:|---:|
| Q0_question_only | 0.5108 +/- 0.0021 | 0.8805 +/- 0.0011 | 0.0002 +/- 0.0000 | 1,075,755 | 1.4 min |
| A0_visual_mean | 0.6532 +/- 0.0029 | 0.9767 +/- 0.0003 | 0.0001 +/- 0.0000 | 1,075,755 | 1.4 min |
| A1_audio_mean | 0.6002 +/- 0.0010 | 0.9593 +/- 0.0026 | 0.0001 +/- 0.0000 | 1,075,755 | 2.2 min |
| A2_equal_mean_av | 0.6595 +/- 0.0050 | 0.9792 +/- 0.0012 | 0.0000 +/- 0.0000 | 1,075,755 | 2.0 min |
| A3_visual_learned | 0.6569 +/- 0.0030 | 0.9764 +/- 0.0008 | 0.0002 +/- 0.0002 | 5,945,648 | 3.0 min |
| A4_audio_learned | 0.5927 +/- 0.0025 | 0.9564 +/- 0.0012 | 0.0004 +/- 0.0001 | 5,945,648 | 3.8 min |
| A5_uniform_gate | 0.6612 +/- 0.0069 | 0.9786 +/- 0.0013 | 0.0002 +/- 0.0002 | 7,549,276 | 3.3 min |
| A6_no_cross_modal | 0.6628 +/- 0.0084 | 0.9771 +/- 0.0018 | 0.0003 +/- 0.0000 | 7,549,276 | 3.4 min |
| A7_no_temporal | 0.6666 +/- 0.0044 | 0.9796 +/- 0.0018 | 0.0003 +/- 0.0001 | 7,549,276 | 3.2 min |
| A8_no_question_router | 0.6657 +/- 0.0096 | 0.9797 +/- 0.0014 | 0.0003 +/- 0.0001 | 5,945,648 | 2.8 min |
| A9_full | 0.6662 +/- 0.0060 | 0.9799 +/- 0.0006 | 0.0002 +/- 0.0001 | 7,549,276 | 3.6 min |

## Accuracy by question relation

| Experiment | Relation | Accuracy | Visual route | Audio route | Questions |
|---|---|---:|---:|---:|---:|
| Q0_question_only | Audio | 0.6149 +/- 0.0004 | 1.000 | 0.000 | 1611 |
| Q0_question_only | Audio-Visual | 0.5249 +/- 0.0006 | 1.000 | 0.000 | 5096 |
| Q0_question_only | Visual | 0.4118 +/- 0.0076 | 1.000 | 0.000 | 2422 |
| A0_visual_mean | Audio | 0.6698 +/- 0.0072 | 1.000 | 0.000 | 1611 |
| A0_visual_mean | Audio-Visual | 0.6294 +/- 0.0042 | 1.000 | 0.000 | 5096 |
| A0_visual_mean | Visual | 0.6924 +/- 0.0054 | 1.000 | 0.000 | 2422 |
| A1_audio_mean | Audio | 0.6402 +/- 0.0050 | 0.000 | 1.000 | 1611 |
| A1_audio_mean | Audio-Visual | 0.5922 +/- 0.0022 | 0.000 | 1.000 | 5096 |
| A1_audio_mean | Visual | 0.5907 +/- 0.0052 | 0.000 | 1.000 | 2422 |
| A2_equal_mean_av | Audio | 0.6677 +/- 0.0079 | 0.500 | 0.500 | 1611 |
| A2_equal_mean_av | Audio-Visual | 0.6368 +/- 0.0049 | 0.500 | 0.500 | 5096 |
| A2_equal_mean_av | Visual | 0.7016 +/- 0.0045 | 0.500 | 0.500 | 2422 |
| A3_visual_learned | Audio | 0.6623 +/- 0.0151 | 1.000 | 0.000 | 1611 |
| A3_visual_learned | Audio-Visual | 0.6343 +/- 0.0084 | 1.000 | 0.000 | 5096 |
| A3_visual_learned | Visual | 0.7009 +/- 0.0032 | 1.000 | 0.000 | 2422 |
| A4_audio_learned | Audio | 0.6350 +/- 0.0033 | 0.000 | 1.000 | 1611 |
| A4_audio_learned | Audio-Visual | 0.5899 +/- 0.0039 | 0.000 | 1.000 | 5096 |
| A4_audio_learned | Visual | 0.5703 +/- 0.0050 | 0.000 | 1.000 | 2422 |
| A5_uniform_gate | Audio | 0.6749 +/- 0.0075 | 0.011 | 0.989 | 1611 |
| A5_uniform_gate | Audio-Visual | 0.6355 +/- 0.0077 | 0.498 | 0.502 | 5096 |
| A5_uniform_gate | Visual | 0.7059 +/- 0.0060 | 0.993 | 0.007 | 2422 |
| A6_no_cross_modal | Audio | 0.6780 +/- 0.0145 | 0.146 | 0.854 | 1611 |
| A6_no_cross_modal | Audio-Visual | 0.6368 +/- 0.0085 | 0.461 | 0.539 | 5096 |
| A6_no_cross_modal | Visual | 0.7073 +/- 0.0099 | 0.905 | 0.095 | 2422 |
| A7_no_temporal | Audio | 0.6758 +/- 0.0063 | 0.059 | 0.941 | 1611 |
| A7_no_temporal | Audio-Visual | 0.6425 +/- 0.0048 | 0.492 | 0.508 | 5096 |
| A7_no_temporal | Visual | 0.7113 +/- 0.0111 | 0.996 | 0.004 | 2422 |
| A8_no_question_router | Audio | 0.6737 +/- 0.0087 | 0.500 | 0.500 | 1611 |
| A8_no_question_router | Audio-Visual | 0.6435 +/- 0.0130 | 0.500 | 0.500 | 5096 |
| A8_no_question_router | Visual | 0.7070 +/- 0.0047 | 0.500 | 0.500 | 2422 |
| A9_full | Audio | 0.6735 +/- 0.0073 | 0.056 | 0.944 | 1611 |
| A9_full | Audio-Visual | 0.6405 +/- 0.0084 | 0.489 | 0.511 | 5096 |
| A9_full | Visual | 0.7155 +/- 0.0125 | 0.992 | 0.008 | 2422 |

## Paired clustered-bootstrap deltas

Positive values mean the full model is more accurate.

| Full model | Compared with | Accuracy delta | 95% CI |
|---|---|---:|---:|
| A9_full | Q0_question_only | +0.1554 | [+0.1452, +0.1654] |
| A9_full | A0_visual_mean | +0.0130 | [+0.0071, +0.0192] |
| A9_full | A1_audio_mean | +0.0660 | [+0.0569, +0.0742] |
| A9_full | A2_equal_mean_av | +0.0068 | [+0.0007, +0.0125] |
| A9_full | A3_visual_learned | +0.0093 | [+0.0040, +0.0146] |
| A9_full | A4_audio_learned | +0.0736 | [+0.0652, +0.0815] |
| A9_full | A5_uniform_gate | +0.0051 | [-0.0006, +0.0102] |
| A9_full | A6_no_cross_modal | +0.0034 | [-0.0016, +0.0080] |
| A9_full | A7_no_temporal | -0.0004 | [-0.0052, +0.0044] |
| A9_full | A8_no_question_router | +0.0005 | [-0.0041, +0.0049] |
| A9_full | A9_full | +0.0000 | [+0.0000, +0.0000] |

# Evaluation results: synthetic_v1

Checksum `3107b5cb74fd2938d4f036fa497b19e4abd7dc49b14657d30ea0beca1e4e0f97` · commit `f345e06` · grid `variants`

| variant | method | window_days | threshold | zero_conv_min_baseline | precision | recall_all | recall_major | f1 | median_delay_days | false_alarms_per_campaign_month | severity_agreement | user_false_positives |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | zscore | 14 | 3.0 | 3 | 0.1311 | 1.0000 | 1.0000 | 0.2319 | 1.0000 | 3.4868 | 0.5333 | 0 |
| B | zscore | 14 | 3.5 | 3 | 0.2316 | 0.9333 | 1.0000 | 0.3711 | 1.0000 | 1.6009 | 0.5000 | 0 |
| C | zscore | 14 | 3.5 | 3 | 0.3636 | 0.8667 | 0.8571 | 0.5123 | 1.0000 | 0.7675 | 0.4615 | 0 |

User-marked false positives: 0

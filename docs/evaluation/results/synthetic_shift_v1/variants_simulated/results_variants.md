# Evaluation results: synthetic_shift_v1

Checksum `de7525bc9e534f134b9dfa144045dbf0cf2f6f9be2fc33056ceddbb4b22449b0` · commit `f345e06` · grid `variants`

| variant | method | window_days | threshold | zero_conv_min_baseline | precision | recall_all | recall_major | f1 | median_delay_days | false_alarms_per_campaign_month | severity_agreement | user_false_positives |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | zscore | 14 | 3.0 | 3 | 0.1370 | 1.0000 | 1.0000 | 0.2410 | 1.0000 | 3.7500 | 0.5000 | 0 |
| B | zscore | 14 | 3.5 | 3 | 0.2326 | 1.0000 | 1.0000 | 0.3774 | 1.0000 | 1.9643 | 0.5000 | 0 |
| C | zscore | 14 | 3.5 | 3 | 0.3571 | 1.0000 | 1.0000 | 0.5263 | 1.0000 | 1.0714 | 0.5000 | 0 |

User-marked false positives: 0

# Evaluation results: synthetic_seasonal_v1

Checksum `dbf6cfa9d6f9bcdd2f5772c9c7e1f31f112adc645ed3fcdea04e31be7a1c5cb0` · commit `f345e06` · grid `variants`

| variant | method | window_days | threshold | zero_conv_min_baseline | precision | recall_all | recall_major | f1 | median_delay_days | false_alarms_per_campaign_month | severity_agreement | user_false_positives |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | zscore | 14 | 3.0 | 3 | 0.0702 | 1.0000 | 1.0000 | 0.1311 | 1.0000 | 3.1548 | 1.0000 | 0 |
| B | zscore | 14 | 3.5 | 3 | 0.1212 | 1.0000 | 1.0000 | 0.2162 | 1.0000 | 1.7262 | 1.0000 | 0 |
| C | zscore | 14 | 3.5 | 3 | 0.4444 | 1.0000 | 1.0000 | 0.6154 | 1.0000 | 0.2976 | 1.0000 | 0 |

User-marked false positives: 0

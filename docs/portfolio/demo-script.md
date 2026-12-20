# Demo script (5 minutes)

Use synthetic data only. Warm the hosted API with one request before you start (cold starts take a few seconds). Locally: `make up && make migrate && make seed-demo`.

| Time | Do | Say |
| --- | --- | --- |
| 0:00 | Open the sign-in page, sign in as the demo user | "Anometrics watches ad campaigns every morning and tells you in plain language when something looks wrong. This is synthetic data." |
| 0:30 | **Overview**: pick *Décor Store*, point at the KPI cards and the alert count | "One page per account: cost, clicks, conversions against the previous period." |
| 1:15 | Open **Campaign X**, show the cost chart and the expected band | "The shaded band is what the detector expected. The spike on 25 January is far outside it." |
| 1:45 | Click **Show as table** | "Every chart has a table with the same numbers, for keyboards and screen readers." |
| 2:15 | **Alerts**: filter severity *Critical*, open the top alert | "One alert per campaign per day. The headline says what happened; *What to check* says where to look first." |
| 3:00 | Acknowledge with a note, show the history | "Status changes keep a note and a history. I can also mute a campaign during planned changes." |
| 3:30 | Open Mailpit (<http://localhost:8025>), show the email | "The same alert goes out by email; the *Mute this campaign* link opens the dialog." |
| 4:00 | **Settings**: change the threshold, show the history row | "Per account, validated, and every change is recorded." |
| 4:20 | **Jobs**: show the last runs and the stale-data banner logic | "The daily job is visible. If it fails or nothing succeeds in 26 hours, a banner appears on every page." |
| 4:45 | Open the evaluation report | "I measured it: 1 day median delay, 0.3 to 1.1 false alarms per campaign-month, precision 20% to 44%. The 70% target is not met, and the report says why." |

If something breaks: switch to the screenshot in the README and the recorded demo video; say what failed.

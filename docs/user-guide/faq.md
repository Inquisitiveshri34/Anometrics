# FAQ

**Why did I get an alert for a campaign that looks fine to me?**
Anometrics compares each day with the campaign's own recent days. A day can be unusual without being a problem (a promotion, a holiday). Mark the alert **False positive**; it is kept for review. Raise the threshold in Settings if a campaign is noisy.

**Why was there no alert on a day that was clearly bad?**
Small campaigns are skipped for ratio metrics (too few clicks to judge), and conversion metrics are judged a few days late because conversions arrive late. Cost, clicks, impressions and conversions drive alerts; CPA and CVR are shown as extra evidence only.

**How many false alarms should I expect?**
On our synthetic test sets, between 0.3 and 1.1 per campaign per month at the defaults, and precision between 20% and 44% (not yet at the 70% target). See the [evaluation report](../evaluation/evaluation-report.md).

**Why do I see only one alert per campaign per day?**
Several unusual metrics on the same day are grouped into one alert so one incident is one message.

**When does the data update?**
Once a day, early morning (06:30 IST in the hosted version). The Jobs page shows the last run.

**What does "Nothing updated for 26 hours" mean?**
The daily run failed or did not run. Alerts may be late. Ask an administrator to look at the Jobs page.

**Is my data safe? Whose data is this?**
Only aggregated campaign numbers are stored; no information about people who clicked ads. You can see only accounts linked to you. The public demo uses synthetic data.

**Can Anometrics change my campaigns?**
No. The Google Ads connection is read-only.

**Who receives emails?**
Only the addresses listed under the account's alert channels in Settings. Linked users also see alerts in the app.

**I cannot use a mouse. Can I still use it?**
Yes. All pages work with the keyboard and are checked with an automated accessibility tool (axe) and for 360 px phone widths.

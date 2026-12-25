# Anometrics user guide

For people who run ad campaigns and want to know the next morning when something looks wrong.

## What Anometrics does

Every morning Anometrics loads yesterday's numbers (cost, clicks, impressions, conversions and the ratios built from them) for each campaign and compares them with that campaign's recent normal. When a number is unusual it creates **one alert per campaign per day**, written in plain language, and emails the people you chose.

## Signing in

Open the dashboard address and sign in with your email and password. You see only the ad accounts linked to you. Use **Log out** in the user menu when you are done.

## Overview

- Choose the **account** and the **date range** at the top.
- The cards show cost, clicks, conversions and more for the range, with the change against the previous period.
- The table lists the campaigns; open one to see its charts.
- A red **alert count** or banner means something needs a look: see Alerts below.

## Campaign page

Pick a metric. The line is the daily value; the shaded band is the normal range Anometrics expected. Points outside the band are the unusual days. **Show as table** (below the chart) lists the same numbers as text, which also works with a keyboard or screen reader. **Mute this campaign** pauses notifications for it (see Muting).

## Alerts

The Alerts page lists every alert with its severity (**Critical**, **Warning**, **Info**), date, account, campaign and headline. Filter by severity, status, account or date.

Open an alert to see:

- **Headline**: what happened, for example "Cost is 3.4 times higher than normal".
- **What to check**: the first things to look at (budget, bids, tracking tags and so on).
- **Details**: each unusual metric with the value seen, the usual value and the window it was compared with.
- A **trend chart** and the **history** of the alert.

### Statuses

New alerts are **Open**. You can mark an alert **Acknowledged** (you have seen it), **Dismissed** (no action needed) or **False positive** (it was normal after all). Each change asks for a short note and is kept in the history. On the list you can select several alerts and acknowledge them together.

### Muting

If a campaign is being changed on purpose, mute it for a period. Alerts are still stored, so nothing is lost, but nobody is notified. Mutes end by themselves.

## Notifications

The bell shows your unread in-app notifications. Emails go to the addresses listed in Settings and contain the headline, what to check and a link to the alert. If a later day makes an alert more severe you get an email starting with "Update:".

## Settings

Per account: how detection compares days (z-score or median/MAD), the window length, the threshold (higher means fewer alerts), minimum volumes, the zero-conversion rule and the alert channels. The page explains each field and keeps a **change history**. The defaults were chosen from an evaluation ([report](../evaluation/evaluation-report.md)); change them only for a reason.

## Jobs page

Shows the last 30 runs of the daily process and any error. A banner on every page warns you when the last update failed or nothing succeeded in 26 hours. Administrators can start a run or a backfill from here.

## Using it with a keyboard or phone

Every action works with the keyboard (Tab, Enter, Space). The layout works from 360 px wide.

More answers: [FAQ](faq.md).

"""Load test of the three dashboard endpoints as a logged-in user.

    cd backend && uv run --group perf locust -f ../perf/locustfile.py --headless -u 10 -r 2 -t 2m --host <api>

`<api>` is the API origin, for example http://localhost:8000 (the /api/v1 prefix is added here).
The 30-day window ends yesterday; set LOAD_TO=YYYY-MM-DD for data that ends earlier (the synthetic_mini demo ends in Feb 2026).
Credentials come from LOAD_EMAIL and LOAD_PASSWORD (defaults: the local demo user).
"""

from __future__ import annotations

import os
import random
from datetime import date, timedelta

from locust import HttpUser, between, task

PREFIX = "/api/v1"
EMAIL = os.environ.get("LOAD_EMAIL", "sana@example.com")
PASSWORD = os.environ.get("LOAD_PASSWORD", os.environ.get("DEMO_PASSWORD", "demo-password-123"))


class Analyst(HttpUser):
    wait_time = between(0.5, 2)

    def on_start(self) -> None:
        response = self.client.post(
            f"{PREFIX}/auth/login", json={"email": EMAIL, "password": PASSWORD}, name="POST /auth/login"
        )
        response.raise_for_status()
        self.client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
        accounts = self.client.get(f"{PREFIX}/accounts", name="GET /accounts").json()
        items = accounts["items"] if isinstance(accounts, dict) else accounts
        self.account_ids = [a["id"] for a in items]
        self.campaign_ids: list[str] = []
        for account_id in self.account_ids:
            rows = self.client.get(
                f"{PREFIX}/accounts/{account_id}/campaigns", name="GET /accounts/{id}/campaigns"
            ).json()
            rows = rows["items"] if isinstance(rows, dict) else rows
            self.campaign_ids += [c["id"] for c in rows]

    @staticmethod
    def _range() -> dict[str, str]:
        end = date.fromisoformat(os.environ["LOAD_TO"]) if "LOAD_TO" in os.environ else date.today() - timedelta(days=1)
        return {"from": (end - timedelta(days=29)).isoformat(), "to": end.isoformat()}

    @task(3)
    def kpis(self) -> None:
        account_id = random.choice(self.account_ids)
        self.client.get(
            f"{PREFIX}/accounts/{account_id}/kpis", params=self._range(), name="GET /accounts/{id}/kpis"
        )

    @task(3)
    def series(self) -> None:
        if not self.campaign_ids:
            return
        campaign_id = random.choice(self.campaign_ids)
        self.client.get(
            f"{PREFIX}/campaigns/{campaign_id}/series",
            params={"metric": random.choice(["cost", "clicks", "conversions"]), **self._range()},
            name="GET /campaigns/{id}/series",
        )

    @task(2)
    def alerts(self) -> None:
        self.client.get(f"{PREFIX}/alerts", params={"limit": 25}, name="GET /alerts")

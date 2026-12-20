# Load test (NFR-06)

Target: dashboard API **p95 ≤ 800 ms** on demo data, for `GET /accounts/{id}/kpis`,
`GET /campaigns/{id}/series` and `GET /alerts`, as a logged-in user.

## Run

```bash
make up && make migrate && make seed-demo      # or point --host at a warm deployment
cd backend
uv run --group perf locust -f ../perf/locustfile.py --headless -u 10 -r 2 -t 2m \
  --host http://localhost:8000 --csv ../perf/results
```

Against a deployment: `--host https://<api-url>` and set `LOAD_EMAIL` / `LOAD_PASSWORD` to a
user that exists there. Warm the service first (one request) so cold starts are not measured.

## Read the result

- `perf/results_stats.csv` has one row per endpoint. The column **95%** is the p95 in milliseconds.
- Pass when the 95% value is ≤ 800 for the three endpoints above and **Failure Count** is 0.
- The login request (`POST /auth/login`) is slow on purpose (argon2id); it runs once per simulated
  user and is not part of the target.
- Record the numbers in `docs/testing/release-test-report.md`.

`perf/results_*.csv` are not committed.

# How to build Anometrics with Claude Code, one PR at a time

This folder holds one **brief** per pull request (`PR-01` … `PR-26`) plus `CLAUDE.md`, the project guide Claude Code reads automatically. Each brief tells Claude Code exactly what to build and includes **locked acceptance tests** and a **verify script** so you can check the work yourself before you merge.

## 1. One-time setup

1. Create an empty GitHub repository `anometrics` and clone it.
2. Copy into it:
   - `CLAUDE.md` → repository root
   - this whole folder → `docs/briefs/`
   - your existing documentation set → `docs/`
3. Install locally: Git, Docker Desktop, Python 3.12+ with `uv`, Node.js LTS, `jq`, and Claude Code.
4. Start with PR-01.

## 2. The loop for every PR

```
1. git checkout main && git pull
2. git checkout -b <branch name from the brief>
3. Start Claude Code in the repo and say:
     "Read CLAUDE.md and docs/briefs/PR-NN-<name>.md. Implement this PR exactly.
      Create the locked tests first, run them to see them fail, then implement
      until `make lint`, `make test` and `bash scripts/verify/pr-NN.sh` all pass."
4. Review what it did:  git diff --stat main  and read the changed files
5. Run the checks yourself:
     make lint && make test
     bash scripts/verify/pr-NN.sh
6. Do the "Manual checks" table in the brief
7. Commit, push, open the PR (paste the PR description from the brief)
8. Wait for CI to be green, then merge (squash)
```

Never merge if the verify script prints a `FAIL` line.

## 3. What "locked tests" means

- Each brief has a section **Locked acceptance tests**. Claude Code copies those files **exactly** and may not change them.
- They test behaviour through stable surfaces (the CLI, the database tables, the HTTP API, `data-testid`s in the UI, and the pure functions whose signatures the brief fixes). So they don't depend on how Claude Code writes the internals.
- Claude Code also writes **additional tests** listed in the brief (unit tests of internals, component specs).
- If Claude Code says a locked test is wrong: read its explanation. These tests were written before any code existed, so a small mismatch is possible. If you agree, make the smallest fix yourself, and note it in the PR description under "Locked test changes". Don't let it rewrite tests to fit buggy code.

## 4. The verify scripts

`scripts/verify/pr-NN.sh` (created by each PR from its brief) runs:
1. lint and the whole test suite (catches regressions in earlier PRs),
2. the PR's locked tests by name,
3. live smoke checks (CLI commands, `curl` against the running stack, `psql` queries) with expected results.

It prints `PASS …` for each check and stops at the first `FAIL …`. Scripts from earlier PRs must keep passing; PR-26 adds `scripts/verify/all.sh` to run them all.

Most verify scripts expect the stack to be running (`make up && make migrate`). The brief says when.

## 5. Order and dependencies

| PR | Brief | Needs merged first |
| --- | --- | --- |
| 01 | `PR-01-repo-scaffold.md` | — |
| 02 | `PR-02-backend-skeleton.md` | 01 |
| 03 | `PR-03-frontend-skeleton.md` | 01 |
| 04 | `PR-04-initial-schema.md` | 02 |
| 05 | `PR-05-manifest-validator.md` | 04 |
| 06 | `PR-06-ingest-job.md` | 05 |
| 07 | `PR-07-synthetic-generator.md` | 05 |
| 08 | `PR-08-detect-scoring-core.md` | 02 |
| 09 | `PR-09-detect-rules-severity.md` | 08 |
| 10 | `PR-10-detect-job-and-alerts.md` | 06, 07, 09 |
| 11 | `PR-11-api-dashboard-endpoints.md` | 10 |
| 12 | `PR-12-api-alerts-endpoints.md` | 11 |
| 13 | `PR-13-web-app-shell.md` | 03, 12 |
| 14 | `PR-14-web-overview.md` | 13 |
| 15 | `PR-15-web-trend-chart.md` | 13 |
| 16 | `PR-16-web-alerts-mvp.md` | 14, 15 |
| 17 | `PR-17-auth-login-and-scope.md` | 16 |
| 18 | `PR-18-alerts-workflow.md` | 17 |
| 19 | `PR-19-settings.md` | 17 |
| 20 | `PR-20-notify-email.md` | 18, 19 |
| 21 | `PR-21-google-ads-source.md` | 06 (best after 17) |
| 22 | `PR-22-ops-status-and-backfill.md` | 17, 21 |
| 23 | `PR-23-deploy-cloud-run.md` | 22 |
| 24 | `PR-24-ops-observability-retention.md` | 23 |
| 25 | `PR-25-evaluation.md` | 10 (best after 20) |
| 26 | `PR-26-release-v1.md` | all |

Note: PR-10 needs PR-07 as well as PR-06 and PR-09, because its tests use the `synthetic_mini` dataset that PR-07 creates. In these briefs, Playwright is set up in **PR-13** (one step earlier than `PR_plan.md`), so every UI PR can have its own end-to-end tests.

## 6. Tips for working with Claude Code

- One PR per session. Start a fresh session for the next PR so the context stays focused.
- If it starts editing files outside the brief, stop it and point to rule 1 in `CLAUDE.md`.
- Ask it to show the failing locked tests before it implements; that proves the tests are really running.
- After it finishes, ask: "List every file you created or changed and map each to the brief's file table." Compare with the brief.
- Keep PRs small. If a PR grows too big, split it into two branches, and keep the locked tests in the second one.

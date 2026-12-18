# Contributing

## Branches

Name branches `type/short-name`, for example `feat/ingest-job`, `fix/zscore-edge`, `chore/repo-scaffold`, `docs/api-design`.

## Commits

Use [Conventional Commits](https://www.conventionalcommits.org/): `feat(detect): ...`, `test(ingest): ...`, `docs(api): ...`. Keep commits small.

## Before opening a PR

Run `make lint && make test` and the PR's verify script (`bash scripts/verify/pr-NN.sh`). Everything must pass.

## Locked tests

Acceptance tests provided by a brief (`backend/tests/acceptance/`, `frontend/e2e/tests/`) are the contract. Copy them verbatim. Never edit, skip, xfail or weaken them to make them pass. If you think one is wrong, stop and explain why, and propose the smallest fix.

## PR checklist

- [ ] Tests added or updated and passing
- [ ] Docs updated
- [ ] `CHANGELOG.md` updated under Unreleased
- [ ] No secrets or real client data
- [ ] Migration downgrade works (if any)
- [ ] Verify script PASS

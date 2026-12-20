#!/usr/bin/env bash
# Run the WebKit E2E project inside the official Playwright image (Linux), against the local compose stack.
# Why: WebKit on macOS does not Tab to links or buttons, so Tab-based keyboard tests only mean something on Linux
# WebKit, which is also what CI uses. Usage: bash scripts/e2e-webkit-docker.sh [extra playwright args]
source "$(dirname "$0")/verify/common.sh"
need docker
version="$(node -p "require('./frontend/node_modules/@playwright/test/package.json').version")"
image="mcr.microsoft.com/playwright:v${version}-noble"
docker image inspect "$image" >/dev/null 2>&1 || docker pull "$image" >/dev/null || { echo "cannot pull $image"; exit 3; }
network="$(docker inspect "$(docker compose ps -q web)" --format '{{range $k,$v := .NetworkSettings.Networks}}{{$k}}{{end}}')"
[ -n "$network" ] || { echo "compose stack is not running"; exit 3; }
# Fresh data first (the seed needs the host's docker compose), then WebKit only, without its dependency projects.
(cd frontend && E2E_SKIP_SEED=0 npx playwright test -c e2e/playwright.config.ts --project=seed-1)
docker run --rm --network "$network" --ipc=host -v "$ROOT/frontend:/work" -w /work \
  -e E2E_SKIP_SEED=1 -e CI=1 "$image" bash -c '
    # The tests (and links in emails) use localhost:4200 / :8025; forward them to the compose services.
    fwd() { node -e "require(\"net\").createServer(c=>{const u=require(\"net\").connect($2,\"$3\");c.pipe(u).pipe(c);c.on(\"error\",()=>u.destroy());u.on(\"error\",()=>c.destroy())}).listen($1,\"127.0.0.1\")" & }
    fwd 4200 4200 web; fwd 8025 8025 mailpit; sleep 1
    npx playwright test -c e2e/playwright.config.ts --project=webkit --no-deps '"$*"''

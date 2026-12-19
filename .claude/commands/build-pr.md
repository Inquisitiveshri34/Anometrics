BRIEF: docs/briefs/$ARGUMENTS

You are implementing exactly one PR of the Anometrics project. Follow these steps in order.

1. READ FIRST
   - Read CLAUDE.md, then the whole BRIEF file, then every doc the brief links to.
   - From the brief's header table, note the Branch name, the "Depends on" PRs and the
     PR number NN (it's in the file name).

2. PREPARE THE BRANCH
   - Run `git status`. If there are uncommitted changes, stop and tell me.
   - `git checkout main && git pull`.
   - Check that the PRs listed in "Depends on" are already merged into main: their files
     and their scripts/verify/pr-XX.sh exist. If one is missing, stop and tell me.
   - Create the branch named in the brief: `git checkout -b <Branch>`. If that branch
     already exists locally or on origin, stop and ask me what to do.

3. LOCKED TESTS FIRST
   - Copy every locked acceptance test and the verify script `scripts/verify/pr-NN.sh`
     exactly as they are written in the brief, character for character.
   - Run them once and confirm they fail for the right reason (missing code, not a typo).
   - Commit: `test(<area>): add locked acceptance tests for PR-NN`.

4. IMPLEMENT
   - Build only what the brief's Files and Implementation sections describe. Nothing
     from later PRs.
   - Write all the "Additional tests" the brief lists.
   - Update the docs the brief says to update.
   - Make small Conventional Commits as you go (feat/fix/test/docs/chore).

5. VERIFY
   - Start the stack if the script needs it (`docker compose up -d`).
   - Run `bash scripts/verify/pr-NN.sh`. Done means it exits 0, prints no FAIL, and runs
     the full earlier test suite too, not just this PR's tests.
   - If something fails, fix the code and run it again.
   - If any test run fails, even once and even if it looks flaky, do not push. Stop and report
     the failure.
   - For PRs that touch `frontend/`, also run the full E2E suite with `--repeat-each=3` before
     pushing; it must have 0 failures.
   - Never edit, skip, xfail or loosen a locked test, and never change the verify script
     to make it pass.
   - If you believe a locked test or the brief itself is wrong, stop and explain why with
     the exact failing output. Don't push in that case.
   - If the same failure survives 3 genuine fix attempts, stop and report instead of
     guessing further.

6. PUSH (only when step 5 is fully green)
   - Run `git status` and make sure nothing is left uncommitted.
   - `git push -u origin <Branch>`.
   - Do NOT open a pull request, do NOT merge, do NOT push to main, and never force-push.
     I will open the PR myself.

7. SAFETY
   - Never commit secrets, .env files or real client data.
   - Don't run anything that creates or changes real cloud resources (gcloud deploys,
     Secret Manager, Scheduler) or uses real Google Ads credentials. Prepare the files
     and list those steps for me to run.

8. FINAL REPORT
   Reply with:
   - the branch name and whether it was pushed;
   - the list of commits;
   - the last lines of the verify script output;
   - any locked-test concerns or deviations from the brief;
   - the "Manual checks before merge" list from the brief, for me to do;
   - the PR description from section 8 of the brief, filled in and ready to paste.
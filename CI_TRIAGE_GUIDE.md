# CI Auto-Triager

Run the Root-Cause Investigator on a failing pull request and post one Markdown comment that names the proven first-bad commit.

## Local try

```bash
python3 cli.py rca ci-demo
python3 cli.py rca ci-triage \
  --symptom "CI tests failed on this pull request" \
  --repo /path/to/repo \
  --test-cmd "python3 -m unittest -v" \
  --good-ref "$GITHUB_BASE_SHA" \
  --allow-commands \
  --write-step-summary
```

`rca ci-demo` builds the silent-bug fixture, runs triage with commands enabled, and prints `pr_comment.md`.

Without `--allow-commands`, triage stays read-only: it still writes a grounded Git/Log/Config comment, marked `INVESTIGATED`, and skips the test command and the worktree bisect.

## GitHub Actions

Copy `ci-templates/hypothesis-swarm-rca.yml` to `.github/workflows/hypothesis-swarm-rca.yml`.

### SWARM_DIR

The workflow runs `python3 "${SWARM_DIR}/cli.py"`, so the kit does not have to sit at your repository root. The top-level `env` sets `SWARM_DIR` to `.tools/hypothesis-swarm` by default. Vendor or copy the unzipped kit into that folder, or change `SWARM_DIR` to `.` if the kit lives at your repo root, or to wherever you vendored it. When you call the workflow with `workflow_call`, you can pass the same path as the `swarm_dir` input.

The workflow:

1. Checks out the repository with `fetch-depth: 0` so bisect can see the PR base and earlier commits.
2. Runs the test command on `pull_request`.
3. If that job fails, runs `"${SWARM_DIR}/cli.py" rca ci-triage --good-ref "${{ github.event.pull_request.base.sha }}" --allow-commands --write-step-summary`.
4. Upserts a single PR comment. The comment starts with `<!-- hypothesis-swarm-rca-triage -->`, so a later run updates the same comment instead of adding another one.
5. Appends the same Markdown to the job step summary when `GITHUB_STEP_SUMMARY` is set.

The reusable `workflow_call` trigger accepts `test_command` and `symptom`. Call it from a workflow that is itself running for a pull request, so `github.event.pull_request.base.sha` is present.

Outputs are written under `$RUNNER_TEMP/hypothesis-swarm-rca`, outside the checkout, so the triage reports do not dirty the repository:

- `pr_comment.md`
- `ci_rca_report.json`
- `rca_brief.md` and `rca_brief.json`

## fetch-depth: 0

`actions/checkout` defaults to a shallow clone (`fetch-depth: 1`). A shallow clone may not contain the parent of the breaking commit or the PR base SHA. Triage then adds a warning that tells you to set `fetch-depth: 0`. Keep that setting on both the test job and the triage job.

## Safety

- `--allow-commands` is off by default. The test command and the isolated `git worktree` bisect run only when you pass it.
- The bisect checks commits out in a temporary detached worktree and removes that worktree afterwards. It does not change the target repository's HEAD, index, or tracked files.
- Grant only `contents: read` and `pull-requests: write`.

## Fork pull requests

This template uses `pull_request`, not `pull_request_target`.

- A pull request from a fork receives a read-only `GITHUB_TOKEN`. The comment step is skipped when `github.event.pull_request.head.repo.full_name` is not this repository.
- Do not change the trigger to `pull_request_target` and then check out or execute untrusted fork code while a write token or secrets are available. That combination can leak the token to the fork's code.
- If you need a comment on fork PRs, run triage in the untrusted `pull_request` workflow, upload `pr_comment.md` as an artifact, and post the comment from a separate trusted workflow that does not check out the fork.

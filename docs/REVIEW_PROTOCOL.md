# Independent phase reviews

The [ten phases](../ROADMAP.md#ten-development-phases) each end with an independent Claude Code review and a separate verification by the implementing maintainer or Codex. Preview 63 is the baseline, numbered 0. Intermediate milestones keep their usual tests and [source releases](MAC.md#source-releases). Review before publishing the phase-closing commit and before advancing. If a change needs earlier review, use the same process on its own candidate.

## Roles and boundaries

- **Implementer** sets acceptance criteria first, measures the baseline and candidate, and checks the exact outgoing paths. Keep the previous worker and its matching shaders for comparisons.
- **Claude Code** reads a fresh export and the source diff. Ask for the failing input, path, line, expected and actual behaviour, impact and proposed regression for each finding. Ask for limits and research suggestions separately. Give the reviewer no edit, execution, delivery or publishing work.
- **Verifier** reads the evidence, reproduces findings independently with original inputs and decides which changes to make. Keep the existing thresholds until an independent calculation supports a change. A reviewer's prediction is a hypothesis.
- **T3 Code** records the phase, base commit, Git tree, review and evidence fingerprints, and disposition. The local runner calls Claude Code with restricted read tools. T3 waits for the two receipts. Neither the workflow nor the reviewer can publish through this process.

This is a local maintainer check. It runs on explicit phase commands, including those issued by the implementing agent. There is no background watcher, Git hook, GitHub token or automatic approval of suggestions. A passing review does not change release permissions.

## Setup

Use a signed-in [Claude Code CLI](https://code.claude.com/docs/en/cli-reference) supporting the flags in [the runner](../tools/phase_review.py). Enable **Settings → Labs → Workflows** on the local [T3 Code server](https://t3.codes/docs/workflows). Install [mote-review.ts](../tools/mote-review.ts) in the T3 workflows folder. Compare any existing definition before replacing it. Keep old versions available while runs are active.

```sh
mkdir -p ~/.t3/workflows
cp -n tools/mote-review.ts ~/.t3/workflows/
cmp tools/mote-review.ts ~/.t3/workflows/mote-review.ts
python3 tests/phase_review.py
```

The offline tests use a disposable Git repository and mock both services. Normal builds and CI need neither account.

## Review a candidate

1. Start with the last accepted phase commit. Save the full base ID in the handover. Keep it fixed through corrections and retries. Update the shared docs, measurements and applicable guides. Run relevant checks, then stage only intended files.
2. Inspect the staged paths and the full phase delta. Only source cleared for public distribution may be reviewed. Claude Code uses a remote service. Keep private scenes, issue attachments, host SDKs, generated builds, credentials and private logs out of tracked text. The allowlist cannot detect secrets embedded in source.
3. Run the following from the renderer root. Choose the phase number. Read the commit accepted at the previous boundary, even if intermediate milestones are already on main. Phase 0 alone takes an explicit baseline, the Preview 62 commit.

```sh
phase=1
base=$(cat "build/reviews/phase-$((phase-1)).accepted")
git diff --cached --stat "$base"
git diff --cached --check
python3 tools/phase_review.py audit "$phase" "$base" --staged
```

The first audit pins the phase base under ignored `build/reviews/`. Use that same base for every revision. The post-commit check writes the accepted commit ID for the next phase only when the HEAD tree matches. If a checkout is replaced, restore the previous accepted ID from the independently verified handover and published commit into its matching file before proceeding. Do not substitute an intermediate commit. The runner uses the staged Git tree, or the committed HEAD tree without `--staged`. It reads ordinary source and documentation blobs from an allowlist and supplies a text diff including deletions. It reports omitted paths locally and sends only their count. Include the independent checks of these paths in the verification note. They can include repository instructions, hidden workflows, links, PDFs, MCP bundles and generated output. Only Read, Glob and Grep are requested in a temporary export. The runner checks for an enclosing Git repository before starting Claude Code and stops if one is found. A local login is required. No shell commands, extra MCP servers or session persistence are requested.

Find `report.md` in the printed directory under ignored `build/reviews/`. The T3 **Workflows** view shows **Claude review**, then **Verification**. Repeating the same audit reuses a completed report for the same phase, base and tree. If a service or permission fails, keep the gate open. Resume the same command after recovery. Never turn a failed or missing review into a pass.

## Verify findings

- **Critical or high** findings involving incorrect light transport, data loss, safety or a serious regression block advancement until reproduced and corrected or disproved with evidence. Recheck the fix with a fresh review.
- **Medium and low** findings need a disposition. Fix gaps that compromise the phase criteria. For an accepted limitation, record the impact, follow-up phase and test that would close it. Explain rejected suggestions with measurements. Do not expand the phase just to implement a speculative idea.
- **Verification evidence** should identify the test, scene, settings, seed, toolchain, device, actual result and any remaining gap. Compare raw linear films, analytic or independent references and multiple seeds. Check memory and time under identical settings. Include negative controls that would fail for the reported defect. For artist controls, verify defaults, edits, invalid input, effect and replay in CLI and MCP. For hosts, require the actual render and ABI evidence.
- **Effort** can return to High after the algorithm, uncertainty and acceptance bounds are settled. Flag unresolved estimator, sampling, physical or GPU design choices that merit Extra High, with the expected benefit and the experiment that will decide.

Write a private verification note outside the export, for example `build/verification.md`. Choose **one** of the two dispositions. If the candidate needs corrections, close it and review the changed tree against the original base.

```sh
python3 tools/phase_review.py revise "$phase" "$base" --staged --evidence build/verification.md
```

When verification succeeds, record the decision and check again after committing, before the ordinary release checks and fast-forward push.

```sh
python3 tools/phase_review.py pass "$phase" "$base" --staged --evidence build/verification.md
python3 tools/phase_review.py check "$phase" "$base" --staged
# Commit the same staged files using the normal project procedure.
python3 tools/phase_review.py check "$phase" "$base"
```

A changed tree, base, phase, report or evidence invalidates the check. Keep the local records through verification. T3 stores hashes, so it cannot reconstruct a lost report. Include public-safe test results and open gaps in [RESULTS.md](RESULTS.md) and update the roadmap. Keep local reports, identifiers and credentials out of commits. Independent review cannot waive the separate approvals for Mac distribution or host licensing.

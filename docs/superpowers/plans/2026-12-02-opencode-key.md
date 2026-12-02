# key-thinkrail becomes key-opencode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the client key `key-thinkrail` with `key-opencode` (new value) in code, tests and current docs, and give the owner a test procedure for the host.

**Architecture:** A rename only. `scripts/lib.sh` holds the lists of secret and setting names; `scripts/setup-keys.sh` creates the key from them. No container reads the key.

**Tech Stack:** bash, jq, bats 1.11.0 (via `npx`).

**Spec:** `docs/superpowers/specs/2026-12-02-opencode-key-design.md`

## Global Constraints

- Name mapping, exact: `KEY_THINKRAIL` → `KEY_OPENCODE`; `BUDGET_KEY_THINKRAIL` → `BUDGET_KEY_OPENCODE`; `THINKRAIL_RPM` → `OPENCODE_RPM`; `THINKRAIL_TPM` → `OPENCODE_TPM`; `MODELS_THINKRAIL` → `MODELS_OPENCODE`; `key-thinkrail` → `key-opencode`; the product name "ThinkRail" → "opencode" (lower case, as the project writes it) where the text says how things are now.
- Unchanged values: the key may call only `vmodel-coding`, in team `team-production`; the example's budget and limits stay as they are.
- Never changed: dated entries in `docs/decisions.md` and `docs/provider-facts.md`; `docs/test-procedures/switch-to-vmodels.md`.
- Everything in English; match the surrounding style (short sentences, plain words).

## Review Focus

- A name left over in one list but not another (`lib.sh` vs `setup-keys.sh` vs a test's stub list): a grep in Task 1 pins it.
- The owner's own `config/home.env` keeps the old names after the pull: the checks then stop with a missing `BUDGET_KEY_OPENCODE`. The procedure renames them in the same step as the pull.
- secrets-service without `KEY_OPENCODE`: every `./rapidselector.sh` command stops naming it. The procedure's secret step comes right after the pull.
- `key-thinkrail` still active in LiteLLM after the switch: the procedure deletes it first and checks the key list after `setup-keys.sh`.
- A second key for one client pushing the key budgets in `team-production` over its budget: covered by the deletion above.

---

### Task 1: Rename in scripts, config examples and tests

**Files:**
- Modify: `scripts/lib.sh` (secret list, home settings list, the `*_RPM | *_TPM` case), `scripts/setup-keys.sh` (header comments, `require_env`, `MODELS_*`, `ensure_key`, the printing loop), `.env.example` (lines 44–45), `config/home.example.env` (comments and the three settings), `config/README.md` (line 8)
- Test: `tests/rapidselector.bats`, `tests/gateway-api.bats`, `tests/keys.bats`, `tests/checks.bats`

- [ ] **Step 1: Apply the name mapping to the four test files.** The test `"thinkrail key has its budget and limits from home.env"` becomes `"opencode key has its budget and limits from home.env"`; `"home.env: a ThinkRail limit that is not a whole number"` becomes `"home.env: an opencode limit that is not a whole number"`, with `OPENCODE_TPM` in its `sed` and message.
- [ ] **Step 2: Apply the mapping to the scripts and config examples.**
- [ ] **Step 3: Verify nothing is left.** Run: `grep -rn -i thinkrail scripts tests config .env.example` — Expected: no output. Run: `bash -n scripts/lib.sh scripts/setup-keys.sh` — Expected: no output.
- [ ] **Step 4: Run the suites that need no Docker.** Run: `npx --yes bats@1.11.0 tests/ops-logic.bats tests/smoke-args.bats` — Expected: all pass. The Docker suites (`tests/run.sh`) run in the cloud sandbox before merge.
- [ ] **Step 5: Commit** — `git commit -m "key-thinkrail becomes key-opencode in scripts and tests"`

### Task 2: Current docs and new records

**Files:**
- Modify: `README.md` (lines 93, 163, 251), `docs/requirements.md` (21), `docs/user-guide.md` (51, 100, 124), `docs/onboarding.md` (30), `docs/roadmap.md` ("Now"), `docs/decisions.md` (new entry after 2026-12-01/02 entries, in date order), `docs/provider-facts.md` (new `## opencode` section after `## ThinkRail`)
- Create: `docs/test-procedures/switch-to-opencode.md`

- [ ] **Step 1: Apply the mapping to README, requirements, user guide and onboarding.**
- [ ] **Step 2: Decision entry `### 2026-12-02: opencode replaces ThinkRail; its key gets a new value`:** why (owner's switch), the rule applied (2026-11-29, keys follow products, one client per key), the old key deleted first because a new value makes a new key (finding 30), budget and limits unchanged, the new key's monthly spend starts at $0 under `team-production`'s cap.
- [ ] **Step 3: provider-facts section `## opencode`, `### Docs read 2026-12-02`:** sources https://opencode.ai/docs/config/, /providers/, /models/ (the /share/ page answered 404). Facts: a custom provider via `@opencode/ai/providers/openai-compatible` with `settings.baseURL` and `env`; a models.dev catalogue, no documented switch to stop fetching it; `update` is `disable`/`notify`/`auto`, default `notify`; no documented separate model for titles or summaries; compaction settings exist (`auto`, `keep`, `buffer`); no documented telemetry setting. To be checked in practice: calls it makes by itself, and sharing.
- [ ] **Step 4: Test procedure** with the steps from the spec, in the format of `docs/test-procedures/switch-to-vmodels.md` (what to run, what to see, cost), short command lines only:
  1. LiteLLM admin UI (`http://<host>:4000/ui`, Virtual Keys): delete `key-thinkrail`.
  2. `git pull`, then `sed -i -e 's/^BUDGET_KEY_THINKRAIL=/BUDGET_KEY_OPENCODE=/' -e 's/^THINKRAIL_RPM=/OPENCODE_RPM=/' -e 's/^THINKRAIL_TPM=/OPENCODE_TPM=/' config/home.env`, then `grep -c OPENCODE config/home.env` shows `3`.
  3. secrets-service: as its runbook (production repo, `secrets-service/CLAUDE.md`, rapidselector entry): add `KEY_OPENCODE` as `sk-$(openssl rand -hex 24)`, remove `KEY_THINKRAIL`, compare, write, read back, `./rapidselector.sh run-script true` prints `secrets ok`. With `SECRETS_SOURCE=env`: the same change in `.env`.
  4. `./rapidselector.sh run-script scripts/setup-keys.sh`: a row `key-opencode team-production 10 30d 1 30 1000000`, no `key-thinkrail`.
  5. Read `KEY_OPENCODE` into opencode with the runbook's "Reading one value for a client" (field `KEY_OPENCODE`), never into a conversation.
  6. First opencode session: LiteLLM Logs, key `key-opencode`: every call on `vmodel-coding`, cost above 0; note calls the owner did not start. Claude records the result in `provider-facts.md` and `decisions.md`, "Tested in practice".
  Cost: steps 1–5 nothing; step 6 the owner's own session.
- [ ] **Step 5: Roadmap "Now":** a line for this switch (procedure to run), and "After the next ThinkRail session" becomes "After the first opencode session"; the ideas that name ThinkRail name opencode where they still apply (drop "ThinkRail's effort control (`reasoning: true` in its `models.json`…)", which was ThinkRail-specific).
- [ ] **Step 6: Verify.** Run: `grep -rn -i thinkrail README.md docs/requirements.md docs/user-guide.md docs/onboarding.md` — Expected: no output.
- [ ] **Step 7: Commit** — `git commit -m "docs: opencode replaces ThinkRail; procedure for the new key"`

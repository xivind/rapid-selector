# keys.bats test 3 waits for spend to settle: plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** `tests/keys.bats` test 3 ("second run changes nothing unexpected") no longer fails when spend from earlier calls arrives after its fixed `sleep 12` (one failure in four cloud runs on LiteLLM v1.110.4).

**Architecture:** a helper in `tests/keys.bats`, `wait_for_settled_state`, polls `all_state` every 2 seconds until it has not changed for 15 seconds, longer than LiteLLM's 10-second spend write interval, with a 120-second ceiling that fails with a clear message.

**Tech stack:** bash, bats 1.11.0, level 1 against the fake upstream.

**Spec:** the owner's request of 2026-12-02; `docs/roadmap.md`, "Now".

## Global constraints

- No money: level 1 only. The stable window must be longer than one write interval (10 s).

## Review focus

- Spend that never settles: the test fails at the ceiling, naming the wait, not with a diff of a moving state.

---

### Task 1: wait until the state stops changing

**Files:** `tests/keys.bats`.

- [ ] Replace `sleep 12` with `wait_for_settled_state`; check the ceiling's message by running it with a ceiling below the quiet window.
- [ ] `tests/run.sh tests/keys.bats` five times in a row, all passing; then the full suite.
- [ ] Roadmap "Now", and a dated fact in `docs/provider-facts.md`.

# key-thinkrail becomes key-opencode: design

Date: 2026-12-02. Status: approved by the owner, 2026-12-02. A small change.

## Intent

The owner replaces ThinkRail with opencode as the coding agent on `vmodel-coding`. Keys are named
after the client that uses them and get a new value when the product behind them changes
(`docs/decisions.md`, 2026-11-29), so `key-thinkrail` is replaced by `key-opencode`, with a new
value. One client per key at a time.

## Goals, non-goals, anti-goals

- **Goals:** `key-opencode` in team `team-production`, calling only `vmodel-coding`, with ThinkRail's
  budget and limits ($10 in the owner's home, 30 calls and 1,000,000 tokens a minute); its value in
  secrets-service as `KEY_OPENCODE`; `key-thinkrail` and `KEY_THINKRAIL` gone.
- **Non-goals:** setting up opencode itself (the owner's `production` repository, its own session,
  which also covers opencode's session sharing and any calls it makes of its own); a different
  budget or limit; any other key.
- **Anti-goals:** the old value still working anywhere; two production keys for one client (the
  key budgets in `team-production` would then add up to more than its budget); rewriting dated
  records that name ThinkRail.

## Approaches

1. **New value, old key deleted first (chosen by the owner).** `setup-keys.sh` finds a key by its
   value, so a new value makes a new key and leaves the old one working (finding 30). So
   `key-thinkrail` is deleted in LiteLLM's admin UI first. This month's spend starts at $0 on the
   new key; `team-production`'s budget still caps it.
2. **Same value, renamed.** `setup-keys.sh` would update the alias in place and keep the spend.
   Rejected: ThinkRail still holds the value, which breaks one client per key and the rule above.
3. **New value under the old name.** Rejected: names follow products.

## Design

- **Renamed in code, tests and current docs:** `KEY_THINKRAIL` → `KEY_OPENCODE`,
  `BUDGET_KEY_THINKRAIL` → `BUDGET_KEY_OPENCODE`, `THINKRAIL_RPM`/`THINKRAIL_TPM` →
  `OPENCODE_RPM`/`OPENCODE_TPM`, `MODELS_THINKRAIL` → `MODELS_OPENCODE`, `key-thinkrail` →
  `key-opencode`, "ThinkRail" → "opencode" where the text says how things are now.
- **Kept as they are:** dated entries in `docs/decisions.md` and `docs/provider-facts.md`, and
  `docs/test-procedures/switch-to-vmodels.md`, a record of 2026-11-29.
- **New:** a decision entry for 2026-12-02; an opencode section in `docs/provider-facts.md` with
  what its docs say today (and what they leave out); a test procedure,
  `docs/test-procedures/switch-to-opencode.md`; the roadmap's "Now".
- **The owner's steps on the host:** delete `key-thinkrail` in the admin UI; pull and rename the
  three settings in `config/home.env`; in secrets-service, replace `KEY_THINKRAIL` with a new
  `KEY_OPENCODE` (read, change, compare, write, as in its runbook); run `setup-keys.sh`; read the
  value into opencode; in the first session, check LiteLLM's Logs page (every call on
  `vmodel-coding` with a cost above zero; note any call the owner did not start). No container
  reads the key, so nothing restarts.
- **Cost:** nothing until opencode's first session, which is the owner's own use.

## Left to the builder

The exact wording, and the `sed` line for `config/home.env`.

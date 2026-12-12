# Operator scripts

What is left here after the configurator took over (`docs/decisions.md`, 2026-12-06): the configurator's page does the day-to-day work that `status.sh`, `reconcile.sh`, `check-prices.sh`, `setup-keys.sh`, `smoke-test.sh`, `copy-config.sh` and `write-metrics.sh` did ([`docs/user-guide.md`](../docs/user-guide.md)). They are in git history, not here.

Run every script from the repository on the host. Scripts that need secrets or settings run through `./rapidselector.sh run-script`, which loads them from `.env` or secrets-service first.

## The scripts

| Script | What it does | When | Secrets | Cost | Exit codes |
|---|---|---|---|---|---|
| `try-key.sh <model> [model...]` | One tiny call per model with a client's key, which you paste and which never shows; prints each model's HTTP status and recorded cost. Run it through `./rapidselector.sh run-script`, on the gateway's host | After making a client's key, to see it call only its own models | the key you paste (and `RAPIDSELECTOR_LAN_ADDRESS`, `GATEWAY_PORT`, which `rapidselector.sh` gives it) | a fraction of a cent per model answered 200 | 0, 2 no model, no key, or not run through `rapidselector.sh` |
| `lib.sh` | Loads the settings and secrets for `rapidselector.sh`; the only list of secret names. Sourced, not run | | | | 2, 3, 4 (below) |

`./rapidselector.sh` itself: `update` pulls the images and rebuilds the configurator; `restart gateway` makes the gateway read the `config/gateway.yaml` the configurator wrote, which checked the rules before writing. Every command but `run-script` exits `2` when `config/gateway.yaml` is missing, naming the example to copy.

## Exit codes

| Code | Meaning | What to do |
|---|---|---|
| 0 | All well | Nothing |
| 2 | Wrong usage, or a file is missing | The line starting `rapidselector:` says what |
| 3 | A setting or secret is missing (`lib.sh`) | The line names it; fill it in `.env` or secrets-service |
| 4 | secrets-service unreachable or refusing (`lib.sh`, before anything runs) | Check secrets-service and its token file |

## Tests

Test-only scripts live in `tests/`, not here: the bats suites, the fakes, `check-arm64.sh`, and `drain-balance.sh` (phase 0's balance test, which spends real money). `try-key.sh` is tested in `tests/try-key.bats`, `rapidselector.sh` and `lib.sh` in `tests/rapidselector.bats` (README, "For developers").

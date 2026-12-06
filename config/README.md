# config/: this home's own files

**The rule: `configurator/` and `scripts/` are what runs, the same for everyone; `config/` is what is yours.** Everything that differs from one home to the next, apart from the secrets and what the configurator keeps in its own database, is here, and `notes.md` holds why. The files are ignored by git, so an update never conflicts with them. The examples beside them are in git, as a starting point.

| File | What it holds | Written by | Read by |
|---|---|---|---|
| `gateway.yaml` | The gateway's configuration: every virtual model and model@host name, pinned to one model and host with its prices and `max_tokens`; the global budget; LiteLLM's other settings. LiteLLM's own format | The configurator, at **Apply** and at every change after it. Do not edit it: the next change writes it again | The gateway (mounted at `/app/config.yaml`), at its start |
| `model-findings.md` | What testing models showed in this home: quality, tool calling, speed and cost, per model and host | You, in the configurator's Insights tab (**Edit**) | You, and an agent working on this home |
| `notes.md` | This home's own notes: why a budget or limit is what it is, what each client was promised, your own test results, each with a date. What is of use to any home goes to `docs/decisions.md` instead | You | You, and an agent working on this home |
| `home.env` | The older scripts' settings (budgets, allowed hosts, apps), until they are removed. The configurator does not read it | You | `scripts/setup-keys.sh`, `scripts/check-prices.sh`, `scripts/copy-config.sh` |
| `gateway.example.yaml`, `model-findings.example.md`, `home.example.env`, `notes.example.md` | The starting point: the five virtual models and a few model@host names with modest budgets, with a comment on every setting; the headings for your findings and notes | git | The configurator, at its first start (`gateway.example.yaml`; the findings example until you first save yours); the tests; you, once |

No secrets go here: they stay in `.env` (or secrets-service), which never leaves the host. The configurator's own database (models, clients, budgets, settings) is in the Docker volume `rapidselector_configdata`, not here; the README's "Backups" says how to copy it.

## Starting from the examples

```bash
cp config/gateway.example.yaml config/gateway.yaml
cp config/home.example.env config/home.env
cp config/notes.example.md config/notes.md
```

The gateway needs a `gateway.yaml` to start, so it runs on the example's until the configurator's first **Apply** replaces it. `./rapidselector.sh` refuses to start without `gateway.yaml` and `home.env`, and never falls back to an example. `model-findings.md` is made the first time you save the findings in the Insights tab.

## Changing models, clients and budgets

In the configurator's page, `http://<host>:4020` (`docs/user-guide.md`). It checks every change against fixed rules before it saves anything, then writes `gateway.yaml` and keeps LiteLLM's teams, keys and budgets matching. A change to `gateway.yaml` takes effect when the gateway restarts: the page shows a banner with the command, `./rapidselector.sh restart gateway`. No commit is needed: there is no history of a home's settings in git.

A home that still runs on the scripts edits `gateway.yaml` and `home.env` by hand, as `config/home.example.env`'s comments and `scripts/README.md` describe, until it switches ([`docs/test-procedures/configurator-first-setup.md`](../docs/test-procedures/configurator-first-setup.md)).

## For developers

The level 1 tests run against the example files: `tests/helpers.bash` sets `RAPIDSELECTOR_GATEWAY_CONFIG` and `RAPIDSELECTOR_HOME_ENV` to them, and the scripts and `docker-compose.yml` read those two variables. They exist for the tests only. The configurator's own tests (`configurator/tests/`) start it from `gateway.example.yaml` too. A home's own entries are checked by the configurator at every change and against OpenRouter's live list every hour, and by the smoke test on the host.

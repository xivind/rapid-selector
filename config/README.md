# config/: this home's own settings

**The rule: `scripts/` is what runs, the same for everyone; `config/` is what is yours.** The two settings files here hold everything that differs from one home to the next, apart from the secrets, and `notes.md` holds why. All three are ignored by git, so an update never conflicts with them. The examples beside them are in git, as a starting point.

| File | What it holds | Read by |
|---|---|---|
| `gateway.yaml` | The allowlist: the five vmodels and the experiment names, each pinned to one model and host with its prices (input, output and, where the endpoint caches, cache read) and `max_tokens`; the global budget (`litellm_settings.max_budget`); LiteLLM's other settings. LiteLLM's own format | The gateway (mounted at `/app/config.yaml`), `scripts/check-prices.sh`, `./rapidselector.sh restart gateway` |
| `home.env` | The team and key budgets, the rate limits of Node-RED and opencode, your own apps (`APP_KEYS`, [below](#your-own-apps)), the account's allowed providers (`ALLOWED_HOSTS`), and optionally `RAPIDSELECTOR_REMOTE_DIR` for `copy-config.sh`. `KEY=VALUE` lines, read literally | `scripts/setup-keys.sh`, `scripts/check-prices.sh`, `scripts/copy-config.sh` |
| `notes.md` | This home's own notes: why a budget or limit is what it is, what each app of yours was promised, your own test results, each with a date. What is of use to any home goes to `docs/decisions.md` instead | You, and an agent working on this home |
| `gateway.example.yaml`, `home.example.env`, `notes.example.md` | The starting point: a small allowlist (the five vmodels, a few experiment names), modest budgets and no apps, with a comment on every setting; the headings for your notes | Only the tests, and you, once |

No secrets go here: they stay in `.env` (or secrets-service), which never leaves the host.

## Starting from the examples

```bash
cp config/gateway.example.yaml config/gateway.yaml
cp config/home.example.env config/home.env
cp config/notes.example.md config/notes.md
```

Then edit both. Every script refuses to run without its file, and never falls back to an example, so a home never runs on the example's budgets by accident.

- **All five vmodels must stay** in `gateway.yaml`: `vmodel-simple-agent`, `vmodel-advanced-agent`, `vmodel-simple-chat`, `vmodel-advanced-chat` and `vmodel-coding`. The rules check refuses a file with one missing (`FAIL vmodels: missing <name>`), and so do `restart gateway` and `setup-keys.sh`.
- **A client's background calls use the cheapest model its key may call.** Open WebUI's titles use `vmodel-simple-chat` (`docker-compose.yml`), so it must stay the cheaper of Open WebUI's two vmodels: Open WebUI cannot hide its title model from the picker.
- **`ALLOWED_HOSTS`** must match the allowed providers in your OpenRouter account's settings.
- **The two team budgets add up to no more than `max_budget`** in `gateway.yaml`, and each team's key budgets add up to no more than the team's: in `team-production` Open WebUI's, Node-RED's, opencode's and every app's, in `team-experiments` the system tests' (`docs/user-guide.md`, "Change a budget"). The rules check refuses a sum above either.

`scripts/check-prices.sh --rules-only` checks both settings files against these rules, and against `CLAUDE.md`'s rules for every entry; `./rapidselector.sh restart gateway` and `copy-config.sh to` run it first and refuse a broken rule.

## Your own apps

An app of your own that calls the gateway (a Node-RED flow family of its own, an app in a container) gets its own key, listed in `home.env`. No app is named in `scripts/`, so another home never needs your app's key or secret. An example, for an app called les-causeurs:

```
APP_KEYS=les-causeurs
APP_LES_CAUSEURS_BUDGET=1
APP_LES_CAUSEURS_MODELS=vmodel-simple-agent vmodel-advanced-agent vmodel-simple-chat vmodel-advanced-chat vmodel-coding
APP_LES_CAUSEURS_RPM=120
APP_LES_CAUSEURS_TPM=1000000
```

- **`APP_KEYS`:** the apps, separated by spaces; empty or absent means none. A name is lowercase letters, digits and `-`, and not a built-in client's (`open-webui`, `node-red`, `opencode`, `system-tests`, `system-scripts`).
- **Each listed app needs all four settings,** `APP_<APP>_BUDGET`, `_MODELS`, `_RPM` and `_TPM`, with `<APP>` in upper case and `-` as `_`: a budget in USD, counted in `team-production`'s key budgets; the vmodels its key may call, vmodels only (the rules check refuses a `model@host` name); its limits per minute, in requests and in input plus output tokens. Every app is an automated client, so none may go without a cap and limits (`CLAUDE.md`, principle 1).
- **Its key** is `key-<app>` in `team-production`, made by `scripts/setup-keys.sh`, with the same routes as the other keys. **Its secret** is `KEY_<APP>`, in `.env` or secrets-service (`.env.example`); only `setup-keys.sh` requires it.
- **Lines for an app not in `APP_KEYS` are ignored.** Taking an app out of `APP_KEYS` does not delete its key: `setup-keys.sh` names it as an unknown key in `team-production` until you delete it in LiteLLM's admin UI.

Steps: `docs/user-guide.md`, "Add a key for your own app".

## Edit here, apply there

Edit the files on the host, or on another machine in a clone of its own and copy them to the host over SSH:

```bash
scripts/copy-config.sh to   <user>@<host>   # this machine -> the host, after the rules check
scripts/copy-config.sh from <user>@<host>   # the host -> this machine, asking before it overwrites
```

It copies exactly the two settings files (not `notes.md`), asks for `user@host` if not given, and `ssh` asks for the password once. After `to`, run the steps it prints on the host: `./rapidselector.sh restart gateway`, and `setup-keys.sh` if a name or a budget changed. No commit is needed: there is no history of a home's settings in git.

The folder on the host is the same place under the home directory as this clone, or `RAPIDSELECTOR_REMOTE_DIR` in `home.env`.

## For developers

The level 1 tests run against the example files: `tests/helpers.bash` sets `RAPIDSELECTOR_GATEWAY_CONFIG` and `RAPIDSELECTOR_HOME_ENV` to them, and the scripts and `docker-compose.yml` read those two variables. They exist for the tests only. A home's own entries are covered by the rules check at every copy and restart, by `check-prices.sh`'s online price check, and by the smoke test on the host.

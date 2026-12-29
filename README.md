# rapid-selector

A small, self-hosted gateway and lab for open-weight language models through OpenRouter, with hard cost control. It runs on a Raspberry Pi 5 on the home network and serves two uses: testing and comparing models, and standing use from Node-RED and apps.

Everything goes through one gateway ([LiteLLM](https://docs.litellm.ai/)): only allowlisted models, each pinned to one OpenRouter host with zero data retention, budgets per team and key, and a spend log. Chat runs in [Open WebUI](https://docs.openwebui.com/). The models, clients, budgets and settings are kept in the **configurator**, a web page of our own that checks every change against fixed rules, writes the gateway's configuration and keeps its keys and budgets matching. The rules behind the design are in `CLAUDE.md`; requirements, decisions and dated facts are in `docs/`.

[![Apps on the home network call LiteLLM, which calls OpenRouter, which passes each call to a model host](docs/images/with-gateway.svg)](docs/images/with-gateway.svg)

Apps on the home network never talk to a model provider themselves. They call one gateway, LiteLLM, each with its own key and budget. The gateway sends the call to OpenRouter, a broker, which passes it to the one model host we have chosen for that model. Provider keys stay in one place, and so does the limit on what can be spent.

OpenRouter is our choice; the dashed parts show what the same design leaves room for.

## Where to read what

| When you want to | Read |
|---|---|
| Understand how it works | [`docs/how-it-works.md`](docs/how-it-works.md), also in the configurator's Docs tab |
| Set it up on a new host | This README, "First setup" |
| Prove that the limits, alerts and backups work, once on a new host | [`docs/test-procedures/initial-setup-walkthrough.md`](docs/test-procedures/initial-setup-walkthrough.md), alongside "First setup" |
| Set up the configurator, or switch a home that runs on the scripts to it | [`docs/test-procedures/configurator-first-setup.md`](docs/test-procedures/configurator-first-setup.md) |
| Do an everyday task: change a model, a client or a budget, update an image | [`docs/user-guide.md`](docs/user-guide.md) |
| Stop all spending now | This README, ["Stopping all spending"](#stopping-all-spending-manual-kill-switch) |
| Try a client's key, or read `rapidselector.sh`'s exit codes | [`scripts/README.md`](scripts/README.md) |
| Change this home's own settings: models, clients, budgets | The configurator, `http://<host>:4020`; what `config/` holds: [`config/README.md`](config/README.md) |
| Find your way in LiteLLM's admin UI and OpenRouter's dashboard | [`docs/onboarding.md`](docs/onboarding.md) |
| Understand why things are the way they are | `CLAUDE.md` (the rules), [`docs/requirements.md`](docs/requirements.md), [`docs/decisions.md`](docs/decisions.md), [`docs/provider-facts.md`](docs/provider-facts.md) |
| See what testing models showed, and which is good enough for what | Your home's own findings, `config/model-findings.md`, in the configurator's Insights tab (start from [`config/model-findings.example.md`](config/model-findings.example.md)) |
| See where the work stands and what is next | [`docs/roadmap.md`](docs/roadmap.md) |
| Change the code or run the tests | This README, ["For developers"](#for-developers) |

## What runs

| Service | Container | Address | What |
|---|---|---|---|
| `gateway` | `rapidselector-gateway` | `http://<host>:4000` | OpenAI-compatible API for every client. Admin UI at `http://<host>:4000/ui`, user `admin`, password `LITELLM_UI_PASSWORD` |
| `chat` | `rapidselector-chat` | `http://<host>:4010` | Open WebUI |
| `db` | `rapidselector-db` | none (internal only) | Postgres for the gateway's keys, budgets and spend |
| `configurator` | `rapidselector-configurator` | `http://<host>:4020` | The models, clients, budgets and settings, the checks, and `/metrics`. Log in with `CONFIGURATOR_PASSWORD`. Built here from `configurator/`, not pulled |

Ports bind only to the host's LAN address (`RAPIDSELECTOR_LAN_ADDRESS`), never to every interface. Give the host a fixed address with a DHCP reservation on the router, or the stack will not start after an address change.

## Requirements

- A Raspberry Pi 5 (arm64) with Docker and the Compose v2 plugin (`docker compose version` works).
- `git`, `curl`, `jq` and `openssl` on the host.
- An OpenRouter account with a prepaid balance.

Containers have no memory limits (`docs/decisions.md`). On a host with little memory to spare, you may want to add your own in `docker-compose.yml`.

## First setup

Run the commands on the host, one numbered step at a time. Most secrets are generated for you, and only the OpenRouter keys have to be fetched by hand: the gateway's, and optionally a management key.

### 1. Prepare OpenRouter

In OpenRouter's dashboard:

1. Turn **auto top-up off**.
2. Turn off prompt logging and every opt-in to data collection, and require zero data retention for the account.
3. Create an API key for the gateway with a **monthly credit limit**. Set it a little above the gateway's global budget (`max_budget` in `config/gateway.yaml`, $10 in the example), and lower the budgets if you set a lower limit (see [Teams, keys and budgets](#teams-keys-and-budgets)). Name it `rapidselector-gateway` (or give its name in the configurator's settings in step 5). The key is shown only once, so keep it at hand for step 3.
4. **Optional:** under Management API Keys, create a **read-only management key** named `rapidselector-configurator`: scope **Organization** (a workspace key cannot read the balance), access level **Read only**, an expiry of one year. The configurator holds it while it runs, to read the balance, the inference key's limit and usage, and activity. It cannot call models; a key that can also write could create and change keys, so never give the configurator one. OpenRouter's API does not say what a key may do, so the configurator cannot check this for you. Without the key, everything else works, but there is no balance check and no check that recorded spend matches what OpenRouter charged; the configurator's tiles say "Not set up", and you can add it later. It is shown only once.
5. Buy credits. The whole balance is the most you can lose, so keep it small.

### 2. Get the code and create the settings file

```bash
git clone https://github.com/xivind/rapid-selector.git
cd rapid-selector
cp .env.example .env && chmod 600 .env
hostname -I
nano .env
```

`hostname -I` prints the host's addresses. Set `RAPIDSELECTOR_LAN_ADDRESS` in `.env` to its LAN address, usually starting with `192.168.`. Addresses starting with `172.` belong to Docker. Write values without quotes, then save and exit with `Ctrl+O`, `Enter`, `Ctrl+X`.

Then this home's own gateway file, in `config/` ([`config/README.md`](config/README.md) explains each file there). Start from the example:

```bash
cp config/gateway.example.yaml config/gateway.yaml
```

The gateway starts on the example's `gateway.yaml` until the configurator writes this home's own in step 5. It is yours and ignored by git, and `./rapidselector.sh` refuses to start without it.

### 3. Create the secrets

Use **option A** unless you already run the owner's `secrets-service`.

#### Option A: in `.env` (the default)

Generate everything except the OpenRouter keys. This only fills empty lines, so running it again changes nothing:

```bash
set_secret() { sed -i "s|^$1=\$|$1=$2|" .env; }
set_secret POSTGRES_PASSWORD "$(openssl rand -hex 32)"
set_secret LITELLM_MASTER_KEY "sk-$(openssl rand -hex 24)"
set_secret LITELLM_SALT_KEY "$(openssl rand -hex 32)"
set_secret LITELLM_UI_PASSWORD "$(openssl rand -hex 16)"
set_secret WEBUI_SECRET_KEY "$(openssl rand -hex 32)"
set_secret KEY_OPEN_WEBUI "sk-$(openssl rand -hex 24)"
set_secret KEY_SYSTEM_TESTS "sk-$(openssl rand -hex 24)"
set_secret CONFIGURATOR_PASSWORD "$(openssl rand -hex 16)"
set_secret CONFIGURATOR_SECRET_KEY "$(openssl rand -hex 32)"
unset -f set_secret
```

Then add the OpenRouter keys by hand: the gateway's after `RAPIDSELECTOR_OPENROUTER_KEY=`, and the management key, if you made one, after `OPENROUTER_MANAGEMENT_KEY=` (otherwise leave it empty):

```bash
nano .env
```

Check the result. This prints each name and the length of its value, never the value itself:

```bash
awk -F= '/^[A-Z_]+=/ {print $1, length($2)}' .env
```

The 10 required secrets must all have a length above 0: 64 for `POSTGRES_PASSWORD`, `LITELLM_SALT_KEY`, `WEBUI_SECRET_KEY` and `CONFIGURATOR_SECRET_KEY`, 51 for `LITELLM_MASTER_KEY` and the two `KEY_*`, 32 for `LITELLM_UI_PASSWORD` and `CONFIGURATOR_PASSWORD`, and about 70 for the gateway's OpenRouter key (73 seen). `OPENROUTER_MANAGEMENT_KEY` is about 70 too if you made one, and 0 if not. `SECRETS_SERVICE_TOKEN_FILE` stays empty.

**Keep a safe copy of `.env` away from the host,** for example in a password manager. It is the only copy of your secrets.

#### Option B: in secrets-service

Leave the secret lines in `.env` empty, and set these settings instead, with the full path to your home folder:

```
SECRETS_SOURCE=secrets-service
SECRETS_SERVICE_URL=http://<secrets-service host>:8002
SECRETS_SERVICE_TOKEN_FILE=/home/<user>/.config/rapidselector/secrets-service.token
```

In secrets-service's admin UI, create a client named `rapidselector` and copy its token, which is shown only once. A client token can read and overwrite every secret in the service, so it stays in a private file. Run `read` on its own: it shows nothing while it waits. Paste the token and press Enter, then run the rest:

```bash
mkdir -p ~/.config/rapidselector && chmod 700 ~/.config/rapidselector
read -rs TOKEN
```

```bash
(umask 077; printf '%s\n' "$TOKEN" > ~/.config/rapidselector/secrets-service.token)
unset TOKEN
```

Do the same with the gateway's OpenRouter key:

```bash
read -rs ORKEY
```

And with the management key, if you made one. If not, just press Enter: an empty value counts as not set.

```bash
read -rs MGMTKEY
```

Generate the other secrets into a temporary private file. Do this **only once**, because a second run followed by the upload below replaces every secret:

```bash
touch "$HOME/rapidselector-secrets.json"
chmod 600 "$HOME/rapidselector-secrets.json"
SECRET_ARGS=(
  --arg POSTGRES_PASSWORD "$(openssl rand -hex 32)"
  --arg LITELLM_MASTER_KEY "sk-$(openssl rand -hex 24)"
  --arg LITELLM_SALT_KEY "$(openssl rand -hex 32)"
  --arg LITELLM_UI_PASSWORD "$(openssl rand -hex 16)"
  --arg RAPIDSELECTOR_OPENROUTER_KEY "$ORKEY"
  --arg WEBUI_SECRET_KEY "$(openssl rand -hex 32)"
  --arg KEY_OPEN_WEBUI "sk-$(openssl rand -hex 24)"
  --arg KEY_SYSTEM_TESTS "sk-$(openssl rand -hex 24)"
  --arg OPENROUTER_MANAGEMENT_KEY "$MGMTKEY"
  --arg CONFIGURATOR_PASSWORD "$(openssl rand -hex 16)"
  --arg CONFIGURATOR_SECRET_KEY "$(openssl rand -hex 32)"
)
jq -n "${SECRET_ARGS[@]}" '{blob: $ARGS.named}' > "$HOME/rapidselector-secrets.json"
unset SECRET_ARGS ORKEY MGMTKEY
```

Store them as the secret `rapidselector`, and read back the names and lengths. Replace `<secrets-service host>` first:

```bash
SERVICE=http://<secrets-service host>:8002
T=~/.config/rapidselector/secrets-service.token
curl -sS -X PUT -H "Authorization: Bearer $(cat $T)" -H 'Content-Type: application/json' --data "@$HOME/rapidselector-secrets.json" "$SERVICE/secrets/rapidselector"; echo
curl -sS -H "Authorization: Bearer $(cat $T)" "$SERVICE/secrets/rapidselector" | jq -r '.blob | to_entries[] | "\(.key) \(.value | length)"'
```

Expect a line with `"status":"success"`, then 11 names: all with lengths above 0, except `OPENROUTER_MANAGEMENT_KEY` at 0 if you made no management key. Delete the temporary file only then:

```bash
rm ~/rapidselector-secrets.json
```

The stored secrets are only as safe as secrets-service's own backup, which also needs its encryption key kept away from its host.

#### Either way

**`LITELLM_SALT_KEY` must never change after the first start,** or the stored provider keys become unreadable. A database backup is useless without it.

**`CONFIGURATOR_PASSWORD`** is the password you log in to the configurator with. **`CONFIGURATOR_SECRET_KEY`** signs its login cookie; changing it logs everyone out.

**Your own apps** need no secret here: each gets its key from the configurator (**New client**), shown once, for you to store where the app keeps it.

### 4. Start everything

```bash
./rapidselector.sh up
```

The containers run in the background, and you get your prompt back when they have started. The first start takes a few minutes, as the configurator is built on the host. Then check that all four report `healthy`:

```bash
./rapidselector.sh ps
```

### 5. Set up the configurator

Follow [`docs/test-procedures/configurator-first-setup.md`](docs/test-procedures/configurator-first-setup.md) from its step 5: log in at `http://<host>:4020`, review the example's models, budgets and allowed hosts and change them to yours, **Apply**, restart the gateway, and run the smoke test from the page (under $0.01). Nothing reaches the gateway before **Apply**.

### 6. Create the Open WebUI admin account

Open `http://<host>:4010` and create the account. Only this first account can be created; sign-ups are closed after it. The model list should show exactly two names, `vmodel-simple-chat` and `vmodel-advanced-chat`: the ones its key may call. Sending a chat message costs money.

## Everyday commands

Always go through `./rapidselector.sh`: it loads the settings and secrets, then runs `docker compose` with whatever you give it.

| Command | What it does |
|---|---|
| `./rapidselector.sh up` | Start everything in the background (or apply changes to `docker-compose.yml`) |
| `./rapidselector.sh down` | Stop and remove the containers. Data in the volumes is kept |
| `./rapidselector.sh logs -f` | Follow the logs (Ctrl-C to stop following). Add a service name, e.g. `logs -f gateway` |
| `./rapidselector.sh ps` | Show the containers and their health |
| `./rapidselector.sh update` | Pull the image versions in `docker-compose.yml`, rebuild the configurator, and recreate what changed |
| `./rapidselector.sh restart gateway` | Make the gateway read the configuration the configurator wrote; the configurator's banner says when |
| `./rapidselector.sh run-script <script>` | Run one of the scripts in `scripts/` with the secrets loaded |

**Updating** one image or several, step by step, with how to find the newest version and how to go back: [`docs/user-guide.md`](docs/user-guide.md#update-one-image-or-several), "Update one image, or several".

## Teams, keys and budgets

All limits are in USD and reset on the 1st of the month at 00:00 UTC. They are set in the configurator; a new home starts from the example's (in brackets).

| Team or client | Budget | May call |
|---|---|---|
| Team `team-production` | ($6) | Virtual models only |
| Client Open WebUI, key `key-open-webui` (`KEY_OPEN_WEBUI`), built in | ($2), no rate limit: a person types | `vmodel-simple-chat` and `vmodel-advanced-chat` |
| Your clients in production (Node-RED, opencode, your apps), key `key-<name>` | Each its own, with calls and tokens a minute | The virtual models you pick |
| Team `team-experiments` | ($2) | Every name |
| Client system-tests, key `key-system-tests` (`KEY_SYSTEM_TESTS`, used by the smoke test), built in | ($1) | Every name |
| Your clients in experiments (benchmark runs), key `key-<name>` | Each its own, with calls and tokens a minute | Every name |

Every client has one key. The configurator makes the key when you press **New client**, has the gateway store it and shows it once; it keeps no copy. The two built-in clients' keys are the secrets named above, which Open WebUI and the smoke test read.

Above these comes the gateway's global budget ($10 in the example), and above that the OpenRouter key's own monthly limit (set in OpenRouter's dashboard), the actual cap. The configurator refuses a change that breaks the order: the global budget above the key's limit (checked when the management key can read it), the team budgets above the global, or a team's client budgets above the team's. Virtual keys can call only chat completions and the model list, and a request cannot change the routing or turn on OpenRouter's paid extras: the gateway removes `extra_body`, `provider`, `models`, `route`, `transforms` and `fallbacks`, the plugin fields `plugins`, `web_search_options` and `x_search_filter`, and every `openrouter:` server tool from `tools` (`gateway/request_guard.py`). Function tools pass.

How to change them: [`docs/user-guide.md`](docs/user-guide.md).

## Calling a model from Node-RED or an app

Clients call a **virtual model** (vmodel), never a specific model: a stable name set in the configurator, such as `vmodel-simple-agent`. The model behind it can change without touching the client.

```bash
curl http://<host>:4000/v1/chat/completions \
  -H "Authorization: Bearer $KEY" \
  -H "Content-Type: application/json" \
  -d '{"model": "vmodel-simple-agent", "max_tokens": 200, "messages": [{"role": "user", "content": "Is this event important? Door opened at 03:12."}]}'
```

`<host>` is the name of the host running the gateway, and `$KEY` the client's key from the configurator. Any OpenAI-compatible client works with base URL `http://<host>:4000/v1` and the client's own key. In Node-RED, use an HTTP request node with these headers.

**Every client must:**
- use a fixed timeout, and treat a failed call as "skip this step and log it": models are an enhancement, nothing at home may depend on them;
- retry at most once, and only on a timeout or a 5xx answer;
- never retry a budget or limit error: HTTP 422 with `"type": "budget_exceeded"` from the gateway, or 402 or 403 with `limit_source` in the message, passed on from OpenRouter. One exception: 402 with `openrouter_in_flight_budget` is temporary and may be retried after a wait;
- keep `max_tokens` small and the input short. The gateway's default `max_tokens` is only a default; a client that asks for more gets more;
- never send work data, health data or other personal data, and check log input for it first.

## Open WebUI settings

Open WebUI's settings are fixed by environment variables in `docker-compose.yml` (`ENABLE_PERSISTENT_CONFIG=False`). A switch flipped in its admin panel works until the next restart and is then gone. To change a setting, change `docker-compose.yml`, commit it, and run `./rapidselector.sh up`, which recreates only `chat`.

Background calls: chat titles are generated through `vmodel-simple-chat`, which is enough for a title; tags, follow-up suggestions, autocomplete, web search and image generation are off for now (revisited in `docs/roadmap.md`, parked options).

## Backups

Four things hold a home's state: the gateway's database (keys, budgets, spend), Open WebUI's data, the configurator's database (models, clients, budgets, settings), and `config/` (the gateway file the configurator wrote, your findings and notes). Git ignores `config/`, so nothing but a backup keeps it. Back up all four nightly with your own backup system, or by hand on the host, in the clone:

```bash
docker exec rapidselector-db pg_dump -U litellm litellm > "litellm-$(date +%F).sql"
```

```bash
docker stop rapidselector-chat
docker run --rm -v rapidselector_chatdata:/data -v "$PWD":/backup postgres:17.11-alpine tar czf "/backup/chatdata-$(date +%F).tgz" -C /data .
docker start rapidselector-chat
```

```bash
./rapidselector.sh exec -T configurator python -m app.storage.backup > "configurator-$(date +%F).sqlite"
```

```bash
tar czf "config-$(date +%F).tgz" config
```

The configurator's copy is consistent while it runs: SQLite's own backup, read through the container, never a copy of a file in use. Neither it nor `config/` holds a secret. To restore `config/`, unpack the archive in the clone (`tar xzf config-YYYY-MM-DD.tgz`), then `./rapidselector.sh restart gateway`. Restoring the databases is not yet written or tested: ask before relying on it.

Keep the secrets (at least `LITELLM_MASTER_KEY`, `LITELLM_SALT_KEY` and the built-in clients' keys) safely with the backups: without the salt key, a restored database cannot read its stored provider keys.

## Stopping all spending (manual kill switch)

Two ways that do not depend on anything else running (not even secrets-service):
1. In OpenRouter's dashboard, disable the gateway's inference key (`rapidselector-gateway`). This stops everything at once: no call can reach any host. Enable it again in the same place.
2. On the host, stop the gateway with plain Docker:
   ```bash
   docker stop rapidselector-gateway
   ```
   Start it again with `./rapidselector.sh up`.

To stop one client but keep the rest, block its key in LiteLLM's admin UI (`http://<host>:4000/ui`, Virtual Keys), or delete the client in the configurator. The configurator warns while the inference key is disabled.

Afterwards, LiteLLM's admin UI and OpenRouter's activity page show what was spent, and the cause goes in your home's own notes, `config/notes.md` (or in `docs/decisions.md`, if it is a lesson for every home). It costs nothing; it stops cost.

## Optional: cost figures in Prometheus

Off by default. With Prometheus already in your home, switch on **Metrics endpoint** in the configurator's Settings and add `http://<host>:4020/metrics` as a scrape target (in your home's own Prometheus configuration). It needs no password: it is on the LAN only and holds no secret. It serves the results of the configurator's last checks, never calling out on a scrape, every name prefixed `rapidselector_`:

- From the status check (every 15 minutes): `openrouter_balance_usd`, `openrouter_key_limit_usd`, `openrouter_key_remaining_usd`, `openrouter_key_usage_month_usd`, `openrouter_key_disabled` (0 or 1), `management_key_days_left`, `status_warnings`, `status_last_run_timestamp_seconds`.
- From reconciliation (daily at 06:00 UTC): `reconcile_flagged_lines`, `reconcile_max_abs_diff_usd`, `reconcile_window_days`, `reconcile_last_run_timestamp_seconds`.
- From the price check (hourly): `price_mismatch` (per name, in the label `model`: 1 if its endpoint or prices no longer match OpenRouter's live list; one alert rule on it covers every name, added and removed ones too), `prices_last_run_timestamp_seconds`.

A figure the configurator cannot read (no management key, one that may not read it, or OpenRouter unreachable) is left out. The names and meanings of the first two groups are those the former `status.sh --prometheus` and `reconcile.sh --prometheus` printed, so alerts and dashboards built on them keep working; a home that fed them through the former `scripts/write-metrics.sh` and `node_exporter`'s textfile collector removes that cron line and the two files it wrote. An alert on `*_last_run_timestamp_seconds` catches checks that stopped; a price check that runs but cannot reach OpenRouter shows as `price_mismatch` missing. The alert rules and the dashboard belong to the home's own repository, not to this one.

## For developers

Code and tests are developed in a cloud sandbox without access to the Pi. The level 1 tests run the real images against a fake OpenRouter, cost nothing, and must not run on a host where rapid-selector is running.

**Which tests, and when.** There is no CI: the developer (or the agent doing the work) runs the tests, and nothing runs them on a push.

| What | Tests | When | Where |
|---|---|---|---|
| The configurator's tests (`configurator/tests/`) | The configurator's code | During every change to the configurator (a failing test first), and before every commit that touches it | Any machine with Python 3.11; no Docker, no cost |
| Level 1 (`tests/run.sh`, every `tests/*.bats`) | The real stack against a fake OpenRouter: the gateway's config, budgets and request guard, each key's limits, Open WebUI, Compose, `rapidselector.sh`, and the configurator against real LiteLLM | When a piece of work that changes what runs is finished, before it is merged: code, `docker-compose.yml`, an image version (above all a LiteLLM or Open WebUI update), or the example gateway config. Not for a change to docs only | A cloud sandbox with Docker, never the host |
| The configurator's checks | Not code: the live home's balance, prices, recorded spend and keys | On their own, in the running configurator (status every 15 minutes, prices hourly, reconciliation daily); the smoke test when asked, at a small cost | The host |
| The test procedures (`docs/test-procedures/`) | What needs the Pi or real money | Once per setup or switch, step by step, with the owner | The host |

- **The configurator's tests** need Python 3.11 and no Docker, network or key, and fail below 90% coverage:
  ```bash
  cd configurator && uv venv -p 3.11 .venv && uv pip install -r requirements-dev.txt && .venv/bin/pytest
  ```
  Without uv: `python3.11 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`. To look at the pages, `.venv/bin/python -m tests.devserver` serves them on `http://127.0.0.1:8020` against the tests' fakes (password `test-password-not-real`), at no cost.
- **Run the whole level 1 suite** (when: the table above):
  ```bash
  tests/run.sh
  ```
  In the cloud sandbox, start Docker first: `dockerd > /tmp/dockerd.log 2>&1 &`.
  The cloud sandbox's proxy has its own certificate, which `pip` inside `docker build` does not trust, so the configurator's image fails to build there with `CERTIFICATE_VERIFY_FAILED`. Before `tests/run.sh`, rebuild the local base image with the sandbox's certificates added (`docs/provider-facts.md`, "Docker in the cloud sandbox", 2026-12-07):
  ```bash
  mkdir -p /tmp/pybase && cp /etc/ssl/certs/ca-certificates.crt /tmp/pybase/ca.crt
  printf 'FROM python:3.11.18-slim\nCOPY ca.crt /etc/ssl/certs/sandbox-ca.crt\nENV PIP_CERT=/etc/ssl/certs/sandbox-ca.crt\n' > /tmp/pybase/Dockerfile
  docker pull python:3.11.18-slim && docker build -t python:3.11.18-slim /tmp/pybase
  ```
  Only pip's trust changes, and only in that sandbox's image cache. Keep the version in step with `configurator/Dockerfile`'s `FROM`.
- **Without Docker,** the suites that need no containers still run: `npx --yes bats@1.11.0 tests/checks.bats tests/try-key.bats`.
- **Before changing an image version:** `tests/check-arm64.sh` checks that every pinned image exists for the Pi.
- Anything that needs the Pi or real money is verified with the owner by following `docs/test-procedures/initial-setup-walkthrough.md` and `docs/test-procedures/configurator-first-setup.md`.

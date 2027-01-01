# Decisions and open questions

Decisions with their date and reason, the results of tests in practice, and what is still open. Facts about providers and tools are in `provider-facts.md`. Only what is of use to any home is kept here (2026-11-12); the step-by-step history is in git.

## Decided

### 2026-11-02: Monthly budget
Each home sets a monthly budget in its own currency, including OpenRouter's 5.5% fee on credit purchases, and records it with the reason in its own notes (`config/notes.md`). Everything below is set in USD to fit under it (2026-12-07: a home's figures are not kept here).

### 2026-11-03: The monthly cap is the key limit, not the top-up
Unspent credit carries over, so the maximum possible loss is the whole balance. The balance is kept small, and the monthly cap is the inference key's credit limit with a monthly reset. Reason: a monthly top-up does not cap monthly spend.

### 2026-11-03: `CLAUDE.md` is generic and stable
`CLAUDE.md` holds only what is always true. Requirements, roadmap, decisions and dated facts live in `docs/`. Reason: a `CLAUDE.md` that keeps changing is a moving target for every session.

### 2026-11-03: Log analysis is later
Not built now; what is needed first is that models can be called through the gateway's API with a virtual key. When it is built, what is sent may need cleaning first. Reason: logs can hold IP and MAC addresses, user names and household routines (principle 4).

### 2026-11-03: Overall design
- **Permanent use, not only a lab:** rapid-selector serves Node-RED and apps as well as experiments.
- **Models are an enhancement:** every flow must work without an answer, and the owner is told when calls fail. No automatic fallback to another model or host for now.
- **Fixed shares of the budget:** LiteLLM teams `permanent` and `experiments`; experiments can never use the permanent share.
- **The core works on its own; integrations are optional** (Prometheus and Grafana, a secret store, backup jobs, log shipping), switched on in configuration. Reason: others may use the repository.
- **Secrets are environment variables from a pluggable source:** `.env` by default, or a secret store through `rapidselector.sh`.
- **The allowlist** is LiteLLM's own config format, with roles for permanent use and `model@host` names for experiments, each with a default `max_tokens`.
- **Price drift** is caught by reconciliation against OpenRouter and by the price check.
- **Fixed host addresses** through DHCP reservations.
- **Programmatic use is an open category:** every new use gets its own key, calls a role, has its input checked for personal data, and is recorded here.

### 2026-11-03: Phase 0 design
- The inference key's variable is `RAPIDSELECTOR_OPENROUTER_KEY`, not the name LiteLLM looks for, so its `/openrouter` pass-through, which records $0 spend, finds no key.
- Virtual keys are generated in advance, stored as secrets, and registered by `setup-keys.sh`.
- `/metrics` is served without authentication, like `node_exporter`, on the LAN only.

### 2026-11-04: The request guard, volatile hosts, and an input limit for Node-RED
- **`gateway/request_guard.py`**, a small LiteLLM pre-call callback of our own, removes `extra_body`, `provider`, `models`, `route`, `transforms` and `fallbacks` from every request. Reason: a request body could otherwise replace the pin, zero data retention included, or add OpenRouter's fallback list.
- **A host whose price moves often is not pinned:** PrimeIntellect's price for `gpt-oss-120b` changed four times in a day, so CoreWeave took its place.
- **`node-red` has a token limit per minute** besides its call limit and budget. Reason: `CLAUDE.md` requires an input-size limit for automated clients.

### 2026-11-04: OpenRouter's account settings back up the pins
Auto top-up off, with no saved payment method. Under Data Policies, zero data retention on for every group, with **`ZDR only`** rather than the default `Allow Safety Retention`, which lets a host keep prompts for abuse prevention even with `provider.zdr: true` (`provider-facts.md`). Every training and publishing opt-in off, the 1% discount included. **Allowed Providers** limited to the hosts the allowlist uses, as a limit OpenRouter enforces; a new host needs a change there too (D5).

### 2026-11-05: No memory limits
Docker silently drops `mem_limit` where the kernel's memory control is off, as on Raspberry Pi OS by default, and warns at every start; turning it on changes the whole host. So `docker-compose.yml` sets none, and others who want them add them (README). To bring them back: 512m for `db` and 1536m each for `gateway` and `chat`, plus `cgroup_enable=memory cgroup_memory=1` in `/boot/firmware/cmdline.txt` and a reboot. The cost: nothing stops a leak in one container from filling the host.

### 2026-11-05: `up` is always detached
`docker compose up` stays attached without `-d`, and no Compose setting changes that (`provider-facts.md`), so `./rapidselector.sh up` adds `-d` itself.

### 2026-11-05: D1, the key limit stops calls, but late
The key limit is enforced against spend OpenRouter has already counted; calls started before that pass and are charged in full. At D1, five calls at a time took a $0.05 limit to $0.093, 86% past, with none refused: the drain stopped on its own `--max-usd` ceiling, and the next call got 403 `openrouter_key_limit`. So 86% is a lower bound; the delay was not measured. **Accepted:** the key limit is a backstop, the gateway's budgets stay below it so the gateway stops first, and the balance is the hard cap and is kept small. The fast stop is disabling the inference key in OpenRouter's dashboard (README, "Stopping all spending").

### 2026-11-05: The key's monthly limit fits the monthly budget
A round number in USD that fits the monthly budget once the 5.5% fee and any VAT on credit are added (with 25% VAT, $5 of credit costs $7.25). The gateway's global budget stays below it, so in normal use the gateway stops first. Raising or lowering it needs only OpenRouter's dashboard.

### 2026-11-05: The management key expires after a year
One year, the longest choice short of no expiry. OpenRouter's API does not give the expiry, so it is set in `.env` (`OPENROUTER_MANAGEMENT_KEY_EXPIRES_AT`); `status.sh` warns 30 days before, and the README has the steps to make a new one.

### 2026-11-05: D5, the account refuses a host outside its list
A temporary entry pinned to a host without zero data retention and outside the allowed providers was refused by OpenRouter with 404, `failed_routing_step` "Filter by Allowed Providers", and nothing was charged; the gateway passed it on and tried no fallback. The data policy on its own could not be tested, since none of the allowed providers has an ordinary endpoint without zero data retention (only `:batch` variants, which the chat endpoint refuses).

### 2026-11-06: Chat runs Open WebUI's slim image, and its cache is not backed up
The standard image bundles embedding and Whisper models, loads the embedding model at every start whatever the settings say, calls Hugging Face at start, uses about 500 MiB more memory, and made the chat backup 1.1 GB. The slim image has none of that. The backup leaves out `/app/backend/data/cache`, which can always be rebuilt. The cost: no local voice input, and no `pandoc` or `ffmpeg` for files in chats.

### 2026-11-06: D6, the balance is not a hard stop at zero
Draining a $4.91 balance took it to **−$0.19**. OpenRouter's in-flight budget throttles calls as the balance runs out (402 `in_flight_budget_exhausted`), but let some through and charged them while the balance was already negative. So `CLAUDE.md`'s principle 1 reads "maximum possible loss = prepaid balance, plus a small overshoot", and says that "hard" means enforced by OpenRouter, not exact to the cent (2026-11-07). How far below zero it could go is unknown.

### 2026-11-08: Operator scripts instead of a service of our own
*Replaced on 2026-12-06 by the configurator (below).* A web service of our own, tower, was built and dropped: it mostly re-presented what LiteLLM's admin UI, OpenRouter's dashboard and Grafana already show, and it kept the management key in a running container. In its place: curated scripts in `scripts/` (`status.sh`, `reconcile.sh`, `check-prices.sh` with the rules check, `setup-keys.sh`, `smoke-test.sh`, `write-metrics.sh` for Prometheus), documented for the owner and an agent alike, and the stack used as it is (principle 5). No kill switch script: OpenRouter's dashboard and LiteLLM's admin UI do that. `./rapidselector.sh restart gateway` refuses a config that breaks a rule.

### 2026-11-08: The management key is optional
Without it, everything starts and runs; `status.sh` and `reconcile.sh` stop with exit 3, and no cost figures reach Prometheus. What is lost is in `scripts/README.md`, "Without the management key". Reason: principle 2 is better kept by not demanding the most sensitive secret where it is not used.

### 2026-11-08: LiteLLM stays as the gateway
OpenRouter alone could do per-key budgets, one spend ledger and host limits. LiteLLM stays because: (1) its keys work only on the LAN, while a leaked OpenRouter key works from anywhere up to its limit; (2) the pin, `allow_fallbacks: false`, the default `max_tokens` and roles hold whatever the client sends; (3) one endpoint for local inference later; (4) its metrics allow continuous monitoring and alerts; (5) knowing a widely used tool is worth having; (6) rate limits per key. Not to be reopened without new facts.

### 2026-11-09: Remote access to the home network does not break principle 3
Reaching the home network from outside through a remote-access service on another device (here Raspberry Pi Connect, with two-factor authentication) is acceptable: the host itself runs no remote access, opens no port and publishes nothing to the internet. That service's account becomes one of the ways into the house, and must be protected as such.

### 2026-11-10: The config owns `store_prompts_in_spend_logs`, set to false
LiteLLM's admin UI has a switch that stores every prompt and answer in the spend logs, and so in Postgres and its backups; a value saved there applies unless the config declares the setting. So `config/gateway.yaml` sets `store_prompts_in_spend_logs: false`, guarded by a test. Reason: principle 4 should not hang on nobody clicking.

### 2026-11-11: A `config/` folder for each home's own settings
A home's allowlist (`config/gateway.yaml`) and budgets, limits and allowed providers (`config/home.env`) are ignored by git, beside examples in git: `scripts/` is what runs, `config/` is what is yours, and `.env` stays with the host and its secrets. `scripts/copy-config.sh` copies the two files over SSH, needed only when they are edited on another machine. Open WebUI's background calls go to the role **`chat-tasks`**, which each home points at its cheapest model. The rules check also checks `home.env`, including that the team budgets add up to at most the global budget. A home's settings keep no history.

### 2026-11-12: The docs keep what is of use, not the history
Docs hold what is of use to any home; a home's own facts go to that home's own repository, and the step-by-step history stays in git. Results go into "Tested in practice" below only when they add something (a new kind of test, or a different result). **A spec and its plan live only until their work is merged and verified**, then they are deleted.

### 2026-11-29: vmodels, one key per client, teams renamed
- **Why:** one name meant two things (`chat` was both a key and a model name), and the teams' names did not say what they were for. ThinkRail, an agentic coding tool, becomes a client and needs a key of its own.
- **vmodels replace roles:** five stable names that say what kind of work they are for: `vmodel-simple-agent`, `vmodel-advanced-agent`, `vmodel-simple-chat`, `vmodel-advanced-chat` and `vmodel-coding`. Each is its own entry in `config/gateway.yaml` (`rapidselector_kind: vmodel`), a copy of one `model@host` entry. All five must exist in every home: the rules check, `restart gateway` and `setup-keys.sh` refuse without them.
- **Keys follow clients, not vmodels:** `key-open-webui`, `key-node-red`, `key-thinkrail`, `key-system-tests` and `key-system-scripts`, one per client. Spend per vmodel and per key is already in the metrics (`requested_model`, `api_key_alias`), so a key per vmodel adds nothing. The names are product names, because a key gets a new value when the product behind it changes anyway. One client per key at a time.
- **Teams:** `team-production` and `team-experiments` replace `permanent` and `experiments`. The global budget covers both teams, and what it gives to no team is headroom for the arena and promptfoo; a home's own figures go in its notes.
- **Rule: a client's background calls use the cheapest model its key may call** (principle 1, reworded by the owner). Open WebUI's key may call only the two chat vmodels, so its titles use `vmodel-simple-chat`, which must stay the cheaper of the two. Reason: Open WebUI cannot hide its title model from the picker (`provider-facts.md`, 2026-11-29). Cost: a title is roughly $0.0001, about five times one on Llama 8B.

### 2026-11-30: A cheap model builds from a plan; a strong model plans and reviews
- **The test:** ThinkRail on `vmodel-coding` (DeepSeek V4.1 Flash at DeepInfra) implemented a small web app from a detailed spec and a 14-task plan, for $0.32; what held and what did not are in that home's findings (`config/model-findings.md`, not in git).
- **Conclusion:** a model of this class is good enough to implement logic from a detailed plan, not to do unsupervised UI work or keep to exact instructions. A strong model writing the plan and reviewing the result is part of the price. The biggest improvement is to give the implementer a way to check pages in a real browser, not a stronger model.

### 2026-11-30: Choosing a model for coding and agents
- **Rule (owner):** before a model and host are chosen for coding or agent work, check the cache, not only the prices: whether the host caches input on its own (`supports_implicit_caching`) and what a cached read costs (`input_cache_read`). Also check tool calling (`supports_tool_choice`, including `required` and `function`), the context length and maximum output, reasoning and whether its effort can be set, the quantization, zero data retention, and uptime and speed. All of it is in OpenRouter's public list of endpoints (`docs/user-guide.md`, "Point a vmodel at another model").
- **Why:** an agent sends the same instructions and history again with every call, so most of its bill is cached input. On 2026-11-30 the ThinkRail run read about 26 million cached tokens at $0.0042 per million instead of $0.14; uncached, that part alone would have cost about $3.60 instead of $0.11. The cache belongs to the host's endpoint, not the model: the same model at another host may not cache, or may price it differently. Pinning one host with fallbacks off keeps the cache hits, and a client must keep the start of each request the same.
- **Token limits per minute:** a coding agent sends 15,000 tokens a call at the least and often 80,000 to 120,000, so its key needs about 1,000,000 tokens a minute to make 8 to 12 calls a minute. 300,000 allowed only 2 or 3. The key's budget, not the token limit, is what caps its spend.

### 2026-12-01: Spend follows the configured prices
- **What changed:** from LiteLLM v1.109.0 (PR #48953), an entry that sets its own prices is billed at them, and the cost OpenRouter reports (`usage.cost`) is ignored. Every entry of ours sets prices, so on v1.110.4 the gateway's spend is the configured price times the tokens. No setting brings the old way back (v1.110.4, v1.111.x and v1.112.0-rc.1, and LiteLLM's main branch on 2026-12-01).
- **Decision (owner):** update to v1.110.4 and accept it. The prices in `config/gateway.yaml` must be the pinned endpoint's, cache-read price included: an entry whose endpoint caches on its own (`supports_implicit_caching`) sets `cache_read_input_token_cost` to the endpoint's `input_cache_read`, or cached input counts at the full input price. `check-prices.sh` checks both prices and fails on an endpoint that caches with no cache price configured.
- **What still holds:** drift between a configured price and the host's is caught by `check-prices.sh` and `reconcile.sh`; OpenRouter's key limit and the balance still count the true cost. If a host raises its price, the gateway's budgets count low until the config is corrected. `tests/drain-balance.sh` counts the higher of the gateway's cost and OpenRouter's reported cost (`llm_provider-x-litellm-response-cost`), so `--max-usd` holds.

### 2026-12-02: `status.sh` shows both figures for the global budget
- **Decision (owner):** `status.sh` shows the figure that blocks calls (the `litellm-proxy-budget` row: spend, budget and reset date) and, labelled apart, the rolling 30-day sum of the spend log that it shows today (`GET /global/spend`). Closes finding 46.
- **Why:** the first says whether calls still go through and when it resets; the second is a trend that does not drop to zero on the 1st. Shown alone, the 30-day sum looked like a budget that never resets (`provider-facts.md`, "Does the global budget reset?").

### 2026-12-02: opencode replaces ThinkRail, with a new key
- **Decision (owner):** opencode takes ThinkRail's place as the coding agent on `vmodel-coding`. `key-thinkrail` becomes `key-opencode`, with a new value: keys follow products, and one client per key at a time (2026-11-29). Its budget and limits stay as they were.
- **Why a new value:** ThinkRail still holds the old one. Kept, it would let ThinkRail call as `key-opencode`, and its spend would count as opencode's.
- **The old key is deleted first:** `setup-keys.sh` finds a key by its value, so a new value makes a new key and leaves the old one working (finding 30). Both together would also put the key budgets in `team-production` above its budget. The new key's spend starts at $0 for the month; the team's budget still caps it. Steps: `docs/test-procedures/switch-to-opencode.md` (in git's history).

### 2026-12-03: Data stays in named volumes, not bind mounts
- **Decision (owner):** Postgres and Open WebUI keep their data in the named volumes `rapidselector_pgdata` and `rapidselector_chatdata`, in Docker's own folder, not in a folder a home picks (such as one shared by its other containers).
- **Why:** it works in any home with only Docker, with no folder to create or file owner to get right. Backups do not need the path: they run `pg_dump` in the container and read Open WebUI's volume through the container (README, "Backups"). Moving the data later means downtime and a careful copy, for no gain in function. Docker's folder must be on the SSD (`CLAUDE.md`, "Platform and operations"); check with `df -h "$(docker info -f '{{.DockerRootDir}}')"`.

### 2026-12-03: The stack stays on its Compose network, not Docker's default bridge
- **Decision (owner):** the services stay on the network Compose makes for the project (`rapidselector_default`), not on Docker's default bridge (`network_mode: bridge`), even where a home runs its other containers there.
- **Why:** the services find each other by name (the gateway reaches `db`, chat reaches `gateway`), and the default bridge resolves no names; only the deprecated `links:` would bring that back. On the shared bridge, Postgres, which publishes no port, could be reached by IP from every other container on the host. The default bridge gains no connectivity: clients outside the project reach the stack through the published ports either way. Services added later, such as promptfoo or the arena, join the same network and reach the gateway by name.

### 2026-12-05: No decision models through the gateway, for now
- **Decision (owner):** no decision vmodel or decision entry; an app that wanted one (les-causeurs' Director, to pick the next speaker) is told that decision models are not available from the gateway in a way that keeps the principles, and decides itself how to do without.
- **Why:** LiteLLM v1.110.4 sends `/v1/systemone` calls to OpenRouter without the entry's `provider` object, so the host cannot be pinned and fallbacks cannot be turned off (principle 1); OpenRouter's Decisions API has no per-request zero data retention either (principle 4). Relying on the account's settings alone would break principle 1 as written; gateway code of our own would work against LiteLLM's internals (principle 5) and still not give zero data retention per call. Found by a free level 1 check before anything was built (`docs/provider-facts.md`, "Decision models through `/v1/systemone`"). Key model lists, routes, budgets and spend held on the route.
- **When to look again:** parked in `docs/roadmap.md`.

### 2026-12-05: A home's own apps get their keys from `config/home.env`
*Replaced on 2026-12-06 by the configurator (below): a home's clients are made in its page. The rules for an app's models still hold.*
- **Decision (owner):** a home lists its own apps in `config/home.env` (`APP_KEYS`, and `APP_<APP>_BUDGET`, `_MODELS`, `_RPM`, `_TPM` for each); `setup-keys.sh` makes `key-<app>` in `team-production` for each, with its budget, a fixed list of vmodels and limits per minute, and the routes every key has. Its secret `KEY_<APP>` is required only in a home that lists it, and only by `setup-keys.sh`.
- **Why:** one home's app must not be required in another. Named in `setup-keys.sh` like opencode, every home would get its key and a required secret it has no use for. The built-in clients (Open WebUI, Node-RED, opencode) stay in the scripts: they are well-known apps, used by many, and a home that does not want one changes its own setup.
- **Rules:** an app calls vmodels only (the rules check refuses a `model@host` name: those belong to experiments); a vmodel added later reaches an app only when the home adds it to the app's list; no vmodel is made for one app (keys tie apps to vmodels, vmodels name kinds of work). An app taken out of `APP_KEYS` keeps its key until the owner deletes it in the admin UI; `setup-keys.sh` names it as an unknown key in `team-production` until then. Steps on the host: `docs/test-procedures/home-app-keys.md` (in git's history).

### 2026-12-05: Key budgets are enforced within their team
- **Decision (owner):** the rules check refuses a `home.env` whose key budgets in a team add up to more than the team's budget: in `team-production` Open WebUI's, Node-RED's, opencode's and every app's, in `team-experiments` the system tests'. Before, it checked only the teams against the global budget, and the rule for keys was written down but not checked.
- **Why:** one key must not be able to use up another key's money. With every key's budget inside its team's, a key that reaches its budget stops before it eats into the others'. The team's own budget still caps the team.

### 2026-12-05: OpenRouter's workspace limit, a further hard layer
- **Fact (owner):** OpenRouter can also limit a workspace's spend, with a monthly reset, besides each key's own limit. It is a further hard layer at the provider, enforced by OpenRouter like the key limit (`CLAUDE.md`, principle 1): it still holds if a key's limit is raised by mistake, and it caps all the workspace's keys together. A home records its own figure in its notes.
- **Not yet tested in practice:** whether it stops calls, how late, and how it adds to the key limit's overshoot (D1).

### 2026-12-05: A home's own notes go in `config/notes.md`
Updates 2026-11-12. A home's own notes on its settings (why a budget or limit is what it is, its own test results, what an app of its own was promised) go in `config/notes.md`, ignored by git like the rest of `config/` and backed up with it; `config/notes.example.md` shows the headings. Facts about the home's other services stay in that home's own repository. `docs/decisions.md` keeps only what is of use to any home.

### 2026-12-06: A configurator of our own replaces the operator scripts
- **Decision (owner):** a fourth core service, `configurator`, built by us in `configurator/` (Python 3.11, FastAPI, htmx, SQLite): it holds the models, clients, budgets and settings, checks every change against fixed rules before saving it, writes `config/gateway.yaml`, keeps LiteLLM's teams, keys and budgets matching through LiteLLM's API, runs the status, price and reconciliation checks on a timer, the smoke test when asked, and serves `/metrics`, a dark web page and a JSON API behind one password. It replaces the operator scripts and `config/home.env`, which are removed once a home's switch is verified. The core is now `gateway`, `db`, `chat` and `configurator`.
- **Why:** a change meant editing two files by hand and running scripts in the right order on the host, and model changes are expected weekly. The scripts checked the rules after the fact; the configurator checks them at the change, on the server, the same for the page and the API, so an agent can make a change without the owner pasting anything. No existing product does this for LiteLLM with these rules (principle 5 now reads: build only when no existing product covers the requirements). Unlike tower (2026-11-08), it does not re-present what LiteLLM's admin UI, OpenRouter's dashboard and Grafana show: it shows limits and problems, not spending.
- **Bounds:** no Docker control socket: it writes the file and shows the restart command, and the owner restarts the gateway. The stack runs without it on the last configuration. Nothing is applied before the first **Apply**. The OpenRouter management key it holds is optional and must be read-only (organization-scoped, so it can read the balance); OpenRouter's API does not say what a key may do, so the README and the procedure say how to make one. Clients' keys are shown once and kept nowhere, so `KEY_NODE_RED`, `KEY_OPENCODE`, `KEY_<APP>` and `KEY_SYSTEM_SCRIPTS` go at the switch. Added clients need a budget and both rate limits. A home adds virtual models in the page (`vmodel-<name>`); the five defaults stay.
- **Backups:** its database, through a consistent copy read through the container (README, "Backups"), beside `config/`, which keeps the generated file, `model-findings.md` (moved from `docs/`, a home's own, edited in the page) and `notes.md`.
- **Steps on the host:** `docs/test-procedures/configurator-first-setup.md`; a home's switch adds its own checklist, kept in its own repository.

### 2026-12-07: The gateway removes OpenRouter's plugins and server tools
- **Decision (owner):** `gateway/request_guard.py` also removes `plugins`, `web_search_options`, `x_search_filter` and every `tools` entry whose type starts with `openrouter:`. Function tools pass unchanged: the client runs them, through its own tools, MCP servers or APIs.
- **Why:** they run at OpenRouter and are charged per use on top of the tokens, which LiteLLM does not record (principle 1); some call other models. A client's own search, through an MCP server or an API the home provides, does the same work at a cost the home sees. Allowing OpenRouter's would need its own decision and pricing (`provider-facts.md`, 2026-12-07).

### 2026-12-08: The level 1 tests get their teams and keys from the configurator
- **Decision (owner):** with `setup-keys.sh` gone, the gateway's level 1 tests start the configurator in a copy of `config/`, press **Apply** through its API, and set any lowered budget through it (`configure` in `tests/helpers.bash`). Not a test-only copy of what Apply does.
- **Why:** one thing in the repository makes keys, and the tests exercise the keys a real home has. A copy in bash could drift from them.
- **Bounds:** where a test needs a state the configurator refuses, it makes it with the master key and says so: `budgets.bats` makes a key without a budget of its own in `team-production`, since every client's budget must fit within its team's, so a team budget never blocks before its clients' budgets; `budget-global.bats` mounts a gateway file with a global budget ($0.05) below the team budgets that Apply sets.

### 2026-12-09: Background calls and agents get the model the task needs
- **Decision (owner):** a model call no person is waiting on (a client's titles, tags and suggestions, an app's agents working on their own) gets a model whose capability and cost match what the task actually needs, chosen on purpose and recorded in the home's own notes (`config/notes.md` or the home's own repository); a background feature nobody needs is switched off. Replaces the rule of 2026-11-29 that such calls use the cheapest model the client's key may call (principle 1 in `CLAUDE.md`, reworded by the owner).
- **Why:** much of what comes next needs a strong model in the background, such as les-causeurs, where agents talk to each other; the cheapest model rules that out. What the old rule guarded against, spending nobody knows about, is kept by the choice being made on purpose and recorded.
- **Bounds:** anything that runs automatically still gets its own key with a low cap, a limit on calls per run and a limit on input size (principle 1), and that is what bounds a strong background model. Open WebUI's titles stay on `vmodel-simple-chat`; its other background features are revisited separately (`roadmap.md`, parked options).

### 2026-12-18: A tryout virtual model for testing new coding models
- **Decision (owner):** a new coding model is tried behind a virtual model of its own, `vmodel-coding-tryout`, which the coding agent's key may call besides `vmodel-coding`. `vmodel-coding` stays the agent's default. When a model does well on real tasks, `vmodel-coding` is pointed at it; the tryout name stays for the next one.
- **Why:** new models come often, and only real work shows whether one is good enough. Production keys may call only virtual models, so a model@host name cannot be tried from the agent, and pointing `vmodel-coding` itself at an untested model would put daily work at risk.
- **Bounds:** both names share the key's budget, so a dear tryout can use up what daily work needs; the maximum loss is unchanged. The agent's background calls stay on `vmodel-coding`. Findings are kept per model@host, since the tryout name covers a new model each time. Steps: `docs/user-guide.md`, "Try a new model in daily work".

### 2026-12-29: A price mismatch can alert, per name
- **Decision (owner):** `/metrics` says for each name whether the hourly price check found a mismatch (`rapidselector_price_mismatch{model="…"}`), and when the check last ran, so a home can alert on it: every mismatch, up or down, of any size.
- **Why:** a host's price change showed only on the configurator's page, which nobody watches daily. One figure per name rather than a count: with a count, a second name's mismatch sends nothing new while the first is open. One alert rule covers every name, added and removed ones too.
- **Bounds:** the alert clears at the first price check after **Update price**, whether or not the gateway has been restarted. When OpenRouter cannot be reached the figures are missing, not 0, while the check's timestamp stays fresh: a home's rules need to alert on missing figures too.

## Tested in practice

What `CLAUDE.md` requires to be tested before a limit counts as working, and what was found. Dates are when it was seen; the host was a Pi 5 with 8 GB.

- **Key limit (D1), 2026-11-05:** stops calls only after their spend is counted; five calls at a time went 86% past a $0.05 limit (a lower bound: the drain stopped on its own ceiling, and the next call got 403). Only calls sent at the same time can show a call crossing a limit, and a 429 or 503 is not a limit working.
- **Balance (D6), 2026-11-06:** went to −$0.19 from $4.91; the in-flight budget throttles but does not stop at zero. New accounts are also limited to 20 calls a minute per model (429 `openrouter_new_account`).
- **Account's allowed providers (D5), 2026-11-05:** a host outside the list is refused with 404 before any charge.
- **Recorded spend and the pin, per name (D3, D4), 2026-11-05 and 06:** every name recorded a cost above zero, equal to OpenRouter's log to the last digit, and the host was the pin's: for 9 of 10 calls only its price fits the call, and for the tenth OpenRouter's provider response named it. An upstream 429 was passed on with no fallback. Since then each new name gets a smoke test with `--name`; `chat-tasks`, 2026-11-12. Adding and removing a model end to end, Open WebUI and Grafana included, rehearsed 2026-11-11.
- **The gateway's budgets (level 1, 2026-11-04, and every cloud run since):** key and team budgets stop within one call, with HTTP 422 `budget_exceeded`; the global budget lets a few calls too many through (0.05 let 4 calls, $0.06, on 2026-11-12), so the team budgets, which add up to it, are what stop spend promptly.
- **Database down (level 1, 2026-11-04):** LiteLLM fails closed: a spent key stays refused (422), other keys get 503, and calls work again once Postgres is back.
- **Rules check, 2026-11-09 and 2026-11-12:** on the Pi, `restart gateway` passed a valid config; a broken rule is refused (exit 5) in the level 1 tests. After a `git pull` that moves the mounted file, a `restart` fails (finding 45); `up` is right.
- **Budget alerts (D8), 2026-11-06, and a threshold test, 2026-11-10:** the rules fired and their emails arrived. Test the email, not only the firing: at first the mail service accepted Grafana's emails, Gmail refused them, and Grafana counted them as sent.
- **Reboot (C5), 2026-11-06:** after `sudo reboot` the containers came back on their own, ports listening on the LAN address only, and the gateway was down about 1.5 minutes.
- **Memory (B5), 2026-11-05 and 06:** the stack takes about 1.3 GiB idle with Open WebUI's standard image; the slim image brought Open WebUI from about 857 to 344 MiB; LiteLLM uses 570–810 MiB.
- **Backups (E1), 2026-11-06:** the first nightly dumps of Postgres and Open WebUI's data ran; the restore is not yet tested (roadmap, parked).
- **Status and reconciliation, 2026-11-09:** `status.sh`'s figures matched OpenRouter's dashboard exactly, and `reconcile.sh` differed by at most $0.000004 per line. Cron, `write-metrics.sh`, `node_exporter`, Prometheus and Grafana worked end to end, every hour.
- **Upgrading one service, 2026-11-13:** the owner upgraded Open WebUI from v0.13.0 to v0.13.3 (`-slim`) by the user guide's "Update one image, or several", and it works. The arm64 test needed no change.
- **Level 1 on the Pi, 2026-11-04:** the suite passes on arm64, so the images run there.
- **The switch to vmodels and a key per client, 2026-11-29:** run by `docs/test-procedures/switch-to-vmodels.md` (in git's history); every step passed. The smoke test recorded a cost above zero for each vmodel: `vmodel-simple-agent` $0.0000004, `vmodel-simple-chat` $0.0000038, `vmodel-coding` $0.0000105, `vmodel-advanced-agent` $0.0000147 and `vmodel-advanced-chat` $0.0000181, and a model and a route outside the key's list were refused (403). Open WebUI's picker showed exactly the two chat vmodels, and its titles ran on `vmodel-simple-chat` even in a chat on `vmodel-advanced-chat`, at about $0.00002 to $0.00003 a title. `status.sh`'s global spend matched OpenRouter's usage for the month to the cent. Two things did not go as planned: SiliconFlow had lost zero data retention, so `vmodel-coding` points at DeepSeek V4.1 Flash (`provider-facts.md`, 2026-11-29); and in secrets-service a write replaces the whole secret, so the new keys were added by reading, merging and writing it back.
- **Budget alerts after the switch (D8), 2026-11-30:** rules per key were added, since the key budgets now stop calls before the team budget does. A threshold test fired the team and key budget rules and the failure rule, and every email arrived, the "resolved" ones too, for $0.00006. Found: the budget-left figures lag behind the spend after a burst of calls, so a threshold test reads spend from the spend counter or the admin UI; a refused call does not update them, so the test's first call must fit under the test budget; and a budget refusal (422) also counts as a failure, so it fires the failure rule as well.
- **ThinkRail through the gateway, 2026-11-30:** it calls only `vmodel-coding`, makes no calls of its own while idle, and sends about 15,000 tokens of instructions and tools with every call. With the host's cache, a new chat's first call cost $0.0024 and each call after it about $0.0001 to $0.0002; a 14-task implementation cost $0.32 in all (see 2026-11-30 above).
- **Monthly reset, 2026-12-01:** OpenRouter's key limit started the month again (all of it left, $0.00 used), and both teams and every key went back to $0, with the next reset on 2027-01-01. Grafana's budget-left figures keep the previous month's last value until a key's next call; left as it is, since in normal use every key is called soon after the reset. The global budget's figure did not go back to $0 (finding 46); the figure that blocks calls did (2026-12-02, below).
- **Upgrading LiteLLM and Open WebUI, 2026-12-02:** LiteLLM v1.106.6 to v1.110.4 and Open WebUI v0.13.3 to v0.13.5 (`-slim`), by `./rapidselector.sh update`; all three containers healthy after the first start's database changes. Before it, 9 of the home's 12 entries needed a `cache_read_input_token_cost` (`check-prices.sh` failed them until it was set, then passed all 12 against OpenRouter's live list). The smoke test recorded each vmodel at its configured price (`vmodel-simple-agent` $0.0000004, `vmodel-simple-chat` $0.0000038, `vmodel-advanced-agent` $0.0000113, `vmodel-advanced-chat` $0.0000189, `vmodel-coding` $0.0000197), and the two refusals held. The global budget does reset (finding 46): the `litellm-proxy-budget` row showed $0.0017 spent, December's use only, and `budget_reset_at` 2027-01-01T00:00:00Z. Cached input at the cache price and `reconcile.sh` under the new version were seen on 2026-12-05 (below).
- **`status.sh` with both figures for the global budget, 2026-12-02:** after the pull, `setup-keys.sh` gave `key-system-scripts` the route `/user/info`, and `status.sh` showed the global budget's spend, $0.0017 of its limit, with "resets 2027-01-01", the same as the `litellm-proxy-budget` row read with the master key that morning and the sum of the two teams, and "Spend, last 30 days $5.54 (the spend log, not a limit)", still November's spend. OpenRouter's key usage for the month was $0.0017 too, the first match between spend at the configured prices and what OpenRouter charged. No warnings.
- **opencode through the gateway, 2026-12-03:** run by `docs/test-procedures/switch-to-opencode.md` (in git's history); every step passed. `key-thinkrail` was deleted first, and `setup-keys.sh` then made `key-opencode` with its budget and limits. Two sessions recorded a cost above zero on `vmodel-coding`, with most input read from the host's cache (`provider-facts.md`, opencode).
- **Reconciliation at the configured prices, 2026-12-05:** `reconcile.sh --days 2`, over 2026-12-03 and 2026-12-04, the first two full days on LiteLLM v1.110.4: nothing flagged. `deepseek/deepseek-v4.1-flash` (`vmodel-coding` and `vmodel-advanced-agent`) recorded $0.12 and $0.08, each within $0.0001 of OpenRouter's charge, and `openai/gpt-oss-120b` matched exactly. 2026-12-03 held the opencode sessions with most of their input read from the cache, so cached input is recorded at the cache price: at the full input price, that day alone would have been about $0.03 over and flagged.
- **The configurator's first setup, 2026-12-07:** run by `docs/test-procedures/configurator-first-setup.md` in a home that already runs, with secrets-service; every step passed. The page was set to the home's models, budgets and allowed hosts before **Apply**, and the generated file matched the old one in every model, host, price, cache price and max tokens, with every entry pinned (`order` and `only` the one endpoint, `allow_fallbacks: false`, `zdr: true`, `data_collection: deny`). After `restart gateway` and **Run now** on the status check, the restart banner went, so the gateway ran the file. A client made in the page called its vmodel (HTTP 200, cost above zero) and was refused another (403); the smoke test passed all five vmodels and both probes were refused; `/metrics` gave 8 `rapidselector_*` figures (the reconciliation's 4 come after its first daily run); the database backup opened with `integrity_check` ok. A read-only management key made in a single-workspace account is offered no scope choice, and reads the balance. Found on the way: the secrets steps' `umask 077` stayed in the terminal, a later `git pull` there wrote the changed files readable by the owner only, and the configurator's image could not read them (crash loop until `chmod go+r` and a rebuild); a save from a dialog showed only after a reload (fixed in #19).
- **The price alert, 2026-12-29:** after the configurator's rebuild, `/metrics` gave a line for each of the home's 14 names, all 0. The alert was tested with a made-up name added to the rule's query: its email arrived and named it, and a second made-up name sent a new email. Not yet seen: a real price change going all the way to the email.
- **Monthly reset, 2027-01-01, the first on LiteLLM v1.110.4:** OpenRouter's key limit and the global budget reset. The teams and keys did not: a client's budget was changed in the configurator just after 00:00 UTC, before LiteLLM's reset job ran (about 00:07), which moved their reset date to 2027-02-01 with December's spend still counted (`provider-facts.md`, 2027-01-01). Put right by hand the same night: each key with LiteLLM's `reset_spend` route; the teams, which have no such route, by a `budget_duration` of `1m` until the next run of the job cleared them (the spend then reads as a rounding remainder, about -2e-15), then a save in the configurator, which put `30d` and 2027-02-01 back. The configurator now leaves the reset date alone when a limit changes: covered by its tests, and the repair of a wrong period seen on the host. **Still to see on the host:** the teams and keys resetting on 2027-02-01; a save between 00:00 UTC and the job's run has not been repeated there.

## Open

### To settle later
- **Is an asynchronous layer such as MQTT needed at all?** Decided per use case, from its own needs (phase 3 and later).

### Findings, for the owner to decide
None blocks normal use. Numbers are kept from earlier lists.

20. Secrets are visible in `ps` on the host while the scripts run (curl headers and `-d` payloads). Could pass them on stdin (`curl -K -`, `--data @-`).
21. `POSTGRES_PASSWORD` goes into `DATABASE_URL`, so characters such as `@ / : # % ?` break the gateway. `.env.example` should say hex only.
22. Special characters in secrets are not tested through real `docker compose` and the secret store.
23. Secret store errors give only the HTTP status, not its meaning (401 token rejected, 423 secret deactivated, 404 unknown name).
24. The restart test accepts any non-200; it should assert 422 `budget_exceeded`.
25. The database-down test lacks a cached key with budget left.
30. README gaps: `setup-keys.sh` must be rerun after adding a model; rotating a `KEY_*` leaves the old key active; admin-UI edits to fields `setup-keys.sh` does not send stay.
32. `tests/run.sh` has no guard against a host running the real stack: the test stack uses the same container names, so starting it there fails. A guard could refuse with a clear message.
33. Two timing checks in `tests/drain.bats` expect calls within 1.5 seconds of each other, which may fail on slower arm64 hardware; widen them if they do.
34. `tests/drain-balance.sh --parallel` with no value exits 1 with no message (`shift 2` under `set -e`); the other value flags too.
35. `api` in `scripts/lib.sh` has no `--max-time`, so a hung gateway can block `drain-balance.sh`'s summary and the deletion of its temporary key.
36. Gaps in `tests/drain.bats`: no round mixes a fault with a limit refusal, or a limit with an in-flight refusal, and SIGINT is not tested, only TERM.
38. The gateway's log says "You are sending unauthenticated requests to the HF Hub", so LiteLLM fetches something from Hugging Face, probably a tokenizer. No prompt is involved as far as is known, but it is an outside call nobody chose: find out what, and whether it can be turned off or pinned.
39. LiteLLM retries 403, 429 and 503 twice by itself, so one client call can be three upstream, and six with the README's one client retry. Decide whether to set `num_retries`.
41. LiteLLM's admin UI warns that environment-credential login is a shared static secret, and suggests a personal admin account and `disable_env_credential_login: true`. Low risk on the LAN; check first how it affects the README's manual ways to stop spending.
45. `./rapidselector.sh restart gateway` after a `git pull` that moves the mounted config fails, and Docker leaves an empty, root-owned directory in its place: a restart reuses the container's old bind mount. The fix is `sudo rmdir` of it, then `up`. `rapidselector.sh restart` could compare the running container's mount source with the current path and refuse with "run `up`"; only a move of the config file triggers it, so it may not be worth code.

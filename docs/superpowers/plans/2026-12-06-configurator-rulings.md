# Configurator: the executor's rulings and deferred minors

Every decision taken on the owner's behalf while building the configurator, in the order made, copied from the executor's ledger (git-ignored). Each says what it costs if wrong. Deleted with the plan once the work is merged and verified.

## Where it stands (2026-12-08)

- **Built:** Tasks 0 to 25 of the plan, on branch `configurator`, and on 2026-12-07 the five deferred minors (below) and the owner's three decisions. The configurator's tests: 509 passed, 99.73% coverage, on a machine without Docker.
- **Reviewed:** one fresh reviewer on the most capable model read the whole branch. Fixed, each with a test that failed first:
  - Change model gave a 500 when a model got 1 to 1.5 times dearer.
  - A write that finished later saved an older snapshot over a newer change (a lowered budget came back). Every write now runs under one lock.
  - Unknown keys were matched by name, so an old key named like a client (the scripts' `key-opencode`) could not be seen or deleted at the switch. Now by hash.
  - An endpoint that caches but lists no cache price could be picked, and then blocked every Apply.
  - Client and budget edits were saved while the gateway was down; now refused, as the spec says.
  - A gateway refusal could carry a key into the database; now redacted.
- **Found while writing the procedure, fixed:** `./rapidselector.sh restart gateway` refused the generated file, and `update` never rebuilt the configurator.
- **Verified and not:**
  - **Level 1 passed, 2026-12-07,** in a cloud sandbox: the first run 282 of 286, with four failures that were the tests' own (a client posted without the required rate limits, two tests that depended on it, and a jq 1.7 print form), fixed; the rerun of `tests/configurator.bats` and `tests/fakes.bats` 25 of 25, the log's line format included. What it answered: `docs/provider-facts.md`, "The configurator against v1.110.4, level 1, 2026-12-07".
  - **The first setup passed on the host, 2026-12-07** (`decisions.md`, "Tested in practice"), with `pull --ignore-buildable` in `update`.
- **Next:**
  0. **The unknown-key warning (found 2026-12-08):** **Delete key** on one key's warning showed a toast naming another key (the right key was deleted), and the last such warning stayed after its key was gone from LiteLLM. The configurator's access log showed every click deleted the key its dialog named; the cause was that a delete left the key in the stored status check, so its warning stayed up to 15 minutes and was deleted again with "deleted." each time. Fixed in #21, merged 2026-12-08: a delete takes the key and its warning out of the last status check at once. Not yet rebuilt on the host; checked when the next unknown key shows up.
  1. Fixes found on the host, 2026-12-07, merged 2026-12-08 (#20) and checked on the host, each test-first, at the cause (owner: no workarounds that leave legacy):
     1. Copy key and the toast inside an open dialog: the modal makes the rest of the page inert, so the copy's fallback field outside it fails and the toast shows under the backdrop.
     2. A busy indicator while the smoke test and other slow buttons run.
     3. Costs with significant digits: the smoke test showed a recorded $0.0000004 as $0.000000.
     4. A toast when the metrics endpoint is switched on or off.
     5. The image makes its files readable whatever the host's umask (a `git pull` under `umask 077` crash-looped it), and the secrets-service runbook in `production` works in a private folder (`mktemp -d`) instead of changing the umask.
     6. `.gitignore` ignores all of `config/` except its README and examples, as `config/README.md` says: it listed file names, so the procedure's `config/gateway.before-configurator.yaml` was not ignored.
     7. The user guide and the banner: a vmodel needs no experiment name of its own; after the first Apply every save is applied at once, and a restart picks it up.
  2. The switch checklist in the `production` repository (`rapid-selector/configurator-switch.md`): steps 1 to 6 done 2026-12-08 (6: backup job `rapidselector-configurator`, run once by hand, Grafana's count 13); next Task 26 (7), then the Grafana check (8) with the first nightly backup run on 2026-12-09, and what follows the switch.
  3. Task 26: remove what the configurator replaced.
- **Decided by the owner, 2026-12-07, done on this branch:**
  1. `config/model-findings.example.md` is a general example; the first-setup procedure copies a home's own findings from git history (`0ee1781`).
  2. `gateway/request_guard.py` also removes `plugins`, `web_search_options`, `x_search_filter` and every `openrouter:` tool; function tools pass (`decisions.md` and `provider-facts.md`, 2026-12-07).
  3. A home's budget figures go in its notes, not in `docs/decisions.md`; CLAUDE.md says so. The owner's moved to the `production` repository.
- **Departures from the spec or plan, told to the owner:**
  - Dots are allowed in model@host names.
  - No Bootstrap.
  - The picker lists only models with an endpoint that can be picked, and says "N can be picked" (owner, 2026-12-07, replacing "N with zero retention"); the reasons an endpoint can't be are red.
  - The limit fields' help says "Required".
  - The API's reference is `/api/openapi.json`.
  - The status check counts more warnings.
  - httpx2 is used instead of httpx.
  - Unknown keys are matched by hash.

## Rulings (123)

- **Pre-flight.** OpenRouterClient.endpoints() fills effort_levels and `mandatory` from the model list — the plan's dataclass is unchanged — cost if wrong: one extra field later.
- **Task 1.** httpx2 instead of httpx for the app and tests — Starlette 1.10's TestClient warns on httpx and wants httpx2 (velo-supervisor uses it too); one HTTP library — cost if wrong: swap an import.
- **Task 1.** exact versions pinned in requirements.txt (hashes), not in the .in files — the .txt is what installs — none.
- **Task 2.** ModelRow.is_default (not 'default', which shadows peewee's Field argument); effort_levels stored space-separated; times stored as ISO UTC text — none.
- **Task 3.** ClientSpec gains key_hash (default None) — save_snapshot rewrites rows and would otherwise lose the stored hash — cost if wrong: none, the hash is not secret.
- **Task 3.** YAML floats load as Decimal through a SafeLoader subclass — exact prices — none.
- **Task 5.** endpoints(model: LiveModel, zdr=None) instead of endpoints(model_id) — the endpoint needs the model's effort levels and mandatory flag (pre-flight ruling); LiveModel also carries reasoning and default_effort — none.
- **Task 5.** FakeOpenRouter keeps models/zdr/endpoints dicts instead of one .live — mirrors OpenRouter's three lists — none.
- **Task 5.** FakeLiteLLM is written in Task 6 with the LiteLLM client it serves — none.
- **Task 5.** unreadable price → LiveEndpoint.unreadable names the field; livelist turns it into "OpenRouter's list lacks <field>" — none.
- **Task 5.** LiveEndpoint.unrecordable lists the price parts the gateway can't record (rule agreed 2026-12-06); internal_reasoning equal to completion and web_search count as recordable — cost if wrong: a pickable endpoint that bills more than recorded, caught by reconciliation.
- **Task 6.** /key/update sends the stored hash as "key" when the key exists (Task 0: update accepts the hash), so Apply never needs the key value again — none.
- **Task 6.** a 5xx answer is Unreachable("gateway"), a 4xx is GatewayRefused — a gateway that errors is as good as down for the banners — cost if wrong: a wording difference.
- **Task 6.** daily_activity stops after 100 pages, as reconcile.sh — none.
- **Task 7.** messages the brief doesn't fix, written in the spec's plain style — "<name>: prices must be above zero.", "<name>: max tokens must be a whole number above zero.", "Team <t>'s clients add up to $X, more than $Y." (whole-snapshot form of rule 10), "<client>: production clients call virtual models only.", "Lowercase letters, digits and - only.", "That name is taken.", "Only virtual models start with vmodel-.", "Lowercase letters, digits, - and one @, as model@host.", "That is a built-in client's name.", "Required for added clients.", "A whole number above zero.", "At most N, this endpoint's output limit.", "This model doesn't reason.", "A default virtual model can't be removed.", "A built-in client can't be deleted." — cost if wrong: wording.
- **Task 7.** extra pure checks check_team_budget, check_client_budget(editing=), check_model_endpoint_free, check_remove_host/model, check_delete_client carry the brief's exact texts — none.
- **Task 7.** budgets accept plain decimals only (no exponent, NaN, inf, $) — none.
- **Task 8.** pickable adds "Price is zero" (rule 5: a live price of 0, or a cache price of 0, can't be picked) and checks in the order free, unreadable, host, zero retention, safety, flex, unrecordable, zero — the first reason shown — none.
- **Task 8.** check_against_live adds "the endpoint has prices the gateway can't record: <parts>" for a pinned endpoint that gains one — the agreed rule needs a warning when it drifts in — none.
- **Task 8.** fresh_endpoints fetches the model list too (for effort levels) — one more public call per save — none.
- **Task 9.** CheckContext lives in app/services/context.py from the start (the plan allows the move) — none.
- **Task 9.** missing entries read "<team or key> not applied: gateway unreachable: <detail>" for everything from the failed step on, and "<alias> not applied: the gateway refused (<status>): <message>" for a refusal, which doesn't stop the rest — cost if wrong: wording.
- **Task 9.** State.put/State.read helpers on the model — none.
- **Task 10.** model@host names may carry dots in the model part (deepseek-v4.1-flash@deepinfra) — the plan's own example and OpenRouter's ids have them, the spec's letters/digits/- list did not foresee it; told to the owner in the final message — cost if wrong: tighten one regex.
- **Task 10.** refusal texts use "cannot" ("A default virtual model cannot be removed.", "A built-in client cannot be deleted.") as the brief — none.
- **Task 10.** preview_change takes optional max_tokens and effort, as the mockup's rows show the after values; ChangePreview adds budget_note (the mockup's sentence, fraction in words, "1/n" beyond 99) — none.
- **Task 10.** prices on the page are per million tokens with every digit and at least 2 decimals (money.format_price: $0.285, $0.0042), as the mockups — none.
- **Task 10.** callers list production clients that call the name, then every experiments client — none.
- **Task 10.** update_price refuses an endpoint that can no longer be picked, with the picker's reason — none.
- **Task 10.** an old target whose generated name doesn't fit the name pattern is not kept — cost if wrong: one model@host name to add by hand.
- **Task 11.** the double-submit refusal reads "That name is taken." (the field check's text) rather than "Name taken" — one wording for one problem — none.
- **Task 11.** new_client checks fields before "Apply the configuration first." and makes no LiteLLM call before both pass; it does not apply afterwards (a client changes no file, and its key is made directly) — none.
- **Task 11.** deleting a client whose key LiteLLM no longer has (404) still removes the client; any other refusal keeps it — none.
- **Task 11.** field texts "Production or experiments.", "Production clients call virtual models only." (models field), "Host names: lowercase letters, digits and - only.", "The name of the gateway's key on OpenRouter.", "A date as YYYY-MM-DD, or empty.", "Not an unknown key in the last status check." — cost if wrong: wording.
- **Task 11.** summary lists a production client's models comma-separated and "all models" for experiments — none.
- **Task 12.** without a management key the status run still collects the gateway's figures (teams, unknown keys, restart needed); the OpenRouter figures are null with not_set_up true and no warnings about them; reconcile stores only {not_set_up: true} — spec: tiles say Not set up, which isn't a warning, while gateway warnings must still show — none.
- **Task 12.** rule 8's 'could not be checked' warning only when a management key is set up and the limit is unreadable (NotPermitted or no unique key by name); an unreachable management API shows the could-not-reach warning instead — the brief's no-warning-without-key test — none.
- **Task 12.** LiteLLM answers parse floats as Decimal (json parse_float), and stored check data keeps amounts as exact text — none.
- **Task 12.** reconcile data names the window 'days' (the number, for /metrics), 'first', 'last', and the per-day totals 'day_totals' (reconcile.jq's 'days') — cost if wrong: a rename in the page.
- **Task 12.** warning kinds: error for unreachable, not fully applied, price verdicts, disabled key, expired key, unreadable figure, key problem, rule 8 broken, unknown key; due (amber) for the rest — cost if wrong: a colour.
- **Task 12.** new texts 'Reconciliation: N line(s) differ(s) between the gateway and OpenRouter by more than $0.05 or 5%, the largest by $X.', the title warning in present tense 'vmodel-simple-chat is dearer than vmodel-advanced-chat: Open WebUI's titles no longer use the cheaper model.', could-not-reach '... at YYYY-MM-DD HH:MM UTC.' — cost if wrong: wording.
- **Task 12.** LiteLLMClient.global_spend() added for the 30-day sum — none.
- **Task 13.** a set of running check names guards Run now and the jobs instead of asyncio.Locks — one event loop, and a Lock binds to a loop — none.
- **Task 13.** create_app builds the OpenRouter and LiteLLM clients from the settings when none are given; the lifespan seeds from config_dir/gateway.example.yaml (./config is mounted at /config); the first status and prices runs start only with the scheduler — none.
- **Task 13.** found while testing the lifespan: status raised on LiteLLM's 404 for a team before the first Apply, and on any gateway refusal; now a missing team is left out and a refusal is recorded like an unreachable gateway — test_status_before_the_first_apply, test_status_gateway_refuses — none.
- **Task 14.** help texts say 'the status check' / 'the reconciliation' where the scripts named themselves (plan's call); a reconciliation without a management key gives no reconcile figures at all, as reconcile.sh exited 3; a failed reconciliation still gives window days and its timestamp — none.
- **Task 14.** rapidselector_status_warnings now counts the status run's own warnings, which include restart needed, unknown keys and unreadable figures — Grafana's alert on it fires for those too — cost if wrong: an alert for a non-OpenRouter warning; to check in the owner's Grafana step.
- **Task 15.** run_smoke(ctx, names) takes ctx first like the other services, and SmokeResult adds failures (smoke-test.sh's texts: '<name>: recorded cost is zero', '<name>: HTTP <code>', '<what> was not refused: HTTP <code>') — none.
- **Task 15.** a name that reasons but whose accepted levels are not yet stored (seeded, before the first price check) gets no reasoning_effort — the plan's 'only when low is accepted' — cost if wrong: a slightly dearer smoke call.
- **Task 16.** Starlette's SessionMiddleware re-signs the cookie only when the session changes, so require_session writes the time into the session on every request to renew the 12 hours — the plan's 'renewed on every response' — none.
- **Task 16.** login.html fills the viewport (min-height 100vh) where the mockup's frame is 1440x900, links /static/css/configurator.css and the favicon (fonts and favicon come in Task 17), autofocuses the password — none.
- **Task 16.** GET / is a placeholder page behind the session until Task 18 — none.
- **Task 16.** templates/ and static/ live in configurator/, next to app/ — none.
- **Task 17.** no Bootstrap. Its CSS restyles .row (flex, negative margins, 100% children), .btn (hover clears the background) and .badge, the very classes the mockups define with other values, so the page could not look exactly like them; dialogs are native <dialog> filled by htmx, and the toast keeps velo-supervisor's ids, 6 s and progress bar without bootstrap.Toast — cost if wrong: vendor Bootstrap again and reset those classes; told to the owner in the final message.
- **Task 17.** copy buttons fall back to execCommand('copy') because navigator.clipboard needs a secure context and the page is plain http on the LAN — none.
- **Task 17.** ago() says 'N h ago' below 6 hours, then today/yesterday HH:MM, then the date — none.
- **Task 17.** favicon.svg is the 16 px variant; favicon-180.png drawn from the 64 px design by a throwaway script (no image tools on this machine) — none.
- **Task 17.** fonts are the latin subset (covers æ ø å) — none.
- **Task 18.** the page's buttons call the plan's /fragments/... paths; the confirm dialogs and the budgets and settings dialogs open with GET on the same paths (GET /fragments/models/{name}/remove, /fragments/clients/{name}/delete, /fragments/keys/{hash}/delete, /fragments/budgets, /fragments/settings), which the plan lists only as POST — Tasks 19 and 20 build those GETs — none.
- **Task 18.** Run now built here as POST /fragments/checks/{status|prices|reconcile}/run (the plan names only the API route); it answers with the whole page and the button swaps <main> by hx-select, with a toast — none.
- **Task 18.** warning titles come from a table in app/web/view.py keyed on the start of each check's text (the texts stay status.jq's), tested over every text the checks write; a new text falls to the title 'Warning' — cost if wrong: a title that reads oddly until the table gains a row.
- **Task 18.** the runs' warnings are listed newest run first, so the mockup's 'Newest first.' is true — none.
- **Task 18.** the banners (Not applied yet, Restart needed, Gateway unreachable) are not on the mockups; drawn as a card in the amber or red tint with the warning's icon — checked in Task 24's mockup review.
- **Task 18.** Test (each row) and Test all virtual models (Models header) placed as the spec says, not on the mockups; the action column widened from 170 to 210 px for the third link — checked in Task 24.
- **Task 18.** Remove is not offered on the five default virtual models (they have Change model) — none.
- **Task 18.** InferenceKey's expires_at is now stored in the status data, for the tile's expiry badge — none.
- **Task 19.** the picker's list says 'N with zero retention' instead of the mockup's 'N endpoints': OpenRouter's model list has no endpoint counts, and counting all endpoints would take one call per listed model; the zero retention index is one call, kept an hour in memory — cost if wrong: wording differs from the mockup; told to the owner.
- **Task 19.** :free models are left out of the picker; it lists at most 40 matches, by name, with the 'Provider: ' prefix dropped as the mockup shows — none.
- **Task 19.** every pick (model, endpoint, Use as) renders the whole dialog again; only the search swaps the list alone — none.
- **Task 19.** Change model's step 1 is the Add model dialog titled 'Change model', its button 'Next' with its own footer line, and an existing virtual model's Name shown read-only (step 1 is not on the mockups) — checked in Task 24.
- **Task 19.** a save swaps the whole page into <main> (HX-Retarget/HX-Reselect) instead of single sections, so tiles, warnings and banners stay right — none.
- **Task 19.** the restart banner also shows when the gateway file was written after the last status check (State file_written_at), as the dialogs' footers promise — none.
- **Task 19.** names from the seed have no stored effort levels or output limit, so editing them refused every level; modelnames.filled reads them from the live list at the first edit and stores them — none.
- **Task 19.** the confirm dialog (Remove) and the smoke dialog are not on the mockups: built from the dialogs' parts (header, close, footer with help left and Cancel plus the main button right) — checked in Task 24.
- **Task 19.** dialogs/edit_model.html and dialogs/model_list.html added (the brief's file list leaves them out) — none.
- **Task 20.** one template, dialogs/new_client.html, serves New client and Edit client (same layout, name and team fixed once made); no edit_client.html — none.
- **Task 20.** the limit fields' help says they are required (spec: 'Limits: whole numbers above zero; required for added clients'), not the mockup's 'Empty means no limit.' — cost if wrong: one help line differs from the mockup; told to the owner.
- **Task 20.** a new production client starts with no model picked, so nothing is granted by default; the last picked one then stays picked — none.
- **Task 20.** a field's help line is replaced by its error, as the NewClient mockup shows, and the budget's help line says how much the team has left — none.
- **Task 20.** Edit settings edits the Settings card in place (the brief's 'settings form in partials/settings.html'), including the management key's expiry date, which the card doesn't show — checked in Task 24.
- **Task 20.** the budgets dialog is not on the mockups (dialogs' parts, three fields side by side); rules 9 and 10, which come from the whole check, are shown under Global or the team's field — checked in Task 24.
- **Task 20.** the key dialog's model line reads the one picked model, 'one of …' for several, or 'any name in the Models list' for experiments — none.
- **Task 20.** behind the key dialog the grid and budgets sections refresh by out-of-band swap, so the new client is on the page when the dialog closes — none.
- **Task 20.** a built-in client's Edit shows its models as fixed pills and its limits as text — none.
- **Task 21.** read_findings returns the text to edit (the file, or the example until first saved) and the page shows 'No findings yet; Edit starts from the example.' from has_findings(), so the note never ends up in the saved file — none.
- **Task 21.** FastAPI's own /docs, /redoc and /openapi.json are turned off, since /docs is the Docs tab — none.
- **Task 21.** write_atomic now writes and compares UTF-8 explicitly (the findings hold non-ASCII text; the container's locale is not relied on) — none.
- **Task 21.** the Insights cards are not on the mockups: Main's card, badge and help line, with markdown styles of our own; findings are edited in place in a textarea with a line reminding that nothing personal is quoted (principle 4) — checked in Task 24.
- **Task 21.** markdown tables and strikethrough are on (the findings file has a table) — none.
- **Task 22.** the API reference is /api/openapi.json (bearer, API routes only), not FastAPI's /docs page: /docs is the Docs tab (Task 21), and FastAPI's HTML reference loads its scripts from a CDN, which the page must not — cost if wrong: no clickable reference page; an agent reads the JSON.
- **Task 22.** money in and out of the API is exact text ('2.50'), never a JSON number; limits and max tokens are integers — none.
- **Task 22.** PATCH leaves out fields to keep them; for a model's effort, null means the model's default — none.
- **Task 22.** an empty smoke names list means every virtual model, as the page's 'Test all virtual models' — none.
- **Task 22.** the gateway refusing (GatewayRefused) answers 502, an unknown name 404 — none.
- **Task 22.** a save's answer carries applied: null before the first Apply, else file_changed and missing — none.
- **Task 23.** the container runs `python -m app` (app/__main__.py), which starts uvicorn with uvicorn_log_config(), instead of the uvicorn command line with a log config file: the config is a Python dict with our UTCFormatter class, not a file — none.
- **Task 23.** CONFIGURATOR_PASSWORD and CONFIGURATOR_SECRET_KEY join RAPIDSELECTOR_SECRETS (required, so Compose and secrets-service carry them like the others); a home's .env or secret must gain them before the switch's update — the procedure (Task 25) says so; cost if wrong: rapidselector.sh exits 3 until they are added.
- **Task 23.** the optional secrets (the management key) are now loaded for every command, not only run-script, since the configurator holds the read-only key; the test 'fetched for run-script only' became 'reaches compose and run-script' — none.
- **Task 23.** the fake upstream gained GET /api/v1/models and /api/v1/models/<id>/endpoints, and the zero retention list now carries the config's cache price, all built from the example config — none.
- **Task 23.** tests/configurator.bats works in a copy of config/ under tests/.artifacts (overlay tests/compose.configurator.yml), never in the repository's config/ — none.
- **Task 23.** the built image rapidselector-configurator has no registry tag; stack.bats and check-arm64.sh now check pulled images and the configurator's base image (FROM) instead — cost if wrong: none, the base is what is pulled.
- **Task 23.** the healthcheck is in both the Dockerfile and the Compose service (Compose's wins), as the brief has both — none. NOT VERIFIED: level 1 (tests/configurator.bats, and the changed stack.bats, fakes.bats, checks.bats) has not run in the cloud sandbox; rapidselector.bats (32/32) and the check-arm64 tests ran here with a stand-in docker. The reasoning_effort finding (client's or configured) is recorded by the cloud run in tests/.artifacts/findings.txt, then goes to docs/provider-facts.md.
- **Task 24.** the comparison used the owner's Chrome (owner's choice, asked first), with the boards played full screen in the canvas and the app from tests/devserver.py (127.0.0.1, the tests' in-process fakes, no cost); the window stayed 1680 px wide (ChromeOS ignores the resize), so both were compared at the same scale, and every inline style and every fixed text of the 7 boards was also checked against the templates by script (all present but board frames, data-driven column counts and ruled wording) — cost if wrong: a pixel difference smaller than the screenshots show.
- **Task 24.** the five default virtual models are shown in the mockups' order (simple-chat, advanced-chat, simple-agent, advanced-agent, coding), then added virtual models and model@host names in the order added, on the page, the New client dialog, the smoke dialog and the Use as list; storage and the gateway file keep their own order — none.
- **Task 24.** endpoints that can be picked come first in the Add model table, as the mockup — none.
- **Task 24.** the Models header's text shrinks (flex 1) so Test all virtual models and Add model stay top right as Add model is on the mockup; the description's second line wraps once — none.
- **Task 24.** the per-row links' gap is 12 px (mockup 16) and the actions column 184 px, so the spec's extra Test link fits without wrapping meta-llama/llama-3.1-8b-instruct — cost if wrong: links 4 px closer than the mockup.
- **Task 24.** a dialog focuses itself on open (tabindex -1, focus() after showModal), so its close button shows no focus ring, as on the mockups; Tab still reaches the first control — none.
- **Task 24.** our CSS and JS links carry ?v=<commit>, since a browser kept the old configurator.js during the review and would after an update — none.
- **Task 24.** the team budget warning says "team-production's budget", not "team team-production's budget" — none. Not changed: with the status check run, a restart need shows both as the banner (spec) and as the warning row (mockup); deferred as a minor. Login and New client key boards checked by style and text only, not by screenshot.
- **Task 25.** `./rapidselector.sh restart gateway` refused the configurator's generated gateway.yaml — check-prices.sh's awk parser expects the example's indented layout and found "no entries" — so restart now skips the old check when the file's first line is the configurator's header (the configurator checks the rules before writing; the spec drops the check at Task 26 anyway); a hand-edited file keeps the guard until then. Test: "restart gateway with a file the configurator wrote skips the old rules check", RED→GREEN, rapidselector.bats 33/33 here with a stand-in docker and a local fake secrets service — cost if wrong: a hand-edited file that starts with the header line escapes the old check.
- **Task 25.** `update` ran pull then up -d, and up never rebuilds an existing image, so a git pull left the configurator on old code; now `pull --ignore-buildable` then `up -d --build` (both flags checked in Docker's docs, 2026-12-06). Test "update pulls what is pulled, then builds the configurator and recreates what changed" RED→GREEN — cost if wrong: an older Compose without --ignore-buildable fails update; NOT VERIFIED against real Compose until level 1 or the owner's procedure runs it.
- **Task 25.** the procedure's "call with its key through a committed script" is scripts/try-key.sh (paste the key at its silent prompt; header on stdin; one line per name), kept after Task 26 since it is not a replaced script; tests/try-key.bats (3) RED→GREEN, no Docker — none.
- **Task 25.** until Task 26, the README's first setup still copies config/home.example.env (rapidselector.sh requires it) and keeps generating KEY_NODE_RED, KEY_OPENCODE and KEY_SYSTEM_SCRIPTS (lib.sh still requires them), saying the configurator doesn't read home.env — cost if wrong: a new home makes three unused secrets until Task 26.
- **Task 25.** the user guide is rewritten for the page; a home not yet switched is pointed to scripts/README.md and git history; requirements keep a short "Operator scripts, until a home switches" section — none.
- **Task 25.** docs/model-findings.md had moved unchanged to config/model-findings.example.md (Task 21), so the owner's findings are the example; the procedure has them `cp -n` it to config/model-findings.md; whether to make the example general is left to the owner (final message) — cost if wrong: the public example stays the owner's findings, as public as before.
- **Task 25.** the README's "Before changing the model list: check-prices.sh" developer line is removed (the configurator checks prices); the scripts' own docs keep it until Task 26 — none.
- **Task 25.** the user guide says Prices and Reconciliation run now only through the API (only the Status tile has Run now, per the mockup) — none.
- **Final.** no pre-check of alias collisions in new_client — whether LiteLLM refuses a duplicate key_alias is unverified (level 1); a refusal already shows LiteLLM's message and saves nothing (spec), and the procedure says to delete the old key first or rename — cost if wrong: one refused New client at the switch, with LiteLLM's wording.
- **Final.** reviewer #5 (plan saved client and budget edits with the gateway down and warned; the spec refuses them) — the spec is binding: edit_client and edit_budgets now ask /health/readiness before saving (after the first Apply), Unreachable refuses with the banner/503; a failure partway through still keeps the change and warns 'Not fully applied' as the spec says — cost if wrong: an edit refused during a gateway restart, to be repeated. Final: fixed — tests test_gateway_down_refuses_a_client_edit/_a_budget_edit_and_saves_nothing, test_edit_client/_edit_budgets_with_the_gateway_down_shows_the_banner RED→GREEN, suite 501/501, 99.73%
- **Final.** reviewer's "declined" — gateway/request_guard.py does not strip `plugins` or `web_search_options`, so a client might trigger OpenRouter's per-search charges that LiteLLM does not record (principle 1, correct spend); it is existing gateway code outside this branch, so not changed here — told to the owner as a follow-up to check against current docs and level 1 — cost if wrong: unrecorded spend, still capped by OpenRouter's key limit and caught by reconciliation.
- **Final.** reviewer's "declined" level 1 items (LiteLLM key_alias uniqueness, /model/info fields for the restart check, the single-file mount after rename, `pull --ignore-buildable` on the host's Compose) stay NOT VERIFIED until the cloud run and the owner's procedure — none beyond what is already reported.
- **Final.** reviewer's "declined" pixel fidelity — compared with the owner's Chrome in Task 24 — none. Whether the public config/model-findings.example.md (the owner's findings) is made general — the owner's call, asked in the final message — none.

## Deferred minors (5), fixed 2026-12-07, each with a test that failed first

- with the status check run, a restart need shows twice, as the banner and as the warning row.
- CheckRun grows without bound (about 35k status rows a year, no pruning, no index on check, ran_at); keep the last N per check.
- a model gone from OpenRouter reads "openrouter unreachable: HTTP 404: Model not found" in the picker; map a 404 on /models/{id}/endpoints to "No longer on OpenRouter's live list."
- saving the findings (page and PUT /api/insights/findings) gives a 500 when config/ cannot be written; catch OSError as Apply does.
- changing the inference key name in Settings does not recheck rule 8 (global budget within the key's limit); the next status check warns.

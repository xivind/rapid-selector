# rapidselector-configurator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `rapidselector-configurator`, the container that owns rapid-selector's configuration (models, clients and keys, budgets, settings), checks every change against fixed rules, generates `config/gateway.yaml`, keeps LiteLLM matching, runs the timed checks, and serves a dark web page and a JSON API, so the operator scripts and `config/home.env` can go.

**Architecture:** Three layers. Presentation (`app/web`, `app/api`, `app/scheduler.py`) calls only the service layer (`app/services`), which holds the rules and one small client each for LiteLLM and OpenRouter, and calls only storage (`app/storage`, peewee on SQLite). Rules are pure functions over a plain-data `Snapshot` of the configuration: a change builds the proposed snapshot, checks it, then saves it. The page and the API call the same service functions.

**Tech Stack:** Python 3.11, FastAPI + uvicorn, Jinja2, peewee (+ `playhouse.migrate`), APScheduler 3.x (`AsyncIOScheduler`), httpx, PyYAML, markdown-it-py, itsdangerous (Starlette's `SessionMiddleware`), htmx 2 and Bootstrap 5.3 served from the container, pytest + pytest-cov. Built with `docker compose build` from `configurator/`.

**Spec:** `docs/superpowers/specs/2026-12-06-configurator-design.md`. The mockups beside it (`2026-12-06-configurator-mockups/*.dc.html`) are the specification of the look: read their markup and `renderVals()` for layout, wording and example data.

## Global Constraints

- **The mockups are the specification of the look, not inspiration** (owner, 2026-12-06). Built pages and dialogs look exactly like them: layout, order, colours, type, spacing, corner radii, badges, icons and wording. Where the spec changed something after they were drawn, the spec wins and the change is made in the same style.
- Dark theme only. Tokens exactly: background `#0e1116`, card `#151a21`, raised `#1c222b`, line `#29303a`, text `#e7eaef`, muted `#9ba5b2`, accent `#86abff`, button `#2f5fe0` (white text), accent tint `#1a2640`, ok `#5bd17a`/`#12261a`, due `#e8b84a`/`#2a2313`, bad `#ff8a80`/`#2d1617`, switch track off `#3a424e`. Inter for text, JetBrains Mono for names, keys and figures. Sentence case.
- The page loads nothing from the internet: htmx, Bootstrap, fonts and icons are served from `configurator/static/`. No JavaScript build step.
- Log lines: `YYYY-MM-DD HH:MM:SS LEVEL message`, 24-hour, UTC; uvicorn's lines the same. No secret or key value is ever logged.
- Secrets never go in the database. A client's key value is shown once and never stored (its SHA-256 hash, which LiteLLM itself lists, may be).
- A write-capable OpenRouter management key is never accepted.
- Money is `decimal.Decimal` everywhere (budgets in USD, prices in USD per token); never `float`.
- Storage only through the ORM; LiteLLM only through its API, never its Postgres.
- Every key keeps `allowed_routes` = `["/v1/chat/completions","/chat/completions","/v1/models","/models"]`, its team, its models, `budget_duration` `"30d"` (as `scripts/setup-keys.sh`).
- Pinned versions everywhere (`requirements.txt` with hashes, base image tag, vendored htmx/Bootstrap/fonts with their version in the file name).
- Compose: service `configurator`, container `rapidselector-configurator`, image `rapidselector-configurator`, port `${RAPIDSELECTOR_LAN_ADDRESS}:${CONFIGURATOR_PORT:-4020}:8000`, named volume `configdata` at `/data`, no `depends_on` on the gateway, healthcheck on `/health`, `restart: unless-stopped`, the shared `*logging`.
- Coverage of `configurator/app` at least 90%, enforced by pytest-cov (`--cov-fail-under=90`).
- Tests run with `cd configurator && pytest`, on Python 3.11, with no Docker, no network and no real key. Never run level 1 tests on the owner's host.
- Nothing in the code is for the owner's switch: no import, no migration from `home.env`.
- Commit messages in English, ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Work on the branch `configurator`; push and open a PR only when the owner asks.

## Review Focus

1. **Money that adds up exactly.** Budgets like 0.1 + 0.2 against 0.3 must fit (Decimal, never float); a budget that exactly fills its team is allowed. Test in Task 7.
2. **A double click on Create client.** Two requests for the same name: one key is created, the other refused "Name taken", and LiteLLM holds one key with that alias. Test in Task 11.
3. **An odd live list.** OpenRouter returns a model that vanished, a price `"0"`, a missing `input_cache_read`, or an endpoint without `max_completion_tokens`: the change is refused with a message or the price check warns "endpoint gone"; the page never shows a 500. Tests in Tasks 5 and 8.
4. **`config/` not writable** (wrong UID, read-only mount): Apply says "Not fully applied: cannot write config/gateway.yaml (permission denied)" and the database keeps the change; no 500. Test in Task 9.
5. **A session that expires while the page is open.** An htmx fragment request after 12 hours gets `HX-Redirect: /login`, so the whole page goes to the login page, never a login form inside a card. Test in Task 16.

---

## File structure

```
configurator/
├── Dockerfile
├── requirements.in / requirements.txt (pinned, hashes)
├── requirements-dev.in / requirements-dev.txt
├── pyproject.toml              pytest and coverage settings only
├── app/
│   ├── main.py                 create_app(), lifespan (db, seed, scheduler)
│   ├── settings.py             Settings.from_env()
│   ├── logging_setup.py        LOG_FORMAT, configure_logging(), uvicorn log config
│   ├── clock.py                Clock = Callable[[], datetime] (UTC)
│   ├── money.py                usd(), format_money(), format_budget(), per_million()
│   ├── errors.py               Problem, Refused, Unreachable
│   ├── auth.py                 login/logout routes, require_session, require_bearer
│   ├── scheduler.py            start_scheduler(), job wrappers
│   ├── storage/{db.py, models.py, migrations.py, backup.py}
│   ├── services/
│   │   ├── snapshot.py         Snapshot, ModelName, ClientSpec, load_snapshot(), save_snapshot()
│   │   ├── seed.py             seed_if_empty()
│   │   ├── rules.py            offline rules and field checks
│   │   ├── livelist.py         LiveModel, LiveEndpoint, live rules, the cached live list
│   │   ├── gatewayfile.py      render(), write_atomic()
│   │   ├── openrouter.py       OpenRouterClient
│   │   ├── litellm.py          LiteLLMClient
│   │   ├── apply.py            apply(), ApplyResult
│   │   ├── modelnames.py       add, change (preview, confirm), remove, update price
│   │   ├── clients.py          new, edit, delete client; delete unknown key
│   │   ├── config.py           budgets and settings
│   │   ├── checks.py           status, prices, reconciliation, warnings()
│   │   ├── metrics.py          render_metrics()
│   │   ├── smoke.py            estimate(), run_smoke()
│   │   └── insights.py         read and write the two markdown files
│   ├── web/{pages.py, fragments.py, filters.py}
│   └── api/routes.py
├── templates/  base.html, login.html, configuration.html, insights.html, docs.html,
│               partials/*.html, dialogs/*.html
├── static/     css/configurator.css, js/configurator.js (toast and small helpers),
│               vendor/{htmx-2.x.y.min.js, bootstrap-5.3.z.min.css/js, fonts/…}, favicon.svg, favicon-180.png
└── tests/      conftest.py, fakes.py, test_*.py
```

Shared names, used across tasks:

```python
# app/errors.py
@dataclass(frozen=True)
class Problem:
    field: str          # form field name, or "" for the whole change
    message: str
class Refused(Exception):      # .problems: list[Problem]
class Unreachable(Exception):  # .source: "gateway" | "openrouter" | "management"; .detail: str
```

```python
# app/services/snapshot.py  (plain data; rules read only this)
@dataclass(frozen=True)
class ModelName:
    name: str; kind: Literal["vmodel", "experiment"]; default: bool   # default: one of the five
    openrouter_id: str; endpoint: str                                   # "deepinfra/fp8"
    input_price: Decimal; output_price: Decimal; cache_read_price: Decimal | None
    max_tokens: int; reasoning: bool; reasoning_effort: str | None    # None = the model's default
    max_output: int | None; effort_levels: tuple[str, ...]           # stored from the live list at add/change
    @property
    def host(self) -> str  # "deepinfra"
@dataclass(frozen=True)
class ClientSpec:
    name: str; team: Literal["production", "experiments"]; budget: Decimal
    rpm: int | None; tpm: int | None; models: frozenset[str]   # empty for experiments (= all)
    builtin: bool
@dataclass(frozen=True)
class Snapshot:
    models: tuple[ModelName, ...]; clients: tuple[ClientSpec, ...]
    global_budget: Decimal; team_budgets: Mapping[str, Decimal]   # {"production":…, "experiments":…}
    allowed_hosts: tuple[str, ...]; default_max_tokens: int; retention_days: int
    inference_key_name: str; management_key_expires: date | None; metrics_enabled: bool
    def replace(self, **changes) -> "Snapshot"
    def model(self, name: str) -> ModelName          # KeyError if absent
    def client(self, name: str) -> ClientSpec
def load_snapshot() -> Snapshot
def save_snapshot(s: Snapshot) -> None   # one transaction; the only writer of config rows
```

`reasoning_effort` (owner, 2026-12-06): set in Add model and Change model, changed with **Edit** on a model's row (`EditModel.dc.html`). The example's `kimi-k3@deepinfra` seeds it as `high`. Seeded names get `max_output` and `effort_levels` from the first price check.

---

### Task 0: Branch and the facts the build depends on

No code. Check current docs and the v1.110.4 wheel; record each finding, dated with its source, in `docs/provider-facts.md` (new sections "OpenRouter's live list for the configurator", "Scoped management keys", "LiteLLM for the configurator").

**Files:** Modify `docs/provider-facts.md`.

- [ ] **Step 1:** `git switch -c configurator`.
- [ ] **Step 2: OpenRouter's live list.** Read https://openrouter.ai/docs (models, endpoints, ZDR endpoints). Record: the call that lists models (`GET /api/v1/models`?), the call that lists one model's endpoints (`GET /api/v1/models/{author}/{slug}/endpoints`?), and in each endpoint the fields for tag (`host/quantization`), prompt, completion and `input_cache_read` prices, `supports_implicit_caching`, output limit (`max_completion_tokens`?), and whether it is zero data retention. Say whether `GET /api/v1/endpoints/zdr` (what `check-prices.sh` uses) is still the ZDR source, and whether any of these needs a key. Record which reasoning levels each model accepts and its default level (and where the list says so; if it does not, stop and tell the owner), whether the list includes `:free` variants, whether OpenRouter lists a cache-write price and whether LiteLLM v1.110.4 has `cache_creation_input_token_cost` for OpenRouter (rule 6).
- [ ] **Step 3: Scoped management keys.** Read https://openrouter.ai/blog/announcements/scoped-management-keys/ and https://openrouter.ai/docs/guides/overview/auth/management-api-keys. Record: which scope reads `/api/v1/credits`, `/api/v1/keys`, `/api/v1/activity`; whether one read-only key can read all three; whether any API call tells the calling management key's own scopes or expiry (`expires_at`), so its days left need no setting; what a missing scope answers (status and body).
- [ ] **Step 4: LiteLLM v1.110.4** (`uv pip download litellm==1.110.4 --no-deps` into the scratchpad, read the source). Record: (a) whether `GET /global/spend` or `GET /user/info?user_id=litellm-proxy-budget` gives the running `max_budget`, and whether `GET /config/field/info?field_name=maximum_spend_logs_retention_period` gives the running retention, so restart-needed is a plain comparison; if neither, the signal a restart leaves (e.g. a start time in `/health/readiness`); (b) where the running version is reported (`/health/readiness` `litellm_version`?); (c) how the admin UI's session keys look in `GET /key/list?return_full_object=true` on this version (the 2026-11-06 finding says not listed at all; confirm), so unknown keys can leave them out; (d) whether `POST /key/update` accepts the hash in `key`; (e) that `GET /key/list` pages with `size` up to 100.
- [ ] **Step 5:** Commit: `docs: facts for the configurator (OpenRouter live list, scoped keys, LiteLLM)`.

Where a finding contradicts a choice below, stop and tell the owner before Task 5.

**Found (2026-12-06, `docs/provider-facts.md`), and what it changes below:**
- Live list: `/api/v1/models` (with `.reasoning`), `/api/v1/models/{id}/endpoints` (every host) and `/api/v1/endpoints/zdr` (zero data retention, matched on `model_id` and `tag`). All public. The host is a tag's first part; tags have one to three parts.
- Effort levels: a model's `reasoning.supported_efforts` (`null` = every level: `max xhigh high medium low minimal none`), `default_effort`, and `mandatory` (then `none` is refused). No `reasoning` = the model doesn't reason.
- Extra price parts (`request`, `input_cache_write`, `input_cache_write_1h`, `internal_reasoning` different from `completion`, `overrides`, `image`, `image_token`, `image_output`, `audio`, `input_audio_cache`): LiteLLM would record such an endpoint wrong, so it is not pickable, reason `"Prices the gateway can't record"`, and the price check warns if a pinned endpoint gains one (my call, rule 5 and principle 10; for the owner to confirm). `web_search` is ignored (charged only when a request asks for web search) and `discount` is already in the listed prices.
- Scopes cannot be read through the API, so no write-capable key is refused at start: `key_scopes()` and the start-up refusal are dropped; the README says to create an **organization-scoped, read-only** management key (a workspace-scoped one cannot read the balance). Management key expiry: `GET /api/v1/key` `expires_at`, else the setting.
- LiteLLM leaves its admin UI's session keys out of `/key/list` itself, so unknown keys need no filter of our own. `/key/update` takes the hash. Version from `/health/readiness` `litellm_version`; running global budget from `/global/spend` `max_budget`; retention from `/config/field/info`.

---

### Task 1: Package skeleton, settings, logging, health

**Files:** Create `configurator/{pyproject.toml, requirements.in, requirements.txt, requirements-dev.in, requirements-dev.txt}`, `app/{__init__,main,settings,logging_setup,clock,money,errors}.py`, `tests/{conftest.py,test_settings.py,test_logging.py,test_money.py,test_health.py}`. Modify `.gitignore` (add `configurator/.venv/`, `configurator/.coverage`, `config/model-findings.md`).

**Interfaces — Produces:**
- `Settings.from_env(env: Mapping[str, str]) -> Settings`, frozen dataclass: `password`, `secret_key`, `master_key`, `key_open_webui`, `key_system_tests`, `management_key: str | None`, `gateway_url` (`CONFIGURATOR_GATEWAY_URL`, default `http://gateway:4000`), `openrouter_url` (`CONFIGURATOR_OPENROUTER_URL`, default `https://openrouter.ai/api/v1`), `config_dir: Path` (`CONFIGURATOR_CONFIG_DIR`, default `/config`), `provider_facts: Path` (`CONFIGURATOR_PROVIDER_FACTS`, default `/docs/provider-facts.md`), `data_dir: Path` (`CONFIGURATOR_DATA_DIR`, default `/data`), `commit` (`RAPIDSELECTOR_COMMIT`, default `unknown`), `lan_address` and `gateway_port` (`RAPIDSELECTOR_LAN_ADDRESS`, `GATEWAY_PORT`, optional, for the base URL shown with a new key). Required: `CONFIGURATOR_PASSWORD`, `CONFIGURATOR_SECRET_KEY`, `LITELLM_MASTER_KEY`, `KEY_OPEN_WEBUI`, `KEY_SYSTEM_TESTS`; else `StartupError` naming every missing one. `__repr__` shows no secret.
- `configure_logging() -> None`; `LOG_FORMAT = "%(asctime)s %(levelname)s %(message)s"`, `DATE_FORMAT = "%Y-%m-%d %H:%M:%S"`, UTC (`time.gmtime`); `uvicorn_log_config() -> dict` with the same formatter for `uvicorn`, `uvicorn.error`, `uvicorn.access`; `httpx`/`httpcore` at WARNING.
- `create_app(settings: Settings, *, clock: Clock = utcnow, openrouter=None, litellm=None, start_scheduler: bool = True) -> FastAPI`. Clients default to real ones; tests pass fakes. `app_from_env() -> FastAPI` = `configure_logging()` then `create_app(Settings.from_env(os.environ))`, for uvicorn's `--factory`.
- `money.py`: `usd(x: str | int | Decimal) -> Decimal` (refuses float), `format_money(d)` exactly like `common.jq`'s `money` (`$19.30`; below 1 cent 4 decimals; below 0.0001 6 decimals; `-$0.19`; `None` → `-`), `format_budget(d)` (`$6`, `$2.50`), `per_million(price) -> Decimal`.

- [ ] **Step 1: Write the failing tests**

```python
def test_missing_settings_named(): 
    with pytest.raises(StartupError) as e: Settings.from_env({})
    for n in ["CONFIGURATOR_PASSWORD","CONFIGURATOR_SECRET_KEY","LITELLM_MASTER_KEY","KEY_OPEN_WEBUI","KEY_SYSTEM_TESTS"]:
        assert n in str(e.value)
def test_repr_hides_secrets(env): assert env["CONFIGURATOR_PASSWORD"] not in repr(Settings.from_env(env))
def test_log_line_format(caplog_formatted):   # a record formatted by configure_logging's handler
    assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d INFO prices checked", line)
def test_log_time_is_utc(): ...  # record created at a known epoch formats as its UTC time
def test_money_like_jq():
    assert [format_money(usd(x)) for x in ["19.3","0.0012","0.000001","-0.19"]] == ["$19.30","$0.0012","$0.000001","-$0.19"]
    assert format_money(None) == "-"
def test_budget_format(): assert format_budget(usd(6)) == "$6" and format_budget(usd("2.5")) == "$2.50"
def test_usd_refuses_float(): pytest.raises(TypeError, usd, 0.1)
def test_health_needs_no_password(client): assert client.get("/health").json() == {"status": "ok"}
```

- [ ] **Step 2:** Create a venv (`cd configurator && uv venv -p 3.11 .venv && uv pip install -r requirements-dev.txt`, after `uv pip compile --generate-hashes` of both `.in` files with exact pins). Run `pytest` → FAIL (modules missing).
- [ ] **Step 3:** Implement. `pyproject.toml`: `[tool.pytest.ini_options] addopts = "--cov=app --cov-report=term-missing --cov-fail-under=90"`, `testpaths = ["tests"]`. `conftest.py` provides `env` (fake secrets), `settings`, `tmp_paths`, a fixed `clock`, and `client` (FastAPI `TestClient`, scheduler off).
- [ ] **Step 4:** `pytest` → PASS.
- [ ] **Step 5:** Commit `configurator: skeleton, settings, logging, health`.

---

### Task 2: Storage

**Files:** Create `app/storage/{db.py,models.py,migrations.py,backup.py}`, `tests/test_storage.py`.

**Interfaces — Produces:**
- `db.py`: `database = peewee.DatabaseProxy()`; `open_database(path: Path) -> None` (SQLite, `journal_mode=wal`, `foreign_keys=1`, then `migrate()`); `DecimalText(Field)` storing `str(Decimal)`, returning `Decimal`.
- `models.py` (peewee): `Setting` (one row: `global_budget`, `allowed_hosts` text space-separated, `default_max_tokens`, `retention_days`, `inference_key_name`, `management_key_expires` date null, `metrics_enabled`), `Team` (`id` "production"/"experiments", `budget`), `ModelRow` (fields of `ModelName`, `name` unique), `ClientRow` (fields of `ClientSpec` minus `models`, `name` unique, `key_hash` null), `ClientModel` (`client`, `model_name`; unique pair; cascade on client delete), `CheckRun` (`check` "status"/"prices"/"reconcile", `ran_at`, `ok`, `data` JSON text, `error` null), `LiveListCache` (`fetched_at`, `data` JSON), `State` (`key` unique, `value` JSON text).
- `migrations.py`: `SCHEMA_VERSION = 1`; `migrate() -> None` creates the tables on an empty file, records `State["schema_version"]`, and runs `playhouse.migrate` steps for later versions (none yet; the loop and the version check exist).
- `State` keys used later: `schema_version`, `applied_once` (bool), `apply_missing` (list of str), `file_written_at` (ISO), `title_model_ok`.
- `backup.py`: `main() -> None`, run as `python -m app.storage.backup`: `sqlite3` backup API from `/data/configurator.sqlite` into a temporary file, then streams it to stdout. Opens the source read-only (`file:…?mode=ro`, `uri=True`).

- [ ] **Step 1: Write the failing tests**

```python
def test_empty_file_migrates(tmp_path): open_database(tmp_path/"c.sqlite"); assert State.get(key="schema_version").value == "1"
def test_migrate_twice_is_harmless(tmp_path): ...  # second open_database changes nothing
def test_decimal_round_trip(db): ModelRow(... input_price=usd("0.0000000042")).save(); assert ModelRow.get().input_price == Decimal("0.0000000042")
def test_client_name_unique(db): second insert raises IntegrityError
def test_backup_streams_a_consistent_copy(db_file, capsysbinary): main(); copy opens and has the same rows
def test_backup_never_writes(db_file): mtime and bytes of the source unchanged
```

- [ ] **Step 2:** `pytest tests/test_storage.py` → FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** PASS.
- [ ] **Step 5:** Commit `configurator: storage, migrations, backup`.

---

### Task 3: Snapshot and first start

**Files:** Create `app/services/snapshot.py`, `app/services/seed.py`, `tests/test_snapshot.py`, `tests/test_seed.py`. Add `PyYAML` to `requirements.in`.

**Interfaces — Consumes:** Task 2 models. **Produces:** the `Snapshot` types above; `seed_if_empty(example: Path, settings: Settings) -> bool` (True if it seeded). Seeds from `config/gateway.example.yaml`: every entry (kind from `model_info.rapidselector_kind`; `default=True` for the five `vmodel-*` names; prices with `usd(str(value))` from the YAML text so no float is ever made — load with a YAML loader that keeps numbers as strings for the price keys), `max_tokens`, `reasoning`, `reasoning_effort`; global budget from `litellm_settings.max_budget`; retention from `maximum_spend_logs_retention_period`. Then: teams production 6, experiments 2; clients `open-webui` (production, budget 2, models `vmodel-simple-chat` and `vmodel-advanced-chat`, builtin) and `system-tests` (experiments, budget 1, builtin); settings defaults: allowed hosts `coreweave deepinfra`, default max tokens 8192, inference key name `rapidselector-gateway`, metrics off. Nothing else (no file write, no LiteLLM call); `applied_once` false.

- [ ] **Step 1: Write the failing tests**

```python
def test_seed_from_example(db, example): assert seed_if_empty(example, settings)
    s = load_snapshot()
    assert [m.name for m in s.models if m.kind=="vmodel"] == ["vmodel-simple-agent","vmodel-advanced-agent","vmodel-simple-chat","vmodel-advanced-chat","vmodel-coding"]
    assert {m.name for m in s.models if m.kind=="experiment"} == {"gpt-oss-120b@coreweave","kimi-k3@deepinfra"}
    kimi = s.model("kimi-k3@deepinfra"); assert kimi.input_price == Decimal("0.00000285") and kimi.reasoning_effort == "high"
    assert s.global_budget == 10 and s.team_budgets == {"production": 6, "experiments": 2}
    assert [(c.name, c.budget) for c in s.clients] == [("open-webui", 2), ("system-tests", 1)]
def test_seed_only_when_empty(db, example): seed_if_empty(...); assert not seed_if_empty(...)
def test_seed_writes_no_file(db, example, tmp_config): assert not (tmp_config/"gateway.yaml").exists()
def test_save_load_round_trip(db): s2 = s.replace(global_budget=usd(12)); save_snapshot(s2); assert load_snapshot() == s2
```

The real `config/gateway.example.yaml` is the fixture (path from the repo root), so the seed follows the example as it changes.

- [ ] **Steps 2–5:** run → FAIL; implement; run → PASS; commit `configurator: snapshot and first start from the example`.

---

### Task 4: The generated gateway file

**Files:** Create `app/services/gatewayfile.py`, `tests/test_gatewayfile.py`.

**Interfaces — Produces:** `render(s: Snapshot) -> str` (YAML text; a header comment: generated by the configurator, do not edit); `write_atomic(path: Path, text: str) -> bool` (False if the file already holds exactly `text`; else writes `path.with_name("."+name+".tmp")`, `fsync`, `os.replace`; returns True). Each entry as in the example: `model: openrouter/<id>`, `api_key: os.environ/RAPIDSELECTOR_OPENROUTER_KEY`, `max_tokens`, `reasoning_effort` when set, prices (plain decimal notation, never exponent), `extra_body.provider` = `order`/`only` `[endpoint]`, `allow_fallbacks: false`, `zdr: true`, `data_collection: deny`; `model_info` `rapidselector_kind`, `reasoning`. `litellm_settings` and `general_settings` exactly the example's keys and values, with `max_budget` and `maximum_spend_logs_retention_period: "<n>d"` from the snapshot.

- [ ] **Step 1: Write the failing tests**

```python
def test_round_trip_equals_example(db, example):   # seed from the example, render, parse both
    seed_if_empty(example, settings); assert yaml.safe_load(render(load_snapshot())) == yaml.safe_load(example.read_text())
def test_prices_never_in_exponent(): assert "e-" not in render(snapshot_with_price("0.0000000042"))
def test_write_atomic_skips_same(tmp_path): assert write_atomic(p, t) and not write_atomic(p, t)
def test_write_atomic_replaces_whole_file(tmp_path): no ".gateway.yaml.tmp" left; content == new text
def test_write_atomic_permission_denied(tmp_path): read-only dir → PermissionError raised (Task 9 reports it)
```

- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: generated gateway file`.

---

### Task 5: Fakes and the OpenRouter client

**Files:** Create `tests/fakes.py`, `app/services/openrouter.py`, `tests/test_openrouter.py`.

**Interfaces — Produces:**
- `tests/fakes.py`: `FakeOpenRouter` and `FakeLiteLLM`, each with state (dicts) and an `httpx.MockTransport` (`.transport`), failure switches (`down=True` → connection error; `status_for[path] = 500`), and recorded requests (`.requests`). Shapes from `tests/fixtures/openrouter-*.json` and Task 0's findings. `FakeOpenRouter.live` holds models and endpoints; helpers `drift_price(model, tag, prompt=...)`, `remove_endpoint(...)`, `drop_zdr(...)`.
- `OpenRouterClient(base_url: str, management_key: str | None, transport: httpx.BaseTransport | None = None, timeout: float = 30)`. Methods (async):
  - `live_models() -> list[LiveModel]` and `endpoints(model_id: str) -> list[LiveEndpoint]` (public; `Unreachable("openrouter")` on failure).
  - `@dataclass LiveModel(id: str, name: str)`, `@dataclass LiveEndpoint(model_id, tag, host, prompt: Decimal, completion: Decimal, cache_read: Decimal | None, caches: bool, zdr: bool, flex: bool, safety_retention: bool, max_output: int | None, effort_levels: tuple[str, ...])`. A field it cannot read makes the endpoint unpickable with the reason "OpenRouter's list lacks <field>", never an exception.
  - Management (raise `ManagementMissing` without a key; `Unreachable("management")` on no answer; `NotPermitted(figure, detail)` on 401/403; both new exceptions live in `app/errors.py`): `credits() -> Credits(total, usage)`, `inference_key(name: str) -> KeyInfo(hash, disabled, limit, remaining, usage_daily, usage_weekly, usage_monthly, limit_reset, expires_at)` (lookup by name as `lib.sh`'s `inference_key_hash`: none → "no key named X", several → "N keys named X: give the gateway's key a name of its own"), `activity(key_hash) -> list[dict]`, `management_key_expiry() -> datetime | None` (`GET /api/v1/key`; None when it does not answer or has no expiry).

- [ ] **Step 1: Write the failing tests** — one each: endpoints parsed with Decimal prices from strings; `"0"` price parsed (rules refuse it later); missing `input_cache_read` → `cache_read None`; missing output limit → `max_output None`; unreadable field → unpickable with reason; down → `Unreachable`; no management key → `ManagementMissing`; 403 on credits → `NotPermitted("balance", …)`; inference key not found / two found → messages above; the management key is sent as `Authorization: Bearer` and appears in no log line (`caplog`).
- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: OpenRouter client and fakes`.

---

### Task 6: The LiteLLM client

**Files:** Create `app/services/litellm.py`, `tests/test_litellm.py`; extend `tests/fakes.py`.

**Interfaces — Produces:** `LiteLLMClient(base_url, master_key, transport=None, timeout=30)`; every failure to answer is `Unreachable("gateway")`, a refusal is `GatewayRefused(status, message)` (in `app/errors.py`). Async methods:
- `model_info() -> list[dict]` (`.data`), `running_settings() -> RunningSettings(global_budget: Decimal | None, retention_days: int | None, version: str | None)` (sources from Task 0).
- `ensure_team(team_id: str, budget: Decimal, models: list[str]) -> None` (`/team/info` 404 → `/team/new`, else `/team/update`; payload `team_id`, `team_alias`, `models`, `max_budget`, `budget_duration "30d"`).
- `ensure_key(alias, *, key_value: str | None, key_hash: str, team_id, budget, models, rpm, tpm) -> Literal["created","updated","missing"]` (`/key/info?key=<hash>`; exists → `/key/update`; absent and `key_value` given → `/key/generate`; absent without a value → `"missing"`). Payload as `setup-keys.sh`'s `ensure_key`, `allowed_routes` from Global Constraints.
- `list_keys() -> list[dict]` (pages of 100 until done), `delete_key(key_hash) -> None`, `global_budget_row() -> dict` (`/user/info?user_id=litellm-proxy-budget` `.user_info`), `team_info(team_id) -> dict`, `daily_activity(first: date, last: date) -> list[dict]` (all pages, at most 100), `chat(key: str, model: str, body: dict) -> tuple[int, Decimal | None]` (status and `x-litellm-response-cost`), `post_status(key, path, body) -> int`.
- `key_hash(value: str) -> str` (SHA-256 hex, as LiteLLM).

- [ ] **Step 1: Write the failing tests:** ensure_team creates then updates (second call sends `/team/update`); ensure_key payload equals the expected dict (routes, `budget_duration`, rpm/tpm null when None); ensure_key without a value on an absent key returns `"missing"` and sends nothing; `list_keys` follows pages; `chat` reads the cost header, missing header → `None`; down → `Unreachable("gateway")`; no key value appears in any log line during `ensure_key`.
- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: LiteLLM client`.

---

### Task 7: Offline rules and field checks

**Files:** Create `app/services/rules.py`, `tests/test_rules.py`.

**Interfaces — Produces** (all pure, return `list[Problem]`, empty = passes; field names in brackets):
- `check_snapshot(s: Snapshot) -> list[Problem]`: every offline rule on the whole configuration: 4 allowed hosts, 5 prices above zero, 7 `max_tokens` whole and above zero, 9 teams fit global, 10 clients fit their team, 11 production clients call virtual models only (and at least one), the five defaults present, names well formed and unique, one model@host name per model and host.
- Field checks for forms (`form`, `field`, values) used by both save and the htmx check route: `check_vmodel_name(rest: str, s) ` [`name`] (`vmodel-` + `[a-z0-9-]+`, not taken), `check_model_host_name(name, s)` [`name`] (`[a-z0-9-]+@[a-z0-9-]+`, not starting `vmodel-`, not taken), `check_client_name(name, s)` [`name`] (`[a-z0-9-]+`, not taken, not `open-webui`/`system-tests`), `check_budget_text(text) -> tuple[Decimal | None, list[Problem]]` ("A number of USD, at least 0."), `check_limit_text(text, required: bool)`, `check_max_tokens_text(text, max_output: int | None)`, `check_effort(value: str | None, levels: tuple[str, ...], reasons: bool)` [`effort`] (`"Not a level this model accepts."`).
- `rule_global_fits_key_limit(global_budget, key_limit: Decimal | None) -> list[Problem]` (rule 8; None → empty here, the warning is Task 12's).
- Exact texts: budget not fitting a team: `"Team production has $1 left of $6."` (`format_budget`, left = team budget − other clients' budgets); teams not fitting: `"The global budget has $X left of $Y."`; global below teams: `"The teams' budgets add up to $X, more than $Y."`; rule 8: `"The global budget is above the inference key's limit of $X."`; production without models: `"Pick at least one virtual model."`; host: `"Host <h> is not an allowed host."`; removing an allowed host in use: `"Pinned to <h>: <names>."`; removing an added vmodel still called: `"Still called by <clients>."`.

- [ ] **Step 1: Write the failing tests** — one test per rule and per field check, named `test_rule_<n>_<what>` and `test_field_<what>`, each with one passing and one failing case and the exact message. Plus:

```python
def test_budgets_add_up_exactly():   # Review Focus 1
    s = base.replace(team_budgets={"production": usd("0.3"), "experiments": usd(0)})
    s = with_clients(s, [("a", "0.1"), ("b", "0.2")])
    assert check_snapshot(s) == []
def test_budget_filling_team_exactly_is_allowed(): ...
def test_budget_message_without_who(): msg == "Team production has $1 left of $6." and "Open WebUI" not in msg
def test_vmodel_name_prefix_enforced(): check_vmodel_name("Coding!", s)[0].field == "name"; check_vmodel_name("coding-2", s) == []
def test_model_host_name_cannot_start_vmodel(): ...
def test_one_name_per_model_and_host(): ...
```

- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: rules and field checks`.

---

### Task 8: Live rules and the cached live list

**Files:** Create `app/services/livelist.py`, `tests/test_livelist.py`.

**Interfaces — Consumes:** `OpenRouterClient`, `LiveEndpoint`. **Produces:**
- `pickable(ep: LiveEndpoint, allowed_hosts) -> tuple[bool, str]` with the mockup's reasons: `"Yes"`, `"Host not allowed"`, `"No zero retention"`, plus `"Flex tier"`, `"Safety retention"`, `"Prices the gateway can't record"`, `"Free variant"` (a model id ending `:free`, rule 2; also refused by `check_snapshot`), `"OpenRouter's list lacks <field>"`.
- `check_against_live(m: ModelName, ep: LiveEndpoint | None) -> list[Problem]` (rules 5 and 6, as `check-prices.sh` part 2, the same verdict texts: `"no zero data retention endpoint <tag> for <id>"`, `"price is now … per token, configured …"`, `"the endpoint caches at … per token, and no cache_read_input_token_cost is configured"`, …; prices compared exactly as Decimal).
- `async cached_models(orc, clock) -> tuple[list[LiveModel], datetime]` (from `LiveListCache` if under 60 minutes old, else fetched and stored); `async fresh_endpoints(orc, model_id) -> list[LiveEndpoint]` (always live; used when saving).

- [ ] **Step 1: Write the failing tests:** each reason; each verdict text; exact Decimal comparison (`"0.00000014"` equals `Decimal("1.4E-7")`); a price `"0"` refused; endpoint gone → problem, not exception (Review Focus 3); the cache is reused within 60 minutes and refetched after (fixed clock).
- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: live list and live rules`.

---

### Task 9: Apply

**Files:** Create `app/services/apply.py`, `tests/test_apply.py`.

**Interfaces — Consumes:** Tasks 3, 4, 6, 7. **Produces:**
- `@dataclass ApplyResult(file_changed: bool, missing: list[str])`.
- `async apply(ctx, s: Snapshot) -> ApplyResult` (`ctx` is Task 12's `CheckContext`; define the dataclass here, Task 12 uses it): (1) `check_snapshot(s)` must be empty, else `Refused`; (2) `write_atomic(config_dir/"gateway.yaml", render(s))`, on `OSError` add `"cannot write config/gateway.yaml (<strerror>)"` to missing and go on; if changed, `State["file_written_at"] = now`; (3) `ensure_team("team-production", …, all vmodel names)`, `ensure_team("team-experiments", …, all names)`; (4) `ensure_key` for every client: alias `key-<name>`, built-ins with their start-up value (`key_open_webui`, `key_system_tests`), added clients by stored hash only; `"missing"` adds `"key-<name> is missing in LiteLLM: delete the client and create it again"`; experiments clients get all names; (5) `State["applied_once"] = True` and `State["apply_missing"] = missing`. A `Unreachable`/`GatewayRefused` at step 3 or 4 records what was not done yet and returns it in `missing`.
- `async apply_after_save(ctx, s) -> ApplyResult | None`: does nothing (None) until `applied_once`; then `apply`.
- Not here: live checks. The Apply button (Task 10's `apply_now`) runs the live rules first.

- [ ] **Step 1: Write the failing tests:**

```python
async def test_apply_writes_file_and_matches_litellm(...): result.missing == [] and fake_litellm.teams/keys as expected
async def test_apply_twice_changes_nothing(...): second result.file_changed is False; no create calls the second time   # principle 12
async def test_gateway_down_halfway(...): missing names the teams/keys not done; State apply_missing set; file written
async def test_config_not_writable(...): read-only dir → missing == ["cannot write config/gateway.yaml (Permission denied)", ...]; no exception   # Review Focus 4
async def test_before_first_apply_nothing_happens(...): apply_after_save returns None; no file; no LiteLLM call
async def test_added_client_key_missing(...): "key-home-assistant is missing in LiteLLM: delete the client and create it again"
```

- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: apply`.

---

### Task 10: Model names

**Files:** Create `app/services/modelnames.py`, `tests/test_modelnames.py`.

**Interfaces — Consumes:** Tasks 7–9. **Produces** (async; raise `Refused` or `Unreachable`; on success save the snapshot, then `apply_after_save`, and return the `ApplyResult | None`):
- `add_model(*, model_id, tag, use_as: Literal["experiment","new-vmodel"] | str, name: str, max_tokens: int, effort: str | None)`: `use_as` is "experiment", "new-vmodel" (then `name` is the part after `vmodel-`), or an existing virtual model name (then it is `change_model`). Fetches `fresh_endpoints`; the endpoint must be pickable; prices, cache price and `reasoning` come from the live endpoint (never typed); `max_tokens` checked against `max_output`.
- `preview_change(vmodel, model_id, tag) -> ChangePreview(rows: list[(what, now, after, factor)], dearer: bool, factor_range: str, callers: list[(client, team, budget)], rules_passed: list[str], title_warning: str | None)`. Rows and the rules list exactly as `ChangeModel.dc.html` (`Model`, `Endpoint`, `Input`, `Output`, `Cached input`, `Max tokens`, `Reasoning effort`; factor `×20.4`, `same`); `title_warning` = `"vmodel-simple-chat would be dearer than vmodel-advanced-chat: Open WebUI's titles would no longer use the cheaper model."` when, after the change, simple-chat's input or output price is above advanced-chat's.
- `edit_model(name, *, max_tokens_text, effort)`: checks against the stored `max_output` and `effort_levels`; no live call.
- `change_model(vmodel, model_id, tag, max_tokens, effort)`: repoints; the old target becomes an experiment named `<id after "/">@<host>` unless a name for that model and host exists (keeps `reasoning_effort`).
- `remove_model(name)`: defaults refused (`"A default virtual model cannot be removed."`); an added vmodel only when no client calls it; experiment always.
- `update_price(name)`: sets prices to the live endpoint's.
- `apply_now()`: live rules on every name (any problem → `Refused`), then `apply`.

- [ ] **Step 1: Write the failing tests:** add experiment saves with live prices; add new virtual model `vmodel-coding-2` (and refused `Coding`); add duplicate model and host refused; endpoint on a disallowed host refused with `"Host not allowed"`; live list down → `Unreachable` and nothing saved; change keeps callers and creates `deepseek-v4.1-flash@deepinfra` (from the example's `vmodel-coding`) unless it exists; preview factors `×20.4`, `×33.9`, `×67.9` for the mockup's example prices; title warning appears when simple-chat becomes dearer, not otherwise; remove default refused; remove called added vmodel refused with callers; update price; `apply_now` refuses on drift; edit model sets effort `high` → None ("The model's default") and refuses a level the model does not accept and max tokens above `max_output`, with no call to the fake OpenRouter.
- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: add, change and remove model names`.

---

### Task 11: Clients, budgets, settings

**Files:** Create `app/services/clients.py`, `app/services/config.py`, `tests/test_clients.py`, `tests/test_config.py`.

**Interfaces — Produces:**
- `async new_client(*, name, team, budget_text, rpm_text, tpm_text, models: list[str]) -> NewKey(name, key_value, summary)`: checks (rpm and tpm required), generates `"sk-" + secrets.token_urlsafe(32)`, calls `ensure_key` (must return `"created"`), only then saves the client with its `key_hash`. Before the first Apply it refuses: `"Apply the configuration first."` (a key in LiteLLM before its team exists would fail). `summary` as `NewClientKey.dc.html`: `"Team production · vmodel-simple-agent · $1 a month · 30 requests and 100,000 tokens a minute"`. Guarded by an `asyncio.Lock` per name and the unique constraint (Review Focus 2).
- `async edit_client(name, *, budget_text, rpm_text, tpm_text, models)`: same checks; built-ins keep their fixed models and no limits; then `apply_after_save`.
- `async delete_client(name)`: built-ins refused; `delete_key(hash)` then remove the row.
- `async delete_unknown_key(key_hash)`: only a hash in the last status run's unknown keys.
- `config.py`: `async edit_budgets(global_text, production_text, experiments_text)` (rules 8–10; rule 8's limit read live through `inference_key`; unreadable → allowed, the warning is Task 12's); `async edit_settings(allowed_hosts_text, default_max_tokens_text, retention_text, inference_key_name, management_key_expires_text, metrics_enabled)`.

- [ ] **Step 1: Write the failing tests:** new client happy path (`summary` text, key value never in `ClientRow`, hash stored); gateway down → nothing saved, `Unreachable`; double submit (`asyncio.gather` of two `new_client("home-assistant")`) → one `NewKey`, one `Refused` "Name taken", one key in the fake; limits required for added clients; production with no models refused; budget not fitting → `"Team production has $1 left of $6."`; edit within fixed models for open-webui; delete built-in refused; key value absent from all log output of `new_client` (`caplog`); edit budgets rule 8 refused when above the limit and allowed when the limit is unreadable; removing an allowed host in use refused with names.
- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: clients, budgets and settings`.

---

### Task 12: The checks and the warnings

**Files:** Create `app/services/checks.py`, `tests/test_checks.py`, `configurator/tests/fixtures/`, copied from the repo's `tests/fixtures/` (OpenRouter and gateway answers), plus new ones from Task 0.

**Interfaces — Produces:**
- `CheckContext(settings, openrouter, litellm, clock)` (from Task 9's `apply.py`, moved to `app/services/context.py` if that reads better), built once in the lifespan and kept on `app.state.ctx`; the service functions of Tasks 9–11 and 15 take the same `ctx` as their first argument.
- `async run_status(ctx) -> CheckRun`, `async run_prices(ctx) -> CheckRun`, `async run_reconcile(ctx, days: int = 7) -> CheckRun`. Each stores a `CheckRun` and returns it; a missing management key stores `data = {"not_set_up": true}`, `ok = True`.
- Status `data`: the figures of `status.jq` (`balance_usd`, `key{…}`, `forecast_month_usd`, `gateway{…}`, `teams[]`, `management_key_days_left`) plus `unknown_keys: [{hash, alias, team_id}]` (management key days left from the API where Task 0 found it reports expiry, else from the setting), `restart_needed: bool`, `running: {global_budget, retention_days, version}`, `unreadable: [{figure, detail}]`. Warnings exactly `status.jq`'s texts and thresholds (balance below $10; key disabled; budget above 80%; resets not aligned; management key expiring within 30 days), plus `"Restart needed: the gateway runs an older configuration."`, `"Unknown key <alias or hash prefix> in LiteLLM."`, `"The management key cannot read the <figure>: <detail>"`, and rule 8's `"The global budget could not be checked against the inference key's limit: <reason>"`. Restart needed = applied and (`/model/info` names, ids, prices, `max_tokens` or `reasoning_effort` differ from the snapshot, or running global budget or retention differ). Unknown keys = keys in `/key/list` whose alias is not `key-<client>` (LiteLLM already leaves out its own).
- Prices `data`: per name `{name, verdict}` (Task 8's texts), `ok` when all pass. Refreshes `LiveListCache`, and stores each name's current `max_output` and `effort_levels` from its endpoint (this is how seeded names get them; neither is a price, so no warning).
- Reconcile `data`: `reconcile.jq`'s `lines`, `days`, `flagged`, `max_abs_diff_usd`, for the completed UTC days before today, threshold max($0.05, 5%).
- `warnings(now) -> list[Warning(kind: "error"|"due", text, action: None | "copy-restart" | "update-price:<name>" | "delete-key:<hash>" | "apply-again")]`, combining: not applied yet (banner, not a list row), `apply_missing` ("Not fully applied: …" + apply-again), the latest runs' warnings, price drift (update-price), unknown keys (delete-key), the title-model warning (due), and a run that could not reach its source ("The status check could not reach <source> at <time>.").

- [ ] **Step 1: Write the failing tests:** status from the existing fixtures gives the same numbers and warnings as `status.jq` does for them (assert the values; the fixture's expected outcome is in `tests/ops-logic.bats`); not set up without a management key, and no warning; 403 on credits → unreadable warning naming "balance"; unknown key listed; restart needed when `/model/info` has an old price; prices drift → `update-price` action; endpoint gone → verdict; reconcile from `gateway-daily-activity*.json` and `openrouter-activity.json` equals the bats expectations (flagged count, max diff); gateway down → "could not reach" warning and no exception.
- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: status, prices and reconciliation checks`.

---

### Task 13: Scheduler

**Files:** Create `app/scheduler.py`, `tests/test_scheduler.py`; modify `app/main.py` lifespan.

**Interfaces — Produces:** `build_scheduler(ctx) -> AsyncIOScheduler` with jobs `status` (interval 15 min), `prices` (interval 60 min), `reconcile` (cron 06:00 UTC), each `id=…`, `replace_existing=True`, `misfire_grace_time=300`, `max_instances=1`, `coalesce=True`, timezone UTC; each job wraps its `run_*` and logs `"<check> checked: <summary>"` or the error, never raising. Lifespan: `open_database`, `seed_if_empty`, start the scheduler (unless `start_scheduler=False`), then run status and prices once in the background.

- [ ] **Step 1: Write the failing tests:** the three jobs with their triggers and options (inspect `get_jobs()`); a job whose check raises logs one ERROR line and the scheduler goes on; `Run now` (`run_job_now(ctx, "status")`) refuses a second concurrent run (`"The status check is already running."`).
- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: scheduler`.

---

### Task 14: `/metrics`

**Files:** Create `app/services/metrics.py`, `tests/test_metrics.py`; route in `app/web/pages.py` (no auth).

**Interfaces — Produces:** `render_metrics(status: CheckRun | None, reconcile: CheckRun | None) -> str`, from stored runs only. Names, types (`gauge`) and order exactly `status.sh --prometheus` then `reconcile.sh --prometheus`; help texts the same, with `status.sh`/`reconcile.sh` replaced by "the status check"/"the reconciliation" (my call: the scripts are gone). `rapidselector_status_last_run_timestamp_seconds` and `…reconcile_last_run…` from `ran_at`. Unknown figures left out. Route: 404 when metrics are off; `text/plain; version=0.0.4`.

- [ ] **Step 1: Write the failing tests:** output for a known status and reconcile run equals the expected text line by line (built from the scripts' format strings above); a missing management key leaves out the OpenRouter figures; off → 404; a scrape makes no outgoing call (fakes record nothing).
- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: metrics endpoint`.

---

### Task 15: The smoke test

**Files:** Create `app/services/smoke.py`, `tests/test_smoke.py`.

**Interfaces — Produces:** `estimate(names: list[ModelName]) -> Decimal` (per name: 50 input tokens at input price + 256 output tokens at output price; shown as "under $X", rounded up to the cent); `async run_smoke(names) -> SmokeResult(rows: [(name, status, cost)], refusals: [(what, status, ok)], total: Decimal, ok: bool)`: per name one call with `KEY_SYSTEM_TESTS`, `max_tokens 256`, "Reply with the word ok.", `reasoning_effort "low"` when the name reasons and `low` is one of its levels (else none sent); pass = 200 and cost above zero; then `openai/gpt-4o` must get 4xx and `/openrouter/v1/chat/completions` 401 or 403, as `smoke-test.sh`. Never scheduled.

- [ ] **Step 1: Write the failing tests:** pass; zero cost fails ("recorded cost is zero"); missing cost header fails; refusal not refused fails; estimate for the five defaults is below $0.01.
- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: smoke test`.

---

### Task 16: Authentication

**Files:** Create `app/auth.py`, `templates/login.html`, `tests/test_auth.py`.

**Interfaces — Produces:** Starlette `SessionMiddleware(secret_key=settings.secret_key, session_cookie="rapidselector_session", max_age=12*3600, same_site="strict", https_only=False)` (the signed timestamp is checked on the server and renewed on every response); `GET /login`, `POST /login` (`hmac.compare_digest`; wrong → `await asyncio.sleep(1)`, re-render with "Wrong password.", status 401), `POST /logout`; dependency `require_session` (no session: htmx request → 200 with `HX-Redirect: /login`, else 303 to `/login`); dependency `require_bearer` for `/api/` (`Authorization: Bearer <password>`, else 401 JSON `{"error": "Wrong or missing password."}`). `/health` and `/metrics` open. `login.html` is `Login.dc.html` exactly, without the note under the button, with the hidden `username` field and `autocomplete="current-password"`.

- [ ] **Step 1: Write the failing tests:** login sets the cookie and redirects to `/`; wrong password waits about 1 s (patched sleep called with 1) and shows "Wrong password."; a cookie older than 12 h is refused (fixed clock / `itsdangerous` timestamp); each request renews it; htmx fragment without a session → `HX-Redirect: /login` (Review Focus 5); `/api/` with cookie but no bearer → 401; bearer works; logout clears; the cookie has `HttpOnly` and `SameSite=Strict`.
- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: login, sessions and API password`.

---

### Task 17: Page shell, styles and assets

**Files:** Create `templates/base.html`, `static/css/configurator.css`, `static/js/configurator.js`, `static/vendor/*` (htmx 2.0.x, Bootstrap 5.3.x CSS+JS bundle, Inter 400/500/600/700 and JetBrains Mono 400/500 as woff2 with their OFL licences), `static/favicon.svg`, `static/favicon-180.png`, `app/web/filters.py`, `tests/test_shell.py`.

**Interfaces — Produces:**
- `base.html`: top bar exactly as `Main.dc.html` (mark, "rapid-selector" / "configurator", tabs **Configuration**, **Insights**, **Docs**, **Log out**), banner slot, the toast markup from velo-supervisor's `base.html` (`#messageToast`, `#toastTitle`, `#toastMessage`, `#toastProgressBar`) restyled with our tokens, footer `Built from <commit> · LiteLLM <version or "unknown">`.
- `configurator.css`: the tokens as CSS variables on `:root` and the mockups' classes (`.help`, `.lbl`, `.btn`, `.btn.pri`, `.mono`, `.field`, `.badge`, `.row`, card, tile, switch 36 × 20 px) with their exact values.
- `configurator.js`: `showToast(message, kind)` copied from velo-supervisor's `main.js` (6 s, progress bar), listening for htmx's `HX-Trigger` event `toast` (`{"toast": {"message": …, "kind": "success"|"warning"|"error"}}`); copy buttons.
- Filters: `ago(dt, now)` → "just now", "4 min ago", "2 h ago", "today 06:00", "yesterday 06:00", "2026-12-04 06:00"; `utc(dt)` → "2026-12-06 19:04:05 UTC" for `title=`; `money`, `budget`, `per_million`.
- Favicon from `Favicon.dc.html` (16 px variant without the plus, heavier strokes).

- [ ] **Step 1: Write the failing tests:** the page references only `/static/` URLs (no `http` in any `src`/`href` of the rendered HTML); `ago` cases above; footer shows the commit; vendored files exist with their versions in the names.
- [ ] **Steps 2–5:** FAIL; implement (download the vendored files once, record their versions and URLs in `static/vendor/README.md`); PASS; commit `configurator: page shell, styles, assets`.

---

### Task 18: The Configuration page

**Files:** Create `templates/configuration.html`, `templates/partials/{tiles,warnings,grid,clients,models,budgets,settings,rules,banners}.html`, `app/web/pages.py` (`GET /`), `tests/test_configuration_page.py`.

Rebuild `Main.dc.html` section by section in Jinja with live data, in this order: banners ("Not applied yet: review the configuration, then Apply" with **Apply**; "Restart needed" with `./rapidselector.sh restart gateway` and **Copy command**; "Gateway unreachable"), four tiles, warnings ("No warnings" with the green check and its line, or rows with actions), **Who can call what** (rows: virtual models with the Virtual badge, then model@host; columns grouped by team, the team's own column first and shaded, then its clients) with the **Clients** sub-section (**Edit**, **Delete** or "Built in"), **Models** (Virtual badge, model and endpoint, max tokens, three prices per million, ZDR badge, **Change model** or **Remove**, **Test** per row, **Add model** and **Test all virtual models** in the header), **Budgets** (given out, in grey, "Limits only, not spending") and **Settings** side by side (green host badges, metrics switch), **Rules** (13 numbered tiles, two columns, lock icon, "Fixed"), footer. Tiles say "Not set up" without a management key and "Not available" for an unreadable figure. Each section is its own partial with an id, so htmx can swap one after a change.

- [ ] **Step 1: Write the failing tests** (parse with the standard library's `html.parser` or BeautifulSoup as a dev dependency): the sections appear in order; the grid marks open-webui for exactly its two vmodels and system-tests for every name; "No warnings" when there are none; a drift warning shows **Update price**; "Not set up" without a management key; the 13 rule titles in the spec's order; "Built in" for both built-ins and no **Delete** for them.
- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: Configuration page`.

---

### Task 19: Model dialogs

**Files:** Create `templates/dialogs/{add_model,change_confirm,confirm,smoke}.html`, `app/web/fragments.py` (model routes), `tests/test_model_dialogs.py`.

Routes (HTML fragments, session required): `GET /fragments/models/add` (and `?vmodel=<name>` for Change model), `GET /fragments/models/search?q=`, `GET /fragments/models/endpoints?model_id=`, `POST /fragments/check/model/{field}`, `POST /fragments/models/add`, `POST /fragments/models/change/preview`, `POST /fragments/models/change`, `POST /fragments/models/{name}/remove` (after the confirm dialog), `POST /fragments/models/{name}/update-price`, `GET|POST /fragments/models/{name}/edit`, `POST /fragments/apply`, `GET|POST /fragments/smoke`. Success: swap the changed sections and `HX-Trigger` toast. `Refused` → the problems under their fields (red, alert icon); `Unreachable` → the error banner in the dialog. Layout exactly `AddModel.dc.html`, `ChangeModel.dc.html` and `EditModel.dc.html`; the effort field lists "The model's default" (with the default level in brackets when OpenRouter names it) and then the accepted levels, and for a model that doesn't reason shows "Not used"; **Use as** lists "New model@host name (experiments)", "New virtual model", then each virtual model; with "New virtual model" the Name field shows `vmodel-` fixed in front.

- [ ] **Step 1: Write the failing tests:** search filters by name or provider; endpoints list shows "Host not allowed" disabled; the field check route returns the same message as saving (`check_vmodel_name`); saving a new experiment swaps the Models section and sends a toast; live list down → banner in the dialog; confirm step shows the factors and the title warning; remove asks for confirmation first.
- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: model dialogs`.

---

### Task 20: Client, budget and settings dialogs

**Files:** Create `templates/dialogs/{new_client,client_key,edit_client,edit_budgets}.html`, settings form in `partials/settings.html`, routes in `app/web/fragments.py`, `tests/test_client_dialogs.py`.

Routes: `GET|POST /fragments/clients/new`, `GET|POST /fragments/clients/{name}/edit`, `POST /fragments/clients/{name}/delete`, `POST /fragments/keys/{hash}/delete`, `GET|POST /fragments/budgets`, `POST /fragments/settings`, `POST /fragments/settings/metrics`, `POST /fragments/check/{client|budgets|settings}/{field}`. Layout exactly `NewClient.dc.html` (with "All models" for experiments; the last picked vmodel cannot be unpicked: the server renders it `aria-disabled` and refuses its removal) and `NewClientKey.dc.html` (title "New key created: <name>", **Copy key**, amber "Shown only now", base URL `http://<RAPIDSELECTOR_LAN_ADDRESS>:<GATEWAY_PORT>/v1` when those are set in the environment, else the placeholder, **I've stored it** removes the dialog from the DOM). The key value is in that one response only, with `Cache-Control: no-store`.

- [ ] **Step 1: Write the failing tests:** create shows the key once and a reload of the page does not contain it; budget error text under the field; edit open-webui offers only its two vmodels; delete built-in has no button and the route refuses; settings: allowed host in use refused under the field; metrics switch toggles `/metrics` between 404 and 200.
- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: client, budget and settings dialogs`.

---

### Task 21: Insights and Docs

**Files:** Create `app/services/insights.py`, `templates/{insights,docs}.html`, routes, `tests/test_insights.py`; `git mv docs/model-findings.md config/model-findings.example.md` (the example is today's public findings file; links to it are fixed in Task 25).

**Interfaces — Produces:** `read_findings(config_dir) -> str` (the file, or the example's text with a note "No findings yet; Edit starts from the example."), `write_findings(config_dir, text)` (atomic), `read_facts(path) -> str`. Rendered with markdown-it-py, HTML in the markdown disabled (`html=False`). Insights: two cards, findings with **Edit** (a textarea, **Save**, **Cancel**), facts read-only with a line saying why. Docs: an empty placeholder page ("Documentation comes here.").

- [ ] **Step 1: Write the failing tests:** rendering escapes `<script>`; save writes atomically and shows the new text; facts has no Edit; Docs answers 200 with the placeholder.
- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: Insights and Docs`.

---

### Task 22: The JSON API

**Files:** Create `app/api/routes.py`, `tests/test_api.py`.

One route per page action, calling the same service functions: `GET /api/configuration` (snapshot, warnings, latest runs), `GET /api/live/models`, `GET /api/live/models/{id}/endpoints`, `POST /api/models` (add), `POST /api/models/{vmodel}/change/preview`, `POST /api/models/{vmodel}/change`, `PATCH /api/models/{name}` (max tokens, effort), `DELETE /api/models/{name}`, `POST /api/models/{name}/update-price`, `POST /api/apply`, `POST /api/clients` (returns the key once), `PATCH /api/clients/{name}`, `DELETE /api/clients/{name}`, `DELETE /api/unknown-keys/{hash}`, `PUT /api/budgets`, `PUT /api/settings`, `POST /api/checks/{status|prices|reconcile}/run`, `POST /api/smoke` (body `{"names": [...], "confirm_cost_usd": "<estimate>"}`; refused unless it equals the current estimate, so an agent cannot spend without seeing the price), `GET|PUT /api/insights/findings`. `Refused` → 422 `{"problems": [{"field","message"}]}`; `Unreachable` → 503 `{"error"}`. Bearer only.

- [ ] **Step 1: Write the failing tests:** each route once through `TestClient` with the fakes; a refused change gives the same messages as the page; smoke without the right `confirm_cost_usd` → 422; `/docs` (FastAPI's reference) lists the routes.
- [ ] **Steps 2–5:** FAIL; implement; PASS; commit `configurator: JSON API`.

---

### Task 23: The container and Compose

**Files:** Create `configurator/Dockerfile`, `configurator/.dockerignore`, `tests/configurator.bats`. Modify `docker-compose.yml`, `rapidselector.sh`, `.env.example`, `tests/helpers.bash` (test env gains the three new names), `tests/compose.test.yml` (configurator points at the fake upstream: `CONFIGURATOR_OPENROUTER_URL: http://fake-upstream:8000/api/v1`).

- Dockerfile: `python:3.11.<latest patch>-slim` (exact tag), `pip install --require-hashes -r requirements.txt`, a user-agnostic `/data` (`mkdir /data && chmod 1777 /data`), `ARG RAPIDSELECTOR_COMMIT=unknown` → `ENV`, `CMD uvicorn app.main:app_from_env --factory --host 0.0.0.0 --port 8000` with the log config, `HEALTHCHECK` with Python's `urllib` on `/health`.
- Compose service as Global Constraints, plus `user: "${RAPIDSELECTOR_UID:-1000}:${RAPIDSELECTOR_GID:-1000}"`, `build: {context: ./configurator, args: {RAPIDSELECTOR_COMMIT: "${RAPIDSELECTOR_COMMIT:-unknown}"}}`, mounts `./config:/config`, `./docs/provider-facts.md:/docs/provider-facts.md:ro`, `configdata:/data`, environment `CONFIGURATOR_PASSWORD: ${CONFIGURATOR_PASSWORD:?…}`, `CONFIGURATOR_SECRET_KEY: ${…:?…}`, `LITELLM_MASTER_KEY`, `KEY_OPEN_WEBUI`, `KEY_SYSTEM_TESTS`, `OPENROUTER_MANAGEMENT_KEY: ${OPENROUTER_MANAGEMENT_KEY:-}`, `RAPIDSELECTOR_LAN_ADDRESS`, `GATEWAY_PORT`. Volume `configdata:` added.
- `rapidselector.sh`: export `RAPIDSELECTOR_UID=$(id -u)`, `RAPIDSELECTOR_GID=$(id -g)`, `RAPIDSELECTOR_COMMIT=$(git -C "$RAPIDSELECTOR_ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)` for every command. Nothing else changes before the switch.
- `.env.example`: `CONFIGURATOR_PORT=4020`, `CONFIGURATOR_PASSWORD=`, `CONFIGURATOR_SECRET_KEY=` with a comment each (the secret key: `openssl rand -hex 32`).
- `tests/configurator.bats` (level 1, cloud sandbox only): the image builds; the stack starts with the configurator healthy; log in; first start shows "Not applied yet"; Apply writes `config/gateway.yaml` (owned by the test UID) and LiteLLM gets the teams and keys; change a model, restart the gateway, `/model/info` shows the new model (confirms the atomic rename and the single-file mount); a call that sends its own `reasoning_effort` reaches the fake upstream with the client's value or the configured one (record which in `docs/provider-facts.md`, and correct the help text if a client cannot override); create a client through the API, its key calls its vmodel (200) and is refused another (4xx); a budget that does not fit is refused; `docker compose exec -T configurator python -m app.storage.backup > copy.sqlite` gives a readable copy; no secret in `docker compose logs configurator`.

- [ ] **Step 1:** Write `tests/configurator.bats`. **Step 2:** It cannot run here (no Docker): run `cd configurator && pytest` (still green) and `docker compose config` is not available either, so check the YAML with `python -c "import yaml; yaml.safe_load(open('docker-compose.yml'))"`. **Step 3:** Implement. **Step 4:** Level 1 in the cloud sandbox: `tests/run.sh` (all files, so the existing tests prove the new service and the new required names break nothing) → all pass. Report it as not verified until that run is green. **Step 5:** Commit `configurator: container, Compose service, level 1 tests`.

---

### Task 24: Side-by-side review against the mockups

**Files:** none new, unless differences are found.

- [ ] **Step 1:** Run the app locally (`uvicorn app.main:app_from_env --factory` with test settings and the fakes behind a small `tests/devserver.py` that serves the fake APIs), and render the mockups through the owner's canvas (https://claude.ai/artifact/JTLZyDFqGDKWaVuQzFTwn7).
- [ ] **Step 2:** Compare each board with its page or dialog at 1440 px wide: layout, order, colours, type, spacing, radii, badges, icons, wording. Screenshots of the local app need a browser: use a headless Chromium if one is installed; ask the owner before using their Chrome.
- [ ] **Step 3:** List every difference; fix each in the templates or CSS (spec changes made after the mockups stay, in the same style).
- [ ] **Step 4:** `pytest` → PASS. Commit `configurator: match the mockups`.

---

### Task 25: Documentation and the host procedure

**Files:** Create `docs/test-procedures/configurator-first-setup.md`. Modify `README.md`, `config/README.md`, `docs/requirements.md`, `docs/user-guide.md`, `docs/roadmap.md`, `docs/decisions.md`, `config/gateway.example.yaml` (header comment: the configurator reads it at first start; check-prices mentions go after the switch), `CLAUDE.md`. Fix every link to `docs/model-findings.md` (moved in Task 21); the procedure has the owner copy the example to `config/model-findings.md`.

- [ ] **Step 1: CLAUDE.md.** Show the owner the new principle-5 sentence, the architecture table row, the principle-2 change and the repo structure line first; write them only after their OK.
- [ ] **Step 2:** README: the configurator in the addresses and ports table (4020), first setup (the three new `.env` names; `CONFIGURATOR_PASSWORD` is where the login password is set), backups (the one backup command, and that `config/` stays backed up), "For developers" (`cd configurator && uv venv -p 3.11 .venv && uv pip install -r requirements-dev.txt && pytest`, or with pip). The read-only management key: how to create one, from Task 0's findings.
- [ ] **Step 3:** The procedure, in the owner's step style (one step at a time, what they see, what it costs; secrets only through `./rapidselector.sh run-script bash -c '…'`; short lines): add the `.env` names, `./rapidselector.sh update`, log in, review, copy the current `config/gateway.yaml` aside (Apply replaces it), **Apply**, restart the gateway, create a test client and call with its key through a committed script, smoke test from the page (under $0.01), the metrics switch, the backup command.
- [ ] **Step 4:** requirements, user guide, roadmap ("Now"), decisions (the configurator decision, dated 2026-12-06; the core is now four services).
- [ ] **Step 5:** Commit `docs: the configurator`.
- [ ] **Step 6: Whole-branch review.** `superpowers:requesting-code-review` with one fresh reviewer on the most capable model, against the spec and this plan; fix what it finds (test first), `pytest` green, level 1 green. Only then tell the owner the branch is ready for their procedure.

---

### Task 26: After the owner's switch (separate change)

Only once the owner reports their switch done and verified, including the Grafana check (spec, "The switch in the owner's home").

**Files:** Delete `scripts/{check-prices,copy-config,setup-keys,status,reconcile,smoke-test,write-metrics}.sh`, `scripts/jq/`, `config/home.example.env`, the bats files of those scripts, `docs/superpowers/specs/2026-12-05-home-app-keys-design.md`, `docs/superpowers/plans/2026-12-05-home-app-keys.md`, `docs/test-procedures/home-app-keys.md`. Modify `scripts/lib.sh` (keep only loading settings and secrets), `rapidselector.sh` (no `config/home.env`; `restart gateway` without the rules check), `.env.example` (remove `KEY_NODE_RED`, `KEY_OPENCODE`, `KEY_SYSTEM_SCRIPTS`, `OPENROUTER_INFERENCE_KEY_NAME`, `OPENROUTER_MANAGEMENT_KEY_EXPIRES_AT`), `scripts/README.md`, and the docs still naming the scripts.

- [ ] **Step 1:** `grep -rn 'check-prices\|setup-keys\|status.sh\|reconcile.sh\|smoke-test\|home.env' --exclude-dir=.git .` lists every remaining mention; fix each.
- [ ] **Step 2:** `pytest` in `configurator/` passes; level 1 (`tests/run.sh`) passes in the cloud sandbox.
- [ ] **Step 3:** Commit `chore: remove what the configurator replaced`. Then delete this plan and the spec with its mockups folder, as `CLAUDE.md` says for merged and verified work.

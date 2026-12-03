# Switch the coding key to opencode

**Done on 2026-12-03** (`docs/decisions.md`, "Tested in practice"). Kept as a record, not to be run again.

Run this once, on the day the pull request that renames `key-thinkrail` to `key-opencode` is merged. It replaces ThinkRail's key with a new one for opencode, with the same budget and limits (`docs/decisions.md`, 2026-12-02). Claude walks you through it one step at a time: you run a step, report what you see, and only then go on.

**Cost:** nothing for steps 1 to 5 (no model call). Step 6 is your own first opencode session. **Stop rule:** if a step's output differs from "You should see", stop before the next step.

**Steps 1 to 4 in one sitting,** about 20 minutes. ThinkRail stops working at step 1. From step 2 until step 3 is done, every `./rapidselector.sh` command stops with `missing value for KEY_OPENCODE`, which is expected. The containers keep running, because none of them reads this key. If the hourly `write-metrics.sh` run falls in that window, it keeps the old figures, and a stale-figures alert is possible but harmless.

**Secrets:** by name only. Never paste a value into the conversation; the new value is made on the host and goes straight into secrets-service or `.env`.

Commands run on the host, in the clone (`cd ~/code/rapid-selector`).

## 1. Delete the old key

Open LiteLLM's admin UI (`http://<host>:<GATEWAY_PORT>/ui`), go to **Virtual Keys**, and delete `key-thinkrail`.

**You should see:** the list without `key-thinkrail`, and `key-open-webui`, `key-node-red`, `key-system-tests` and `key-system-scripts` still there.

**Why first:** `setup-keys.sh` finds a key by its value, so in step 4 the new value makes a new key. The old one would otherwise keep working (finding 30).

## 2. Merge, pull, and rename three settings

Merge the pull request on GitHub. Then, on the host:

```bash
git pull
```

Then rename the three settings in your own `config/home.env` (git does not hold it). This is one line:

```bash
sed -i -e 's/^BUDGET_KEY_THINKRAIL=/BUDGET_KEY_OPENCODE=/' -e 's/^THINKRAIL_/OPENCODE_/' config/home.env
```

Then:

```bash
grep -cE '^(BUDGET_KEY_OPENCODE|OPENCODE_RPM|OPENCODE_TPM)=' config/home.env
```

**You should see:** `3`. The values are unchanged. The comments above them still say ThinkRail; edit them if you like.

## 3. The new key value

**With secrets-service:** its UI never shows a stored value, and a write replaces the whole secret. Claude gives the commands one at a time, from the `rapidselector` entry of secrets-service's runbook. Read the secret `rapidselector` into a private file, add `KEY_OPENCODE` as `sk-$(openssl rand -hex 24)`, and remove `KEY_THINKRAIL`. Check that every other field is unchanged (`LITELLM_SALT_KEY` must never change), then write it back, read it back and compare, and delete the files. Only names and lengths are printed, never a value.

**With `.env`:** rename the line `KEY_THINKRAIL=` to `KEY_OPENCODE=` with a new value:

```bash
sed -i "s/^KEY_THINKRAIL=.*/KEY_OPENCODE=sk-$(openssl rand -hex 24)/" .env
```

Then, either way:

```bash
./rapidselector.sh run-script true && echo secrets ok
```

**You should see:** `secrets ok`.

## 4. Make the new key

```bash
./rapidselector.sh run-script scripts/setup-keys.sh
```

**You should see:** the table of teams and keys. It has a row `key-opencode` with team `team-production`, your `BUDGET_KEY_OPENCODE`, `30d`, `1` name, and your `OPENCODE_RPM` and `OPENCODE_TPM`. The other rows are as before, and there is no `key-thinkrail`. In the admin UI, **Virtual Keys** shows `key-opencode` with $0 spent.

## 5. Give opencode its key

Read `KEY_OPENCODE` straight into opencode's settings, never into a conversation. With secrets-service, use its runbook's "Reading one value for a client", with the field `KEY_OPENCODE`. Setting up opencode itself is done in your own repository's session.

**Cost:** nothing.

## 6. The first opencode session

Use opencode as you normally would. Afterwards, open LiteLLM's **Logs** page and filter on key `key-opencode`.

**You should see:** every call on `vmodel-coding`, each with a cost above $0. Report any call you did not start yourself (a title or a summary, for example), and roughly what the session cost. Claude records the result in `docs/provider-facts.md` (opencode) and `docs/decisions.md`, "Tested in practice".

**Cost:** your own session.

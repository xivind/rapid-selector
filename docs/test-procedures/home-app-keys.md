# Add your first own app's key

Run this once, after the pull request that adds a home's own app keys is merged (`docs/decisions.md`, 2026-12-05). It gives an app of yours its own key, here les-causeurs as the example, and brings the budgets in `config/home.env` in line with the rule the rules check now enforces. Claude walks you through it one step at a time: you run a step, report what you see, and only then go on.

**Cost:** nothing for steps 1 to 5 (no model call). Step 6 is two tiny calls: a fraction of a cent, and the second is refused before it reaches a model. **Stop rule:** if a step's output differs from "You should see", stop before the next step.

**Secrets:** by name only. Never paste a value into the conversation; the new value is made on the host and goes straight into `.env` or secrets-service.

**The rule your budgets must meet** (`docs/user-guide.md`, "Change a budget"): each team's key budgets add up to no more than the team's budget (in `team-production` Open WebUI's, Node-RED's, opencode's and every app's; in `team-experiments` the system tests'), and the two team budgets to no more than the global budget (`max_budget` in `config/gateway.yaml`). The figures below are the example's; use your own.

Commands run on the host, in the clone (`cd ~/code/rapid-selector`). For another app, replace `les-causeurs` with its name and `LES_CAUSEURS` with the same in upper case, `-` as `_`.

## 1. Merge and pull

Merge the pull request on GitHub. Then, on the host:

```bash
git pull
```

**You should see:** the update, with `config/notes.example.md` and `docs/test-procedures/home-app-keys.md` among the files.

## 2. The app and the budgets in `config/home.env`

Edit your own `config/home.env` (git does not hold it):

```bash
nano config/home.env
```

Add these five lines, or copy them from the commented example in `config/home.example.env` and remove the `# `. Set the budget to your figure:

```
APP_KEYS=les-causeurs
APP_LES_CAUSEURS_BUDGET=1
APP_LES_CAUSEURS_MODELS=vmodel-simple-agent vmodel-advanced-agent vmodel-simple-chat vmodel-advanced-chat vmodel-coding
APP_LES_CAUSEURS_RPM=120
APP_LES_CAUSEURS_TPM=1000000
```

Then make the budgets meet the rule above: lower other keys in `team-production`, or raise `BUDGET_TEAM_PRODUCTION` within the global budget. Save and exit with `Ctrl+O`, `Enter`, `Ctrl+X`.

## 3. The app's secret

**With secrets-service:** its UI never shows a stored value, and a write replaces the whole secret. Claude gives the commands one at a time, from the `rapidselector` entry of secrets-service's runbook. Read the secret `rapidselector` into a private file, add `KEY_LES_CAUSEURS` as `sk-$(openssl rand -hex 24)`, and check that every other field is unchanged (`LITELLM_SALT_KEY` must never change). Then write it back, read it back and compare, and delete the files. Only names and lengths are printed, never a value.

**With `.env`:** add the line with a new value. The first command makes sure `.env` ends with a new line, so the new line is not glued to the last one:

```bash
echo >> .env
```

```bash
echo "KEY_LES_CAUSEURS=sk-$(openssl rand -hex 24)" >> .env
```

Then, either way (`run-script` reads the key of each app listed in `APP_KEYS`, which step 2 added):

```bash
./rapidselector.sh run-script bash -c 'echo ${#KEY_LES_CAUSEURS}'
```

**You should see:** `51`.

## 4. The rules check

```bash
./rapidselector.sh run-script scripts/check-prices.sh --rules-only
```

**You should see:** `rules ok: <n> entries`, and no `FAIL` line. A line such as `FAIL home.env: team-production's key budgets add up to 7, above its budget 6` means step 2's budgets do not meet the rule yet: fix them and run it again.

## 5. Make the key

```bash
./rapidselector.sh run-script scripts/setup-keys.sh
```

**You should see:** the table of teams and keys, with the new budgets, and a row `key-les-causeurs` with team `team-production`, your `APP_LES_CAUSEURS_BUDGET`, `30d`, `5` names, `120` and `1000000`. No `unknown key` line. In LiteLLM's admin UI, **Virtual Keys** shows `key-les-causeurs` with $0 spent.

## 6. One call allowed, one refused

The first call, with the app's key, on the cheapest vmodel in its list. It prints the HTTP status and the recorded cost, never the key:

```bash
./rapidselector.sh run-script bash -c 'printf "Authorization: Bearer %s\n" "$KEY_LES_CAUSEURS" | curl -s -H @- -H "Content-Type: application/json" -o /dev/null -w "%{http_code} cost %header{x-litellm-response-cost}\n" -d "{\"model\": \"vmodel-simple-agent\", \"max_tokens\": 16, \"messages\": [{\"role\": \"user\", \"content\": \"hi\"}]}" "http://$RAPIDSELECTOR_LAN_ADDRESS:$GATEWAY_PORT/v1/chat/completions"' | sed -E "s/sk-[A-Za-z0-9_-]+/sk-REDACTED/g"
```

**You should see:** `200 cost ` and a number above zero (a fraction of a cent).

The second, on a name not in the app's list: an experiment name from your `config/gateway.yaml`. Replace `<name>` with it:

```bash
./rapidselector.sh run-script bash -c 'printf "Authorization: Bearer %s\n" "$KEY_LES_CAUSEURS" | curl -s -H @- -H "Content-Type: application/json" -o /dev/null -w "%{http_code} cost %header{x-litellm-response-cost}\n" -d "{\"model\": \"<name>\", \"max_tokens\": 16, \"messages\": [{\"role\": \"user\", \"content\": \"hi\"}]}" "http://$RAPIDSELECTOR_LAN_ADDRESS:$GATEWAY_PORT/v1/chat/completions"' | sed -E "s/sk-[A-Za-z0-9_-]+/sk-REDACTED/g"
```

**You should see:** `401 cost ` or `403 cost ` with no number: refused by the gateway, nothing spent.

## 7. Alerts (with the metrics integration only)

If your home has key-budget alerts, check that they cover `key-les-causeurs`: in Grafana, the key-budget panel or alert rule lists it once it has spent (after step 6).

**You should see:** `key-les-causeurs` among the keys. Skip this step without the metrics integration.

## 8. Your notes, and the app's key

Copy the notes example, if you have no notes yet, and write what you did:

```bash
cp -n config/notes.example.md config/notes.md
```

In `config/notes.md`: the new budgets and why, with the date; the app, its key, budget and limits, and what it was promised (its utility calls on `vmodel-simple-agent`, the cheapest its key may call; its cap on tokens and calls per run, and its input bound; no personal or work data). Then give the app its key straight from `.env` or secrets-service, in the app's own setup, never through a conversation.

**Results** of use to any home (a different result, a new kind of test) go to `docs/decisions.md`, "Tested in practice".

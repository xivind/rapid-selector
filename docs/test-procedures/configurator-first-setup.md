# The configurator's first setup

Run this once on the host, after the change that adds the configurator is merged (`docs/decisions.md`, 2026-12-06). It starts the configurator, has it write `config/gateway.yaml` and set up LiteLLM's teams and keys, and shows that a client it makes can call only its own models. In a home that already runs, it is also the core of the switch: the home's own checklist adds the rest (its clients, Prometheus, backups). Claude walks you through it one step at a time: you run a step, report what you see, and only then go on.

**Cost:** nothing until step 9. Step 9 is two tiny calls, a fraction of a cent, and the second is refused before it reaches a model. Step 10, the smoke test, is under $0.01. **Stop rule:** if a step's output differs from "You should see", stop before the next step.

**Secrets:** by name only. Never paste a value into a conversation. New values are made on the host and go straight into `.env` or secrets-service.

Commands run on the host, in the clone (`cd ~/code/rapid-selector`). `<host>` is the host's name or LAN address.

## 1. Pull

```bash
git pull
```

**You should see:** the new files listed, among them `configurator/` and this procedure.

From now until step 2 is done, every `./rapidselector.sh` command stops with exit 3, naming `CONFIGURATOR_PASSWORD`: the running containers are not touched, so chat and your clients keep working. Do steps 2 to 4 in one go, and run no `up` or `update` before step 4: from step 2 on, that would start the configurator with whatever management key is set, and step 3 makes sure it is a read-only one.

## 2. The two new secrets

The configurator needs two new secrets: `CONFIGURATOR_PASSWORD`, the password you log in with, and `CONFIGURATOR_SECRET_KEY`, which signs the login cookie (changing it later logs everyone out). `./rapidselector.sh` refuses to start without them.

**With `.env`:** first check that neither line is there yet:

```bash
grep -c '^CONFIGURATOR_' .env
```

If it prints `0`, add both. The first command makes sure `.env` ends with a new line:

```bash
echo >> .env
```

```bash
echo "CONFIGURATOR_PASSWORD=$(openssl rand -hex 16)" >> .env
```

```bash
echo "CONFIGURATOR_SECRET_KEY=$(openssl rand -hex 32)" >> .env
```

If it printed `2`, the lines are there: fill the empty ones with `nano .env`, with values made the same way.

**With secrets-service:** its UI never shows a stored value, and a write replaces the whole secret. Claude gives the commands one at a time, from the `rapidselector` entry of secrets-service's runbook. Read the secret `rapidselector` into a private file, add `CONFIGURATOR_PASSWORD` as `$(openssl rand -hex 16)` and `CONFIGURATOR_SECRET_KEY` as `$(openssl rand -hex 32)`, and check that every other field is unchanged (`LITELLM_SALT_KEY` must never change). Then write it back, read it back and compare, and delete the files. Only names and lengths are printed, never a value.

Then, either way:

```bash
./rapidselector.sh run-script bash -c 'echo ${#CONFIGURATOR_PASSWORD} ${#CONFIGURATOR_SECRET_KEY}'
```

**You should see:** `32 64`.

## 3. The management key (optional)

Skip this step if your home has no management key: everything works without it, but the configurator cannot show the balance or compare spend with OpenRouter's.

The configurator holds the management key while it runs, so the key must be **read-only**. OpenRouter's API does not say what a key may do, so the configurator cannot check this: you make sure of it here. In OpenRouter's dashboard, under **Management API Keys**, create a key named `rapidselector-configurator` with the scope **Organization** (a workspace key cannot read the balance) and the access level **Read only**, with an expiry of one year. It is shown only once.

Put it in place of the old one: in `.env` after `OPENROUTER_MANAGEMENT_KEY=` (`nano .env`), or in secrets-service the same way as step 2. Then, either way:

```bash
./rapidselector.sh run-script bash -c 'echo ${#OPENROUTER_MANAGEMENT_KEY}'
```

**You should see:** about `70`. Delete the old management key in the dashboard only after step 7, once the configurator reads the new one.

## 4. Build and start

The first build takes a few minutes on the Pi:

```bash
./rapidselector.sh update
```

```bash
./rapidselector.sh ps
```

**You should see:** four containers, `rapidselector-gateway`, `-db`, `-chat` and `-configurator`, all `healthy` (the configurator needs about half a minute). The others keep running: the configurator changes nothing until step 7.

## 5. Log in

Open `http://<host>:4020` (or your `CONFIGURATOR_PORT`). The password is the value of `CONFIGURATOR_PASSWORD`. With `.env`, this shows it on your screen only:

```bash
grep '^CONFIGURATOR_PASSWORD=' .env | cut -d= -f2
```

Let the browser's password manager save it. With secrets-service, read it from there the way your home reads a secret.

**You should see:** the Configuration page with an amber banner, "Not applied yet: review the configuration, then Apply", and in the footer "Built from" with the commit `git log --oneline -1` shows.

## 6. Review, and keep the old file

At its first start the configurator filled its database from `config/gateway.example.yaml`: the example's models, budgets and settings. Nothing is applied yet, so change what you want first, in the page:

- **Settings** (**Edit settings**): the allowed hosts must match the allowed providers in your OpenRouter account.
- **Budgets** (**Edit budgets**): the global and team budgets. The global budget must stay below the inference key's monthly limit in OpenRouter.
- **Models:** **Change model** on a virtual model, **Add model** for a model@host name, **Remove** for one you don't want.
- **In a home that already runs:** set the same models, prices, budgets and allowed hosts as `config/gateway.yaml` and `config/home.env` held under the older scripts, so Apply changes nothing your clients notice.
- **Warnings:** a price that changed on a host since the example was written shows as "Price changed on a host": **Update price**.

**Your model findings** are shown under **Insights**, from `config/model-findings.md`. In a home that kept them in `docs/model-findings.md`, that file is gone from the repository, which now holds only a general example; copy your findings back from git history. First check that the file is not there yet:

```bash
ls config/model-findings.md
```

**You should see:** `No such file or directory`. Then copy them:

```bash
git show 0ee1781:docs/model-findings.md > config/model-findings.md
```

A home without findings of its own skips both: **Edit** under **Insights** starts from the example.

Apply replaces `config/gateway.yaml`, so keep a copy of the one there now. It stays in `config/`, ignored by git and backed up with it:

```bash
cp config/gateway.yaml config/gateway.before-configurator.yaml
```

**You should see:** the page as you want it, and no warning but the ones you expect (without the management key, none about it: its tile says "Not set up").

## 7. Apply

Press **Apply** in the banner.

**You should see:** a toast, and the amber banner replaced by "Restart needed" with the command `./rapidselector.sh restart gateway`. Then check that the file is the configurator's and still yours:

```bash
head -n 1 config/gateway.yaml
```

```bash
ls -l config/gateway.yaml
```

**You should see:** `# Generated by rapidselector-configurator from its database. Do not edit: change the`, and the file owned by your user.

In a home that already runs, the keys the scripts made for Node-RED, opencode and your apps now show as "Unknown key in the gateway". They keep working until you delete them: do that only once each client has its new key (the home's own checklist). A client you create with an old key's name (`opencode` beside the old `key-opencode`) may be refused if LiteLLM wants key names to be unique: then delete the old key first, which stops that client until it has its new key, or give the new client another name.

## 8. Restart the gateway

```bash
./rapidselector.sh restart gateway
```

```bash
./rapidselector.sh ps
```

**You should see:** `rules: config/gateway.yaml was written by the configurator, which checked its rules`, then the restart; after a few seconds the gateway `healthy`. In the page, press **Run now** on the Status check tile: the "Restart needed" banner goes away. Open WebUI still answers a chat message (that costs a fraction of a cent).

## 9. A client and its key

In the page, **New client**: name `procedure-test`, team **Production**, only `vmodel-simple-agent`, budget `0.10`, `10` requests and `10000` tokens a minute. **Create client**.

**You should see:** "New key created: key-procedure-test" with **Copy key**. Press **Copy key**, then run this and paste the key when it asks (nothing shows while you paste):

```bash
./rapidselector.sh run-script scripts/try-key.sh vmodel-simple-agent vmodel-advanced-chat
```

**You should see:** `vmodel-simple-agent: HTTP 200, cost` and a number above zero, then `vmodel-advanced-chat: HTTP 401, cost none` (or `403`): the key calls only its own model. Then press **I've stored it**, and **Delete** on the client's row, with its confirm dialog.

## 10. The smoke test

In the page, **Test all virtual models** on the Models card.

**You should see:** a dialog with the five virtual models and "Costs about $0.01" (rounded up to the cent; the calls cost less). Confirm: each virtual model with status `200`, a recorded cost above zero and **Passed**, and the probes **Refused**.

## 11. The metrics endpoint

First check it is off:

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://<host>:4020/metrics
```

**You should see:** `404`. In the page, switch on **Metrics endpoint** under Settings, then:

```bash
curl -s http://<host>:4020/metrics | grep -c '^rapidselector_'
```

**You should see:** a number above zero: the figures of the last checks. Without the management key, only `rapidselector_status_warnings`, `rapidselector_price_mismatch` (a line per model name) and the run times are there. Switch it off again unless your home scrapes it; pointing Prometheus at it belongs to your home's own repository.

## 12. A backup of the configurator's database

The database holds the models, clients, budgets and settings. A backup is a consistent copy read through the container:

```bash
./rapidselector.sh exec -T configurator python -m app.storage.backup > "configurator-$(date +%F).sqlite"
```

```bash
ls -l configurator-*.sqlite
```

**You should see:** a file above zero bytes. It holds no secret. `config/` is backed up as before (README, "Backups").

## Afterwards

**Results** of use to any home (a different result, a new kind of test) go to `docs/decisions.md`, "Tested in practice". Your own (budgets, what you changed in step 6) go to `config/notes.md`.

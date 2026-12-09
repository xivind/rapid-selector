# This home's own notes

An example of `config/notes.md`: copy it there and write your own. `config/notes.md` is ignored by git, like the rest of `config/` (`config/README.md`), and is backed up with it. It holds what is true of this home alone and would mean nothing in another: why a figure is what it is, what an app of yours was promised, what you tested on your own host. What is of use to any home goes to `docs/decisions.md` instead. Date every line, and give the reason.

## Budgets and limits

Each budget or limit in the configurator and in OpenRouter's dashboard that you changed, with the date and why.

- 2026-12-05: client `node-red`'s budget from $1 to $2: a second flow family started calling `vmodel-simple-agent` (example).

## Your clients and what each was promised

Each client of your own: what it does, its key, its budget and limits, and the conditions it agreed to (`docs/requirements.md`, programmatic access).

- 2026-12-05: les-causeurs, `key-les-causeurs`, $1 a month, 120 calls and 1,000,000 tokens a minute; its utility model is `vmodel-simple-agent`, enough for short summaries, and its agents talk on `vmodel-advanced-agent`, which their conversations need; it caps tokens per salon and calls in flight, limits upload size, and sends no personal or work data (example).

## Tested on this host

Results of the test procedures (`docs/test-procedures/`) as run here, with the date.

- 2026-12-05: the first call with `key-les-causeurs` on `vmodel-simple-agent` answered, at a cost above zero, and a call on a vmodel outside its list was refused (example).

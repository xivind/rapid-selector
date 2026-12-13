# The configurator's grid: virtual models available to production keys

Approved by the owner, 2026-12-13. A small change: this is the short design.

## Why

The "Who can call what" card on the configurator's Configuration tab is one table with a column per client. Every new key adds a column, so it gets cramped as keys are added. Most of its cells cannot vary: production keys can only call virtual models, so their model@host cells are always "–", and experiments keys can call every model, so their cells are always ticks. Only the production clients' virtual model cells carry information.

## Goals

- The grid shows only what varies: which virtual models each production key may call.
- Room for more production keys side by side; virtual models, which will outnumber production keys, run down the side.

## Non-goals

- No change to what a client may call, to the New client or Edit dialogs, or to the Clients list's contents.
- No change to the Models table further down the page, which lists every model.

## Anti-goals

- Losing the team rule from the page: it must still say what production and experiments keys may call.
- A heading that misdescribes what sits under it (New client and the list also cover experiments clients).

## Approaches considered

1. **One table per team, clients as columns.** Removes the cells that cannot vary, but the experiments table is all ticks and production keys still widen it.
2. **One table per team, clients as rows.** Grows downwards with keys, but virtual models would become columns, and they will outnumber keys.
3. **Production keys only, virtual models as rows (chosen, the owner's proposal).** Drop the team columns, every experiments client (system-tests is one) and the model@host rows. Keeps virtual models down the side, where they grow, and gives the room across to production keys.

## Design

Files: `configurator/templates/partials/grid.html`, `_grid` in `configurator/app/web/view.py`, `test_grid` in `configurator/tests/test_configuration_page.py`, `docs/user-guide.md`.

- **Card title:** "Clients" (was "Who can call what"). The **New client** button stays where it is, beside the title.
- **Help line under the card title**, the owner's wording: "Production keys call one or more virtual models only; experiments keys call every model." It replaces "Teams set the outer limit: …".
- **The grid**, under its own subheading "Virtual models available to production keys":
  - Columns: production clients only, in today's order, each with its name and subtitle as today. No Team production or Team experiments column, no experiments clients.
  - Rows: virtual models only, in today's order (`shown_order`). The "Virtual models" label row and the whole model@host part go.
  - Cells: a tick where the client may call the virtual model, "–" where not, as today, with the same `data-cell` and `data-on` attributes.
  - open-webui is a built-in production client and cannot be deleted, so there is always at least one column: no empty state is needed.
  - Sideways scrolling stays as the fallback for many keys.
- **The Clients list:** its heading becomes "All clients", so it does not repeat the card's title. Contents unchanged.
- **Code that becomes dead goes:** the team columns' styling (`team`, `edge`) and the `mrows` list, if nothing else uses them. Touch nothing else.
- **`docs/user-guide.md`, "Add a client":** step 1 says the **New client** button on the "Clients" card; "You should see" says a production client gets a column in the grid "Virtual models available to production keys", and every client a row under "All clients". Check the rest of the docs for "Who can call what" and the grid's old shape.

## Tests and verification

- Test first: change `test_grid` so it expects only the production clients as columns (`open-webui`, `opencode` in its fixture) and only the virtual models as rows, with today's cell values; watch it fail; then change the code. A check that the page shows the three new headings and the new help line.
- The configurator's whole test suite passes, with its 90% coverage floor (README, "For developers").
- Look at the page in a browser through the devserver (`.venv/bin/python -m tests.devserver`, `http://127.0.0.1:8020`, password `test-password-not-real`, no cost), in both the light and the dark theme if the page has both, and at a narrow window width.
- Level 1 (`tests/run.sh`) is skipped for this change, by the owner's decision on 2026-12-13. The change touches only a template, `_grid`, a test and the user guide: nothing in the image build or in how the configurator talks to LiteLLM, and no level 1 test looks at the grid. The configurator's tests and the look in the browser cover what it can break. Say so in the merge commit.

## Left to the builder

The exact markup and spacing of the new subheading, matching the card's existing style.

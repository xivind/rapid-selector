# The configurator's grid: virtual models available to production keys — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The "Who can call what" card becomes "Clients", and its grid shows only production clients (columns) against virtual models (rows).

**Architecture:** `_grid` in `configurator/app/web/view.py` builds the grid's columns and rows; `configurator/templates/partials/grid.html` renders them, plus the Clients list. Only these two, the page tests and `docs/user-guide.md` change.

**Tech Stack:** Python 3.11, FastAPI, Jinja2, htmx; pytest with a 90% coverage floor.

**Spec:** `docs/superpowers/specs/2026-12-13-production-keys-grid-design.md`

## Global Constraints

- Card title: `Clients`. Help line, verbatim: `Production keys call one or more virtual models only; experiments keys call every model.`
- Grid subheading, verbatim: `Virtual models available to production keys`. Clients list heading: `All clients`.
- Columns: production clients only, today's order, name and subtitle as today. Rows: virtual models only, `shown_order`. Cells keep `data-cell="<row>|<col>"` and `data-on`.
- The team columns' styling (`team`, `edge`) and `mrows` go. Nothing else is touched.
- Level 1 (`tests/run.sh`) is skipped, by the owner's decision on 2026-12-13; the merge commit says so.
- Nothing spends money.

## Review Focus

- A production client with no virtual models in its list (not allowed by the rules, but a stale database could hold one): its column shows only "–", and the page still renders. Covered by the same `on` logic; no extra test.
- Many production keys: the grid scrolls sideways and doesn't squash. Checked in the browser at a narrow width.
- An added virtual model (`vmodel-added`): a row in the grid, after the five defaults. Covered by the adjusted order test (Task 1, step 2).
- The grid after a client is created or edited (the `hx-swap-oob` refresh): same template, so same shape. Existing `test_client_dialogs` keeps passing.
- Both themes: the removed `var(--raised)` team shading leaves no odd stripes. Checked in the browser.

---

### Task 1: The grid and the card

**Files:**
- Modify: `configurator/app/web/view.py` (`_grid`)
- Modify: `configurator/templates/partials/grid.html`
- Test: `configurator/tests/test_configuration_page.py`

**Interfaces:**
- Produces: `_grid(s: Snapshot) -> {"cols": [{"id", "name", "sub"}], "vrows": [{"name", "cells": [{"col", "on"}]}]}`, used only by `grid.html`.

- [ ] **Step 1: Change `test_grid`** so it expects:

```python
def test_grid(page, seeded_with_opencode):
    html, p = page()
    vmodels = [n for n in ALL if n.startswith("vmodel-")]
    assert list(dict.fromkeys(c for _, c in p.cells)) == ["open-webui", "opencode"]
    assert {r for r, _ in p.cells} == set(vmodels)
    for name in vmodels:
        assert p.cells[(name, "open-webui")] is (name in ("vmodel-simple-chat", "vmodel-advanced-chat"))
        assert p.cells[(name, "opencode")] is (name == "vmodel-coding")
    for text in ("Clients", "Virtual models available to production keys", "All clients"):
        assert text in p.texts
    assert "Production keys call one or more virtual models only; experiments keys call every model." in html
    assert "Who can call what" not in html and "Team production" not in html and "system-tests" not in p.texts
```

- [ ] **Step 2: Change `test_virtual_models_show_in_the_mockups_order_with_added_ones_after`:** the grid's rows are `MOCKUP_ORDER + ["vmodel-added"]`; the Models section, after the grid, lists those plus `gpt-oss-120b@coreweave`, `kimi-k3@deepinfra` in that order.

- [ ] **Step 3: Run them and watch them fail**

Run: `.venv/bin/pytest tests/test_configuration_page.py -k "grid or mockups_order" -v`
Expected: both FAIL (team columns and model@host rows still present).

- [ ] **Step 4: Change `_grid`:** columns from production clients only (`id`, `name`, `sub` as today); `on` is `m.name in c.models`; rows from `shown_order(s.models)` with `kind == "vmodel"`. No `mrows`, `team`, `edge`.

- [ ] **Step 5: Change `grid.html`:** title `Clients` and the help line; an `h3` subheading `Virtual models available to production keys` in the Clients list's existing `h3` style, above the grid; no team shading or edge borders; no "Virtual models" label row and no model@host part; the list's `h3` reads `All clients`.

- [ ] **Step 6: Run the whole suite**

Run: `.venv/bin/pytest`
Expected: all pass, coverage at or above 90%.

- [ ] **Step 7: Look at it in the browser:** `.venv/bin/python -m tests.devserver`, `http://127.0.0.1:8020`, password `test-password-not-real`; normal and narrow window, light and dark theme. Adjust spacing if the few columns look stretched.

- [ ] **Step 8: Commit**

### Task 2: The user guide

**Files:**
- Modify: `docs/user-guide.md` ("Add a client")

- [ ] **Step 1:** Step 1 reads: **New client** on the "Clients" card. "You should see" reads: a production client's column in the grid "Virtual models available to production keys", and every client's row under "All clients"; the `try-key.sh` part unchanged.
- [ ] **Step 2:** `grep -rn "Who can call what" docs README.md config scripts` finds nothing outside `docs/superpowers/`.
- [ ] **Step 3: Commit**

# Model findings

What we have seen when testing models: quality, hallucinations, tool calling, following instructions, speed and cost, for one model at one host (`model@host`). This is the evidence for choosing vmodels, and for judging which model class is good enough for the owner's tasks (`CLAUDE.md`, purpose).

- **The table** has one row per `model@host` tested, updated when a new entry changes the picture.
- **The sections** below it hold dated entries, newest last. Each says what was tested and how (by hand in Open WebUI, the arena, a coding agent, promptfoo), then what was seen, with numbers where there are any.
- **Elsewhere:** conclusions that change what we use go to `docs/decisions.md`. Facts from docs and APIs (prices, context length, capabilities) go to `docs/provider-facts.md`.
- **Never quote** a prompt or an answer from anything personal (`CLAUDE.md`, principle 4). Describe the kind of task instead.

## Summary

| Model at host | Used as | Good enough for | Not good enough for | Tool calling | Typical cost | Last tested |
|---|---|---|---|---|---|---|
| `deepseek-v4.1-flash@deepinfra` | `vmodel-coding` | Implementing logic and backend from a detailed plan | Unsupervised UI work; keeping to exact instructions over a long run | Works, in ThinkRail and opencode | A 14-task implementation $0.32; a short opencode session under $0.01 | 2026-12-03 |

## deepseek-v4.1-flash@deepinfra

### 2026-11-30: A web app from a spec and a plan, with ThinkRail
- **The test:** ThinkRail on `vmodel-coding` implemented a small web app from a detailed spec and a 14-task plan, both written with a frontier model, then a frontier model reviewed the branch. The whole run cost $0.32, with no rate-limit errors. Most of each call was cached input ($0.0042 instead of $0.14 per million tokens), which cut the cost about tenfold.
- **What held:** the logic and the backend (API calls, quotas, dates, file handling, the job runner), 93 passing tests and correct docs.
- **What did not:** four bugs a user sees at once in the browser, and several smaller ones. Causes, in order of weight: the implementer had no browser, so tests that read HTML text could not catch htmx and CSS faults; gaps and one contradiction in the plan, which it had been told to flag and did not; and drift from explicit instructions over a long run, with exact texts changed, planned tests left out and neither logged, so its own log read better than the result.
- **Conclusion:** `decisions.md`, 2026-11-30, "A cheap model builds from a plan; a strong model plans and reviews".

### 2026-12-03: First opencode sessions
- **The test:** two short sessions in opencode through the gateway, to check the connection.
- **Seen:** it worked as a coding agent; 15 calls for $0.0081 and 3 calls for $0.0020, with about 86% of the longer session's input read from the host's cache (`provider-facts.md`, opencode). Quality was not judged.

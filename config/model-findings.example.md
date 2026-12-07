# Model findings

What we have seen when testing models: quality, hallucinations, tool calling, following instructions, speed and cost, for one model at one host (`model@host`). This is the evidence for choosing vmodels, and for judging which model class is good enough for the owner's tasks (`CLAUDE.md`, purpose).

- **The table** has one row per `model@host` tested, updated when a new entry changes the picture.
- **The sections** below it hold dated entries, newest last. Each says what was tested and how (by hand in Open WebUI, the arena, a coding agent, promptfoo), then what was seen, with numbers where there are any.
- **Elsewhere:** conclusions that change what we use go to `docs/decisions.md`. Facts from docs and APIs (prices, context length, capabilities) go to `docs/provider-facts.md`.
- **Never quote** a prompt or an answer from anything personal (`CLAUDE.md`, principle 4). Describe the kind of task instead.

## Summary

| Model at host | Used as | Good enough for | Not good enough for | Tool calling | Typical cost | Last tested |
|---|---|---|---|---|---|---|
| `example-model@example-host` (an example: replace it) | `vmodel-simple-chat` | Short answers and summaries of public text | Multi-step tasks; anything needing current facts | Not tested | Under $0.001 a chat | YYYY-MM-DD |

## example-model@example-host

### YYYY-MM-DD: A first look in Open WebUI (an example: replace it)
- **The test:** ten short chats by hand in Open WebUI on `vmodel-simple-chat`, kinds of task: summarising a public article, rewording a paragraph, a factual question.
- **Seen:** fast and cheap (ten chats for $0.004); the summaries held, the factual answers twice invented a source.
- **Conclusion:** fine for rewording and summaries, not for facts. Nothing to change in `docs/decisions.md` yet.

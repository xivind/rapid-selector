# The Docs tab, the concept drawings and a docs check: design

Status: approved by the owner, 2026-12-22, the drawings and the two deletions included.

## Why

The configurator's Docs tab says only "Documentation comes here." It should tell a user how rapid-selector works, starting with the idea behind it. The README needs the same picture, and the other Markdown files a check against what runs today.

**Goals:** a newcomer understands the concept in a few minutes; everyday tasks are readable in the page; each text lives in one place, in git.

**Not included:** editing docs in the page, search, support for another broker, local inference.

## Approaches

1. **Render the repository's Markdown in the tab (chosen in the proposal the owner agreed to).** A new `docs/how-it-works.md`, then the existing user guide. One source, reviewed in git, as the Insights tab already does with the provider facts.
2. **Write the page as HTML.** Freer layout, but a second copy of the user guide that would drift.
3. **Only link to GitHub.** Least work, but the tab stays nearly empty and needs the internet.

## What the user sees

The Docs tab has two parts, with a contents list at the top: **How it works** (new) and **User guide** (`docs/user-guide.md`, unchanged in substance).

`docs/how-it-works.md`, short and in plain language:

1. **What this is:** one door to many models, with a hard limit on cost.
2. **The concept:** the drawing without a gateway, then the one with it, each with a short text. OpenRouter is our choice of broker. LiteLLM can use another that it supports, but the configurator reads prices, zero data retention and the balance from OpenRouter, so a change of broker means changing the configurator and principle 1 too.
3. **The parts:** gateway, chat, configurator, database, and their ports.
4. **Key ideas:** virtual models, model@host names, clients and keys, teams.
5. **What happens in a call,** step by step.
6. **How the money is protected:** balance, key limit, our budgets; and that the first two overshoot a little.
7. **Privacy:** what is stored, and what must never be sent.
8. **When something is wrong:** the two ways to stop all spending in one line each, and a link to the warnings table in the user guide.

## The drawings

Two SVG files in `docs/images/`; drafts are in `2026-12-22-docs-tab-mockups/`.

- `without-gateway.svg`: every app holds keys and calls providers directly. Docs tab only.
- `with-gateway.svg`: apps, LiteLLM, OpenRouter, model hosts. Docs tab and README.
- Solid and coloured is what runs today. Dashed and grey is possible later: local models, another model broker, a direct connection to a host.
- The other broker is not named: the box says "Other model broker" (owner, 2026-12-22).
- The last provider box is "Provider n": there may be many more than those shown. No traffic light colours (owner): blue for apps and the gateway, violet for the broker, cyan for the providers.
- On their own dark background, matching the configurator, so they also work on GitHub's light and dark pages. Each has a title and description for screen readers.

## README

Near the top, before "Where to read what": the `with-gateway.svg` drawing and a short text. Draft:

> Apps on the home network never talk to a model provider themselves. They call one gateway, LiteLLM, each with its own key and budget. The gateway sends the call to OpenRouter, a broker, which passes it to the one model host we have chosen for that model. Provider keys stay in one place, and so does the limit on what can be spent.
>
> OpenRouter is our choice; the dashed parts show what the same design leaves room for.

The "Where to read what" table gets a row for how it works.

## Other Markdown files

- Delete `docs/test-procedures/switch-to-vmodels.md` and `switch-to-opencode.md`: finished, and they call scripts that are gone. The two mentions of them as run procedures, and the one in the opencode decision, in `docs/decisions.md` say "in git's history".
- `docs/onboarding.md`: OpenRouter changes are noted in the home's own notes, everywhere in the file.
- `docs/roadmap.md`: the Docs tab moves from "Next" to done.
- `CLAUDE.md`, "Where things live": a row for `docs/how-it-works.md`. No principle changes.
- Check the rest against the code and `docker-compose.yml`; fix what is wrong and list it for the owner. No rewriting of what is right.

## How it is built (my calls)

- Compose mounts `./docs` read-only at `/docs` instead of the single facts file; the facts file keeps its path.
- The existing Markdown renderer is used, with HTML still off, plus heading ids so links within a document work. Links to other files in the repository go to GitHub. No new dependency.
- `docs/images/` is served at `/images`, so the same relative path works on GitHub and in the tab.
- A missing file shows a short message, as the facts do.

## Checks

- Configurator tests, written first: both documents show, internal links have a target, links to other files go to GitHub, images load, a missing file gives the message, the tab needs a login.
- A test that every relative link in the README and `docs/` points to a file that exists.
- The page looked at in a browser, wide and narrow.
- Level 1 in the cloud sandbox before merge, since `docker-compose.yml` changes (or the owner's decision to skip it).
- On the host after merge: `git pull`, `./rapidselector.sh update`, open the tab. No cost.

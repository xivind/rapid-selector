# How rapid-selector works

One door to many language models, with a hard limit on what they can cost.

rapid-selector runs on a small computer at home. Chat, home automation and your own apps all call models through it, and it decides which models they may use, where those models run and how much may be spent. The models themselves run at providers on the internet and are paid for by use, so trying one, small or very large, takes no expensive hardware.

## The concept

Without a gateway, every app deals with the providers itself:

[![Without a gateway: each app holds its own provider keys and calls the providers directly](images/without-gateway.svg)](images/without-gateway.svg)

Each app holds keys that can spend real money, each provider has its own bill, and nobody sees the whole. Changing a model means changing every app that uses it. With a gateway, they all go through one place:

[![With a gateway: apps call LiteLLM, which calls OpenRouter, which passes each call to one model host](images/with-gateway.svg)](images/with-gateway.svg)

- **The gateway,** LiteLLM, is the only one that holds the provider key. Each app gets a key of its own, which works only here, with its own budget and its own list of models.
- **The broker,** OpenRouter, gives access to many model hosts with one account and one prepaid balance.
- **The model hosts** run the models. The same model often runs at several hosts, at different prices.

The solid lines are what runs today. The dashed ones are what the same design leaves room for: models on hardware at home, another broker, or a host called directly.

OpenRouter is our choice, not a given. LiteLLM can use other brokers that it supports, but the configurator reads prices, data retention and the balance from OpenRouter, and the cost limits below rest on it. Changing broker means changing those too.

## The parts

| Part | What it does | Address |
|---|---|---|
| **Gateway** (LiteLLM) | Takes every call, checks the key and the budget, passes the call on and records what it cost | `http://<host>:4000` |
| **Chat** (Open WebUI) | A chat page for people. To the gateway, it is one app among the others | `http://<host>:4010` |
| **Configurator** | This home's models, clients, budgets and settings. It checks every change against fixed rules, and keeps the gateway in step | `http://<host>:4020` |
| **Database** (Postgres) | The gateway's keys, budgets and spend | None: only the other parts can reach it |

The ports are the defaults; a home can choose others. Everything is reachable on the home network only, never from the internet.

## Key ideas

- **Virtual model,** such as `vmodel-simple-chat`: a stable name for a kind of task. Apps call the name, and you decide which model answers. When a better or cheaper model comes along, you change it in one place and no app notices.
- **Model@host name,** such as `gpt-oss-120b@coreweave`: one exact model at one exact host, for testing and comparing.
- **Pinned host:** every name, of both kinds, points to one host, with no fallback to another. If the host is down, the call fails. That is on purpose: a call can never move to a dearer host, or to one that keeps your data.
- **Client:** anything that calls the gateway, such as Open WebUI, Node-RED or an app. Each has one key, a monthly budget and a list of names it may call. Clients you add also get a limit on calls and tokens a minute. Tokens are the pieces of text, about a short word each, that models count and charge by.
- **Team:** a group of clients with a shared budget. **Production** is for daily use and may call virtual models only. **Experiments** is for tests and may call every name.

## What happens in a call

1. An app sends a question to the gateway, with its own key and the name of a virtual model.
2. The gateway checks the key: is it known, may it call this name, and is there budget left for the client, its team and the whole gateway? If not, the call is refused and costs nothing.
3. The gateway removes anything in the request that would change the host or turn on paid extras, and sets a limit on the length of the answer if the app did not.
4. It sends the call to OpenRouter with the provider key, naming the one model and the one host.
5. The host runs the model, and the answer comes back the same way.
6. The gateway records the tokens and the cost on the client, its team and the total.

## How the money is protected

There are three limits, so one failing does not open the door:

1. **The prepaid balance at OpenRouter** is the most that can be lost. Automatic top-up is off, so keep the balance small.
2. **The monthly limit on the gateway's OpenRouter key** is the actual monthly cap. OpenRouter enforces it, whatever our own software does.
3. **Our own budgets in the gateway,** one for everything, one for each team and one for each client, are set below the key's limit, so they normally stop a call before it does. They tell you which client spent what, but they are software of ours and never the only protection.

None of them stops at the exact cent. OpenRouter counts a call when it is done, so calls already under way when a limit is reached are still charged. In our tests, the balance went about $0.19 below zero, and a very small key limit was passed by at least 86 percent when several calls ran at once.

Every price is kept with its model, and a wrong price would make the budgets count wrong. So the configurator compares the prices with OpenRouter's every hour, and warns when one has changed. With an optional second OpenRouter key, which can read the balance and usage but not call models, it also compares each day's recorded spend with what OpenRouter charged.

## Privacy

- **Must never be sent:** anything from work, health data or other personal data, about you or anyone else. Log lines and other automatic input must be checked first. The promises below are no reason to relax this.
- **At the model hosts:** only hosts that promise zero data retention are used, and a call fails rather than go to another. Keep prompt logging off in your OpenRouter account; [the onboarding tour](onboarding.md#o5-privacy-and-providers) shows where.
- **In the gateway:** a record of each call, with the time, client, model, tokens and cost, kept for 90 days unless you change it. Not what was asked or answered.
- **In Open WebUI:** your chats, stored at home until you delete them. They are in its backups too.

## When something is wrong

To stop all spending now, do one of these:

- In OpenRouter's dashboard, disable the key `rapidselector-gateway`.
- On the host, run `docker stop rapidselector-gateway`.

The README has [the details, and how to start again](../README.md#stopping-all-spending-manual-kill-switch).

Warnings show on the Configuration page. What each one means and what to do is in the user guide, under [A warning in the configurator, or a Grafana alert](user-guide.md#a-warning-in-the-configurator-or-a-grafana-alert).

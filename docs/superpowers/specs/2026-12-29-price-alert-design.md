# An alert when a host's price changes

Approved by the owner, 2026-12-29; changed the same day, after review, from one count to a figure per name.

**Why:** the configurator's hourly price check warns on its page only, and the owner does not look there daily. A changed price should reach the owner by email, so they can update it or change model before it costs money.

**Goal:** every mismatch the price check finds, up or down and of any size, fires a Grafana alert at the next check, one alert per name. Adding, changing or removing a name needs no change in Grafana.

**Not included:** a threshold on the size of a change, a new email when a name already mismatched changes again (the daily repeat covers it), and clearing the page's warning (or the alert) sooner after **Update price**: both wait for the next hourly check.

## Approaches

1. **A count of the price check's warnings on `/metrics`:** the same shape as `status_warnings`. First chosen, then dropped: while one mismatch is open, a second sends no email of its own.
2. **A figure per name, with a label (chosen):** each name alerts on its own and the email names it. A new shape for `/metrics`.
3. Only rises above a threshold: quieter, but recorded spend can be slightly wrong unnoticed. Declined by the owner.

## Design

- **`/metrics`** gains, from the latest stored price check:
  - `rapidselector_price_mismatch{model="<name>"}`, for every configured name: 1 if its endpoint or prices no longer match OpenRouter's live list, else 0; endpoints gone or without zero data retention included. Left out when the check could not reach OpenRouter: unknown is not 0.
  - `rapidselector_prices_last_run_timestamp_seconds`: when the price check last ran.
- **Grafana** (the home's own, recorded in its own repository): a rule "Rapid-selector: Price Changed", one alert per `model`, which a short OpenRouter outage (the figure missing) must not clear; and "Cost Figures Stale" also covers the price check.
- **Docs:** README ("Optional: cost figures in Prometheus"), `docs/requirements.md` (`/metrics`), `docs/user-guide.md` if it lists the alerts.

**Constraints:** no model calls, no cost. The configurator is rebuilt on the host by the owner; the gateway and chat are not touched. The Grafana rules are changed only once the new figures are in Prometheus.

**Left to the builder:** help texts, and how the rule survives a missing figure.

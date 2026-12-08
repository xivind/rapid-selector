"""The smoke test, as the former scripts/smoke-test.sh: one real call per name with the system-tests key, then two calls
that must be refused. It costs money, so it runs only when the owner presses Run, never on a timer."""

from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

from app.services.context import CheckContext
from app.services.snapshot import ModelName

PROMPT = "Reply with the word ok."
MAX_TOKENS = 256
INPUT_TOKENS = 50  # a generous count for the prompt and its wrapping


@dataclass(frozen=True)
class SmokeResult:
    rows: list[tuple[str, int, Decimal | None]]  # name, HTTP status, recorded cost
    refusals: list[tuple[str, int, bool]]  # what, HTTP status, refused as it should be
    total: Decimal
    ok: bool
    failures: list[str]


def estimate(names: list[ModelName]) -> Decimal:
    """An upper bound, rounded up to the cent, shown as "under $X" before the owner runs it."""
    cost = sum((INPUT_TOKENS * m.input_price + MAX_TOKENS * m.output_price for m in names), Decimal(0))
    return cost.quantize(Decimal("0.01"), ROUND_CEILING)


async def run_smoke(ctx: CheckContext, names: list[ModelName]) -> SmokeResult:
    key, gw = ctx.settings.key_system_tests, ctx.litellm
    rows, failures, total = [], [], Decimal(0)
    for m in names:
        body = {"max_tokens": MAX_TOKENS, "messages": [{"role": "user", "content": PROMPT}]}
        if m.reasoning and "low" in m.effort_levels:
            body["reasoning_effort"] = "low"
        status, cost = await gw.chat(key, m.name, body)
        rows.append((m.name, status, cost))
        if status != 200:
            failures.append(f"{m.name}: HTTP {status}")
        elif not cost or cost <= 0:  # no cost header means the spend was not recorded
            failures.append(f"{m.name}: recorded cost is zero")
        total += cost or 0

    refusals = []
    hi = [{"role": "user", "content": "hi"}]
    status = await gw.post_status(key, "/v1/chat/completions", {"model": "openai/gpt-4o", "messages": hi})
    refusals.append(("openai/gpt-4o", status, 400 <= status < 500))
    status = await gw.post_status(key, "/openrouter/v1/chat/completions",
                                  {"model": "vmodel-simple-agent", "messages": hi})
    refusals.append(("/openrouter/v1/chat/completions", status, status in (401, 403)))
    failures += [f"{what} was not refused: HTTP {code}" for what, code, ok in refusals if not ok]
    return SmokeResult(rows=rows, refusals=refusals, total=total, ok=not failures, failures=failures)

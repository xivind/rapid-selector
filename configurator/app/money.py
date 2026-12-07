"""USD amounts as Decimal, never float, and how they are shown."""

from decimal import Decimal, InvalidOperation


def usd(value: str | int | Decimal) -> Decimal:
    if isinstance(value, float):
        raise TypeError("money is never a float; pass the text")
    try:
        return Decimal(value) if not isinstance(value, Decimal) else value
    except InvalidOperation as e:
        raise ValueError(f"not an amount: {value!r}") from e


def _fixed(d: Decimal, places: int) -> str:
    return f"{d:.{places}f}"


def format_money(d: Decimal | None) -> str:
    """$19.30; below a cent 4 decimals; below a hundredth of a cent 2 significant digits; -$0.19; None is -."""
    if d is None:
        return "-"
    sign = "-$" if d < 0 else "$"
    a = abs(d)
    if a != 0 and a < Decimal("0.0001"):
        return sign + format(a.quantize(Decimal(1).scaleb(a.adjusted() - 1)).normalize(), "f")
    if a != 0 and a < Decimal("0.01"):
        return sign + _fixed(a, 4)
    return sign + _fixed(a, 2)


def format_budget(d: Decimal) -> str:
    """$6 for whole dollars, else $2.50."""
    return f"${d:.0f}" if d == d.to_integral_value() else f"${d:.2f}"


def per_million(price: Decimal) -> Decimal:
    """A per-token price as USD per million tokens."""
    return (price * 1_000_000).normalize()


def format_price(price: Decimal) -> str:
    """A per-token price as the page shows it: USD per million tokens, every digit kept, at least 2 decimals."""
    text = format(per_million(price), "f")
    whole, _, cents = text.partition(".")
    return f"${whole}.{cents.ljust(2, '0')}"

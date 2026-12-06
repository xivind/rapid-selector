"""Template filters: times as the page shows them, and money."""

from datetime import datetime, timedelta

from app.money import format_budget, format_money, format_price


def ago(then: datetime | None, now: datetime) -> str:
    """'just now', '4 min ago', '2 h ago', 'today 06:00', 'yesterday 06:00', '2026-12-04 06:00' (UTC)."""
    if then is None:
        return "never"
    seconds = (now - then).total_seconds()
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    if seconds < 6 * 3600:
        return f"{int(seconds // 3600)} h ago"
    if then.date() == now.date():
        return f"today {then:%H:%M}"
    if then.date() == now.date() - timedelta(days=1):
        return f"yesterday {then:%H:%M}"
    return f"{then:%Y-%m-%d %H:%M}"


def utc(then: datetime) -> str:
    """The exact time, for a title= tooltip."""
    return f"{then:%Y-%m-%d %H:%M:%S} UTC"


FILTERS = {"ago": ago, "utc": utc, "money": format_money, "budget": format_budget, "per_million": format_price}

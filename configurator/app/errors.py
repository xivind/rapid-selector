"""Errors the service layer raises; pages and the API turn them into field messages, banners or status codes."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Problem:
    field: str  # the form field, or "" for the change as a whole
    message: str


class Refused(Exception):
    def __init__(self, problems: list[Problem]):
        super().__init__("; ".join(p.message for p in problems))
        self.problems = problems


class Unreachable(Exception):
    def __init__(self, source: str, detail: str = ""):
        super().__init__(f"{source} unreachable: {detail}" if detail else f"{source} unreachable")
        self.source = source  # "gateway", "openrouter" or "management"
        self.detail = detail

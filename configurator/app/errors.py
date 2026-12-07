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


class ManagementMissing(Exception):
    """No OpenRouter management key is set: the checks that need it are skipped, which is not a warning."""


class NotPermitted(Exception):
    """The management key may not read a figure (401 or 403)."""

    def __init__(self, figure: str, detail: str):
        super().__init__(f"the management key cannot read the {figure}: {detail}")
        self.figure = figure
        self.detail = detail


class InferenceKeyProblem(Exception):
    """The gateway's OpenRouter key cannot be found by its name, or the name is not unique."""


class GatewayRefused(Exception):
    """LiteLLM answered, and refused."""

    def __init__(self, status: int, message: str):
        super().__init__(f"the gateway refused ({status}): {message}")
        self.status = status
        self.message = message

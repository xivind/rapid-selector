"""What the services need besides the configuration: settings, the two API clients and the clock."""

from dataclasses import dataclass

from app.clock import Clock
from app.services.litellm import LiteLLMClient
from app.services.openrouter import OpenRouterClient
from app.settings import Settings


@dataclass(frozen=True)
class CheckContext:
    settings: Settings
    openrouter: OpenRouterClient
    litellm: LiteLLMClient
    clock: Clock

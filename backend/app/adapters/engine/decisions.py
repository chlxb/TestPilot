"""Provider contract for one session. Only the engine may execute actions."""
from pathlib import Path
from typing import Callable, Protocol

from app.core.errors import ProjectError


class TurnError(ProjectError):
    """No valid decision was returned during this turn."""


class Disconnected(TurnError):
    """Retryable before a command has been delivered."""


class DecisionProvider(Protocol):
    active: object | None

    def check_login(self) -> None: ...
    def start(self, task: dict, context: dict, record: Callable[[dict], bool]) -> None: ...
    def poll(self) -> list[dict] | None: ...
    def close(self) -> None: ...


ProviderFactory = Callable[[Path], DecisionProvider]


def default_provider(root: Path) -> DecisionProvider:
    from .codex import Explorer
    return Explorer(root)

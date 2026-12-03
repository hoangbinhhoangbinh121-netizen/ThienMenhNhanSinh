from __future__ import annotations

import enum
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class Role(str, enum.Enum):
    """Vai trò logic – không bắt buộc mỗi vai trò dùng một model riêng."""
    WORLD_ARCHITECT = "world_architect"
    NARRATIVE_DIRECTOR = "narrative_director"
    NPC_BRAIN = "npc_brain"
    FATE_WEAVER = "fate_weaver"
    EVENT_GENERATOR = "event_generator"
    MEMORY_KEEPER = "memory_keeper"
    LORE_VALIDATOR = "lore_validator"


@dataclass
class AIRequest:
    role: Role
    system: str
    user: str
    json_mode: bool = True
    max_tokens: int = 1800
    temperature: float = 0.8
    meta: dict[str, Any] = field(default_factory=dict)  # chỉ MockProvider đọc


@dataclass
class AIResponse:
    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0


class AIError(Exception):
    pass


class AIUnavailable(AIError):
    """Mọi provider đều lỗi – KHÔNG ghi gì vào DB, người chơi thử lại sau."""


class ProviderError(AIError):
    def __init__(self, msg: str, *, status: int | None = None, retryable: bool = True, retry_after: float | None = None, auth: bool = False):
        super().__init__(msg)
        self.status, self.retryable, self.retry_after, self.auth = status, retryable, retry_after, auth


class Provider(ABC):
    name: str

    @abstractmethod
    async def complete(self, req: AIRequest, *, api_key: str, model: str, timeout: float) -> AIResponse: ...

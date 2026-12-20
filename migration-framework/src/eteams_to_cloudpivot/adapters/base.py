from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Protocol

@dataclass
class TransportResponse:
    status: int
    body: Any = None
    text: str | None = None
    content_type: str | None = None
    error: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)
    def ok(self) -> bool:
        if self.status != 200: return False
        if isinstance(self.body, dict):
            return self.body.get("errcode") in (0, None)
        return True

class JsonTransport(Protocol):
    def request_json(self, method: str, api: str, body: Any = None) -> TransportResponse: ...
    def request_bytes(self, method: str, api: str, body: Any = None) -> TransportResponse: ...

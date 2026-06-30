"""In-memory conversation store. Implements the MemoryStore port."""

from __future__ import annotations

from collections import defaultdict


class InMemoryStore:
    def __init__(self) -> None:
        self._data: dict[str, list[dict]] = defaultdict(list)

    def append(self, session_id: str, role: str, content: str) -> None:
        self._data[session_id].append({"role": role, "content": content})

    def history(self, session_id: str) -> list[dict]:
        return list(self._data.get(session_id, []))

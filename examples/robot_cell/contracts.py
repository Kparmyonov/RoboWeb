"""Внутренние типы приложения. Не импортировать из ядра roboweb."""

from __future__ import annotations

from typing import Literal, Protocol, TypedDict

Command = Literal["start", "pause", "stop", "run"]
Decision = Literal["accepted", "conflict", "unavailable"]
PoseValues = tuple[float, float, float, float, float, float]
Plan = tuple[PoseValues, ...]


class Snapshot(TypedDict):
    sampled_at: float  # time.monotonic() при получении измерения
    state: dict        # публичный JSON из docs/api.md


class EpisodeResult(TypedDict):
    at: str
    success: bool
    duration: float
    safety_events: int


class Robot(Protocol):
    def snapshot(self) -> Snapshot | None: ...
    def submit(self, command: Command, poses: Plan | None = None) -> Decision: ...
    async def run(self) -> None: ...
    async def close(self) -> None: ...


class ConflictError(Exception):
    """Текущее состояние или ссылки на запись мешают операции."""


class UnavailableError(Exception):
    """Нет свежих данных или временно недоступен ресурс."""

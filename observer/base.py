"""I used the observer pattern so that when a review is added we can do several things
(notifications, cache updates) without the review service knowing the details. Each
observer gets the same event and data; they run after commit and use their own sessions."""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any

log = logging.getLogger(__name__)


class Observer(ABC):
    @abstractmethod
    def update(self, event: str, data: dict[str, Any]) -> None:
        pass


class Subject:
    def __init__(self) -> None:
        self._observers: list[Observer] = []

    def attach(self, observer: Observer) -> None:
        if observer not in self._observers:
            self._observers.append(observer)
            log.debug("Attached observer %s", type(observer).__name__)

    def detach(self, observer: Observer) -> None:
        try:
            self._observers.remove(observer)
            log.debug("Detached observer %s", type(observer).__name__)
        except ValueError:
            pass

    def notify(self, event: str, data: dict[str, Any]) -> None:
        # One observer failing shouldn't break the others; we log and continue.
        for obs in self._observers:
            try:
                obs.update(event, data)
            except Exception:
                log.exception(
                    "Observer %s failed on event %s",
                    type(obs).__name__,
                    event,
                )

"""Единое состояние приложения в памяти одного процесса."""

from copy import deepcopy
from threading import RLock
from typing import Callable

from back.allocation import DistributionResult


class StateNotLoadedError(RuntimeError):
    """Набор заявок и склада ещё не загружен."""


class StateStore:
    """Хранит результат распределения и защищает его от случайных изменений."""

    def __init__(self) -> None:
        self._state: DistributionResult | None = None
        self._lock = RLock()

    def get_state(self) -> DistributionResult | None:
        """Вернуть независимую копию результата или None."""
        with self._lock:
            return deepcopy(self._state)

    def set_state(self, result: DistributionResult) -> None:
        """Заменить текущий результат копией готового результата."""
        with self._lock:
            self._state = deepcopy(result)

    def update_state(
        self, operation: Callable[[DistributionResult], DistributionResult]
    ) -> DistributionResult:
        """Применить операцию целиком или сохранить прежнее состояние."""
        with self._lock:
            if self._state is None:
                raise StateNotLoadedError("No data has been imported")

            updated = operation(deepcopy(self._state))
            stored = deepcopy(updated)
            returned = deepcopy(stored)
            self._state = stored
            return returned


store = StateStore()
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.domain.events import Mode
from src.fsm.states import StateID


@dataclass(slots=True)
class MachineState:
    """
    Внутреннее изменяемое состояние конечного автомата (FSM).

    Этот класс отделён от логики FSM специально:
      - для ясности структуры (что именно хранит автомат)
      - для удобства тестирования (можно проверять изменения полей)
      - для изоляции "состояния" от "переходов/алгоритмов"

    Важно:
      MachineState — изменяемый объект (mutable), предназначенный только
      для внутреннего использования FSM. Наружу он не отдаётся напрямую:
      для UI/логов используется Snapshot (неизменяемый снимок состояния).
    """
    # Текущий режим работы системы (NORMAL / MANUAL / EMERGENCY)
    mode: Mode

    # Текущее состояние автомата (идентификатор StateID)
    state: StateID

    # Сколько секунд осталось до перехода по таймеру (для NORMAL/EMERGENCY).
    # В MANUAL режиме обычно держится 0.0.
    time_left_sec: float

    # Отложенная цель для безопасного переключения через ALL_RED.
    # Используется в MANUAL, когда нужно выполнить переход:
    #   M_ALL_RED -> (deferred target)
    manual_deferred: Optional[StateID] = None

    # Последнее обработанное событие (тип события как строка),
    # отображается в Snapshot для UI/логирования.
    last_event: Optional[str] = None

    # Текст предупреждения/статуса (например, отклонённая команда, cfg error и т.п.),
    # также попадает в Snapshot.
    warning: Optional[str] = None

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Mode(str, Enum):
    """
    Режимы работы системы управления светофором.

    Используются как высокоуровневое состояние, определяющее
    стратегию поведения FSM.

    NORMAL     — штатный автоматический режим работы
    EMERGENCY  — аварийный режим (безопасная сигнализация)
    MANUAL     — ручное управление фазами оператором
    """
    NORMAL = "NORMAL"
    EMERGENCY = "EMERGENCY"
    MANUAL = "MANUAL"


class EventType(str, Enum):
    """
    Типы событий, передаваемых в FSM.

    Все изменения состояния системы происходят только
    через события этого перечисления.
    """

    # Течение времени
    TICK = "TICK"  # передаётся dt_sec

    # Команды оператора
    CMD_SET_MODE = "CMD_SET_MODE"        # передаётся mode
    CMD_MANUAL_SET = "CMD_MANUAL_SET"    # передаётся manual_state

    # Жизненный цикл конфигурации (необязательные, но полезные для диплома)
    CFG_LOADED_OK = "CFG_LOADED_OK"
    CFG_LOADED_ERROR = "CFG_LOADED_ERROR"


# ПРИМЕЧАНИЕ:
# StateID определён в fsm/states.py, чтобы доменный слой (domain)
# не зависел от реализации FSM.
#
# Для события CMD_MANUAL_SET требуется идентификатор состояния,
# поэтому он передаётся как строка.
# Проверка корректности значения выполняется на уровне контроллера/FSM.
ManualStateID = str


@dataclass(frozen=True, slots=True)
class Event:
    """
    Универсальное событие, передаваемое в FSM через контроллер.

    Событие состоит из:
      - type: тип события (EventType)
      - payload: набор полей, зависящий от типа события

    Вся валидация согласованности payload выполняется в __post_init__.
    """
    type: EventType

    # Поля полезной нагрузки (используются в зависимости от типа события)
    dt_sec: float = 0.0
    mode: Optional[Mode] = None
    manual_state: Optional[ManualStateID] = None

    # Текстовое сообщение (например, описание ошибки конфигурации)
    message: Optional[str] = None

    def __post_init__(self) -> None:
        """
        Базовая валидация корректности payload в зависимости от типа события.

        Цель:
          - гарантировать, что FSM получает только согласованные события
          - отлавливать логические ошибки на раннем этапе
        """
        #
        # Событие "тик времени"
        #
        if self.type == EventType.TICK:
            if self.dt_sec <= 0:
                raise ValueError("Event[TICK] requires dt_sec > 0")
            if self.mode is not None or self.manual_state is not None:
                raise ValueError("Event[TICK] must not include mode/manual_state")

        #
        # Команда смены режима
        #
        elif self.type == EventType.CMD_SET_MODE:
            if self.mode is None:
                raise ValueError("Event[CMD_SET_MODE] requires mode")
            if self.dt_sec != 0 or self.manual_state is not None:
                raise ValueError("Event[CMD_SET_MODE] must not include dt_sec/manual_state")

        #
        # Команда ручной установки состояния
        #
        elif self.type == EventType.CMD_MANUAL_SET:
            if not self.manual_state:
                raise ValueError("Event[CMD_MANUAL_SET] requires manual_state")
            if self.dt_sec != 0 or self.mode is not None:
                raise ValueError("Event[CMD_MANUAL_SET] must not include dt_sec/mode")

        #
        # События жизненного цикла конфигурации
        #
        elif self.type in (EventType.CFG_LOADED_OK, EventType.CFG_LOADED_ERROR):
            if self.dt_sec != 0 or self.mode is not None or self.manual_state is not None:
                raise ValueError("Event[CFG_*] must not include dt_sec/mode/manual_state")
            # Поле message необязательное; для CFG_LOADED_ERROR рекомендуется.

        #
        # Неизвестный тип события
        #
        else:
            raise ValueError(f"Unknown event type: {self.type}")

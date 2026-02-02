from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .events import Mode
from .movements import Movement
from .signals import OutputState


@dataclass(frozen=True, slots=True)
class Snapshot:
    """
    Снапшот (снимок состояния) — объект, который отдаётся во внешний мир (UI/CLI/лог).

    Назначение:
      - обеспечить стабильное и неизменяемое представление текущего состояния системы
      - упростить отрисовку в Tkinter и печать в CLI
      - использовать одинаковый формат данных для логирования

    Важное свойство:
      Snapshot не содержит ссылок на внутренние структуры FSM,
      а хранит только "плоские" значения (например, state_id как строку),
      чтобы избежать циклических импортов и зависимостей UI от реализации FSM.
    """
    # Текущий режим (NORMAL / MANUAL / EMERGENCY)
    mode: Mode

    # Идентификатор текущего состояния FSM (значение StateID, сохранённое как строка)
    state_id: str

    # Текущие выходные сигналы светофора (по четырём подходам)
    outputs: OutputState

    # Сколько времени осталось в текущем состоянии (обратный отсчёт).
    # В MANUAL режиме может быть 0 (по логике проекта).
    time_left_sec: float

    # Информационный слой: какие движения разрешены текущими сигналами.
    # Храним кортеж для неизменяемости и устойчивого отображения в логах.
    allowed: tuple[Movement, ...] = ()

    # Последнее событие (в текстовой форме) — полезно для UI/трассировки
    last_event: Optional[str] = None

    # Предупреждение: отклонённая команда, нарушения safety, ошибки конфигурации и т.п.
    warning: Optional[str] = None

    def as_text(self) -> str:
        """
        Компактное текстовое представление снапшота.

        Используется для CLI вывода и логов.
        Формат включает:
          - режим и состояние FSM
          - выходные сигналы по сторонам
          - оставшееся время в текущем состоянии
          - (опционально) список разрешённых движений
          - (опционально) предупреждение
        """
        base = (
            f"mode={self.mode.value} "
            f"state={self.state_id} "
            f"{self.outputs.as_text()} "
            f"t_left={self.time_left_sec:.2f}s"
        )

        if self.allowed:
            allowed_txt = ",".join(m.value for m in self.allowed)
            base += f" allowed=[{allowed_txt}]"

        if self.warning:
            base += f" WARNING={self.warning}"

        return base

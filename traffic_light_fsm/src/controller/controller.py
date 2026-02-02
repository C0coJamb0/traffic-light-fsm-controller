from __future__ import annotations

from typing import Optional

from src.domain.events import Event, EventType, Mode
from src.domain.snapshot import Snapshot
from src.fsm.machine import StateMachine
from src.fsm.states import StateID


class TrafficController:
    """
    Контроллер (оркестратор) между пользовательским интерфейсом и FSM.

    Задачи контроллера:
      - предоставить UI простой API для управления (смена режима, ручная установка состояния)
      - принимать "тики времени" (tick) и передавать их в FSM
      - хранить и отдавать последний Snapshot (снимок состояния) для UI/логирования
      - держать валидации и логику управления независимыми от конкретного UI (CLI/Tkinter)

    Важная идея:
      UI не должен знать деталей FSM — UI вызывает методы контроллера,
      а контроллер транслирует команды в события (Event) и отдаёт снапшот.
    """

    def __init__(self, cfg, logger=None) -> None:
        # Конфигурация приложения (тайминги, режимы, safety и т.п.)
        self.cfg = cfg

        # Логгер (может быть None, если логирование отключено/не задано)
        self.log = logger

        # FSM — конечный автомат, который реализует всю логику светофора
        self.fsm = StateMachine(cfg)

        # Последний снапшот (снимок состояния) — то, что UI отображает пользователю
        self._last_snapshot: Snapshot = self.fsm.snapshot()

    # ---- Публичный API (используется UI/CLI) ----

    def get_snapshot(self) -> Snapshot:
        """
        Вернуть последний снимок состояния.

        UI вызывает этот метод для отображения текущего состояния,
        если нужно "просто посмотреть", не двигая время вперёд.
        """
        return self._last_snapshot

    def tick(self, dt_sec: float) -> Snapshot:
        """
        Передать в FSM шаг времени (dt в секундах).

        Используется раннером: он регулярно вызывает tick(dt),
        чтобы автомат переходил по таймерам и исполнял логику фаз.
        """
        self._dispatch(Event(type=EventType.TICK, dt_sec=float(dt_sec)))
        return self._last_snapshot

    def set_mode(self, mode: Mode) -> Snapshot:
        """
        Установить режим работы системы.

        Режимы (примерно):
          - NORMAL: штатный автоматический цикл
          - MANUAL: ручное управление фазами
          - EMERGENCY: аварийный режим (обычно безопасная сигнализация)

        UI/CLI вызывает этот метод по команде оператора.
        """
        self._dispatch(Event(type=EventType.CMD_SET_MODE, mode=mode))
        return self._last_snapshot

    def manual_set(self, target: StateID) -> Snapshot:
        """
        Ручная установка конкретного состояния FSM (фазы).

        Важно:
          - В Event сохраняем значение как строку (target.value),
            чтобы объект события не зависел от импортов FSM/StateID.
          - Интерпретация строки и проверка допустимости происходит внутри FSM.
        """
        # Храним как str, чтобы Event был развязан от импортов FSM.
        self._dispatch(Event(type=EventType.CMD_MANUAL_SET, manual_state=target.value))
        return self._last_snapshot

    # ---- Внутренние методы ----

    def _dispatch(self, event: Event) -> None:
        """
        Центральная точка передачи событий в FSM.

        Алгоритм:
          1) (опционально) залогировать событие
          2) передать событие в FSM (fsm.dispatch)
          3) обновить последний снапшот (fsm.snapshot)
          4) (опционально) залогировать снапшот

        Логика UI не участвует: UI только инициирует команды,
        а контроллер гарантирует единый путь их обработки.
        """
        if self.log:
            # Команды оператора важны для прототипа/диплома, поэтому логируем отдельно.
            if event.type in (EventType.CMD_SET_MODE, EventType.CMD_MANUAL_SET):
                self.log.info(
                    "EVENT %s mode=%s manual=%s",
                    event.type.value,
                    getattr(event.mode, "value", None),
                    event.manual_state,
                )

        # Передаём событие в конечный автомат
        self.fsm.dispatch(event)

        # Обновляем снимок состояния после обработки события
        self._last_snapshot = self.fsm.snapshot()

        if self.log:
            # Логируем снапшот кратко: UI может показывать детали, лог нужен для трассировки.
            # Если есть предупреждение (warning), пишем warning-уровнем.
            if self._last_snapshot.warning:
                self.log.warning("SNAPSHOT %s", self._last_snapshot.as_text())
            else:
                self.log.info("SNAPSHOT %s", self._last_snapshot.as_text())

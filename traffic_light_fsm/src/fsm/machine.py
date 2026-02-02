from __future__ import annotations

from typing import Optional

from src.domain.events import Event, EventType, Mode
from src.domain.snapshot import Snapshot
from src.domain.signals import OutputState
from src.domain.safety import check_outputs
from src.domain.movements import derive_permissions

from src.fsm.machine_state import MachineState
from src.fsm.states import StateID
from src.fsm.transitions import (
    get_duration_sec,
    get_outputs,
    mode_entry_state,
    next_state_emergency,
    next_state_normal,
    resolve_manual_target,
    should_force_all_red_on_mode_change,
    is_all_red_enabled,
)


class StateMachine:
    """
    Конечный автомат (Finite State Machine) управления светофором.

    Контракт FSM:
      - dispatch(event): принять событие и изменить внутреннее состояние
      - snapshot(): вернуть неизменяемый Snapshot (снимок) для UI/логирования

    Внутри FSM хранится MachineState (текущее состояние автомата),
    а вся логика переходов/таймингов вынесена в transitions.py.
    """

    def __init__(self, cfg) -> None:
        # Конфигурация приложения (тайминги фаз, режимы, safety-настройки и т.п.)
        self.cfg = cfg

        # Стартовый режим: берём из cfg (если задан), иначе NORMAL
        start_mode = self._get_default_mode(cfg)

        # Стартовое состояние FSM для выбранного режима
        start_state = mode_entry_state(start_mode)

        # Инициализация текущего машинного состояния:
        #   - mode: режим
        #   - state: конкретное состояние FSM (StateID)
        #   - time_left_sec: сколько осталось до перехода по таймеру
        self.st = MachineState(
            mode=start_mode,
            state=start_state,
            time_left_sec=get_duration_sec(start_state, cfg),
        )

    # -------- Публичный API --------

    def dispatch(self, event: Event) -> None:
        """
        Главная точка входа для событий.

        Схема работы:
          1) сбросить warning прошлого шага
          2) зафиксировать last_event (для UI/логов)
          3) вызвать обработчик в зависимости от типа события

        FSM обязана принимать только валидные события (Event.__post_init__)
        и обеспечивать безопасное поведение при ошибках.
        """
        # Сброс предупреждения (warning) перед обработкой нового события
        self.st.warning = None

        # Сохраняем тип события как строку для отображения/логов
        self.st.last_event = event.type.value if event.type else "UNKNOWN"

        # ---- Событие "тик времени" ----
        if event.type == EventType.TICK:
            self._on_tick(event.dt_sec)
            return

        # ---- Команда смены режима ----
        if event.type == EventType.CMD_SET_MODE:
            self._on_cmd_set_mode(event.mode)  # type: ignore[arg-type]
            return

        # ---- Команда ручной установки состояния ----
        if event.type == EventType.CMD_MANUAL_SET:
            self._on_cmd_manual_set(event.manual_state)  # type: ignore[arg-type]
            return

        # ---- Информационное событие: конфиг загружен успешно ----
        if event.type == EventType.CFG_LOADED_OK:
            # Состояние не меняем: событие оставлено для полноты/логирования.
            return

        # ---- Ошибка конфигурации ----
        if event.type == EventType.CFG_LOADED_ERROR:
            # При ошибке конфигурации переводим систему в безопасное состояние:
            # MANUAL + ALL_RED. Это соответствует требованию безопасного поведения
            # при некорректных настройках.
            self.st.mode = Mode.MANUAL
            self.st.state = StateID.M_ALL_RED
            self.st.time_left_sec = 0.0
            self.st.warning = event.message or "Configuration error"
            self.st.manual_deferred = None
            return

        # Если тип события не поддерживается — это ошибка использования FSM
        raise ValueError(f"Unsupported event type: {event.type}")

    def snapshot(self) -> Snapshot:
        """
        Вернуть текущий Snapshot (снимок состояния) для UI/CLI/логирования.

        Snapshot собирается из:
          - текущего режима и состояния FSM
          - выходных сигналов (OutputState) для текущего StateID
          - time_left_sec (обратный отсчёт до перехода по таймеру)
          - информационного слоя allowed (разрешённые движения по сигналам)
          - last_event и warning (если есть)

        Дополнительно:
          - выполняется проверка safety-инвариантов на выходных сигналах
            и предупреждения объединяются в общий текст.
        """
        # Выходные сигналы для текущего состояния FSM
        outputs: OutputState = get_outputs(self.st.state)

        # Информационный слой: какие движения разрешены текущими сигналами
        allowed = derive_permissions(outputs)

        warnings: list[str] = []

        # Предупреждение на уровне FSM (например, безопасное переключение через ALL_RED)
        if self.st.warning:
            warnings.append(self.st.warning)

        # Проверка safety-инвариантов (на уровне выходных сигналов)
        safety = check_outputs(outputs)
        if not safety.ok:
            warnings.append(safety.message)

        # Итоговый текст предупреждений (если есть)
        warning_text = "; ".join(warnings) if warnings else ""

        return Snapshot(
            mode=self.st.mode,
            state_id=self.st.state.value,
            outputs=outputs,
            time_left_sec=float(max(self.st.time_left_sec, 0.0)),
            allowed=allowed,
            last_event=self.st.last_event,
            warning=warning_text,
        )

    # -------- Обработчики событий --------

    def _on_tick(self, dt_sec: float) -> None:
        """
        Обработка тика времени.

        Логика зависит от режима:
          - MANUAL: таймеры не используются, но может применяться отложенный переход
                    (safe-switch через ALL_RED)
          - NORMAL / EMERGENCY: идёт обратный отсчёт time_left_sec, по истечении —
                              переход в следующее состояние
        """
        # MANUAL: таймеров нет, но нужно применить отложенный переход (если он есть)
        if self.st.mode == Mode.MANUAL:
            self._maybe_apply_manual_deferred()
            return

        # NORMAL / EMERGENCY: уменьшаем оставшееся время в текущем состоянии
        if self.st.time_left_sec > 0.0:
            self.st.time_left_sec -= float(dt_sec)

        # Если время ещё не вышло — остаёмся в текущем состоянии
        if self.st.time_left_sec > 0.0:
            return

        # Таймер истёк: выбираем следующее состояние в зависимости от режима
        if self.st.mode == Mode.NORMAL:
            self.st.state = next_state_normal(self.st.state, self.cfg)
            self.st.time_left_sec = get_duration_sec(self.st.state, self.cfg)
            return

        if self.st.mode == Mode.EMERGENCY:
            self.st.state = next_state_emergency(self.st.state)
            self.st.time_left_sec = get_duration_sec(self.st.state, self.cfg)
            return

        # Защитный fallback: если режим не распознан — переводим в безопасное состояние
        self.st.mode = Mode.MANUAL
        self.st.state = StateID.M_ALL_RED
        self.st.time_left_sec = 0.0
        self.st.warning = "Unexpected mode on tick; switched to safe MANUAL"

    def _on_cmd_set_mode(self, mode: Mode) -> None:
        """
        Обработка команды смены режима.

        Общая идея:
          - для каждого режима есть "входное" состояние (mode_entry_state)
          - опционально можно вставлять безопасную фазу ALL_RED при смене режима
            (если включено в конфиге)

        Вариант с ALL_RED используется как защитная прослойка, чтобы между режимами
        не было резких/опасных переключений сигналов.
        """
        if mode is None:
            self.st.warning = "CMD_SET_MODE without mode"
            return

        # Опциональная вставка ALL_RED при смене режима:
        # выполняется только если:
        #   - should_force_all_red_on_mode_change(cfg) == True
        #   - is_all_red_enabled(cfg) == True (есть длительность ALL_RED > 0)
        #   - новый режим отличается от текущего
        if (
            should_force_all_red_on_mode_change(self.cfg)
            and is_all_red_enabled(self.cfg)
            and mode != self.st.mode
        ):
            # Реализация:
            #   1) временно уходим в NORMAL + N_ALL_RED_1 (на duration ALL_RED)
            #   2) целевое входное состояние сохраняем в manual_deferred
            #      (поле используется как "отложенная цель")
            #
            # После истечения таймера N_ALL_RED_1 отложенная цель будет применена.
            self.st.mode = Mode.NORMAL
            self.st.state = StateID.N_ALL_RED_1
            self.st.time_left_sec = get_duration_sec(self.st.state, self.cfg)

            # Сохраняем конечную цель (входное состояние целевого режима)
            self.st.manual_deferred = mode_entry_state(mode)

            # Режим фактически сменится позже — при применении deferred
            return

        # Стандартный вход: сразу переключаем режим и состояние входа
        self.st.mode = mode
        self.st.state = mode_entry_state(mode)
        self.st.time_left_sec = get_duration_sec(self.st.state, self.cfg)
        self.st.manual_deferred = None

    def _on_cmd_manual_set(self, manual_state_raw: Optional[str]) -> None:
        """
        Обработка команды ручной установки состояния (MANUAL).

        Схема:
          1) команда допускается только в режиме MANUAL
          2) значение manual_state_raw приходит строкой (идентификатор StateID)
          3) строка преобразуется в StateID и проверяется, что это "ручное" состояние
          4) выполняется безопасное переключение через ALL_RED, если это требуется
             (resolve_manual_target возвращает next_state и, возможно, deferred цель)
        """
        if self.st.mode != Mode.MANUAL:
            self.st.warning = "Manual command ignored: not in MANUAL mode"
            return

        if not manual_state_raw:
            self.st.warning = "Manual command ignored: empty target"
            return

        # Преобразование строки в StateID
        try:
            requested = StateID(str(manual_state_raw))
        except Exception:
            self.st.warning = f"Manual command ignored: unknown state '{manual_state_raw}'"
            return

        # Разрешаем только состояния, помеченные как ручные
        if not requested.is_manual():
            self.st.warning = f"Manual command ignored: target '{requested.value}' is not manual"
            return

        # Вычисляем следующий шаг (и возможную отложенную цель) с учётом safety-переключений
        next_state, deferred = resolve_manual_target(self.st.state, requested, self.cfg)

        # Переходим в рассчитанное состояние
        self.st.state = next_state

        # В ручном режиме таймеров нет
        self.st.time_left_sec = 0.0

        # Отложенная цель (если требуется safe-switch через ALL_RED)
        self.st.manual_deferred = deferred

        # Если цель отложена, то на следующем тике применится переход из ALL_RED в целевое состояние.
        # Для наглядности можно оставить предупреждение, что был выполнен safe-switch.
        if deferred is not None:
            self.st.warning = f"Safe switch via ALL_RED to {deferred.value}"

    def _maybe_apply_manual_deferred(self) -> None:
        """
        Применить отложенное состояние (manual_deferred), если оно задано.

        Поле manual_deferred используется в двух сценариях:
          A) Ручное безопасное переключение в MANUAL:
             - сначала переводим в M_ALL_RED
             - затем на следующем тике применяем целевое состояние

          B) Принудительная вставка ALL_RED при смене режима:
             - сначала переводим в N_ALL_RED_1 (с таймером)
             - затем после истечения таймера применяем входное состояние нужного режима
        """
        if self.st.manual_deferred is None:
            return

        #
        # Сценарий A: MANUAL safe-switch через M_ALL_RED
        #
        if self.st.mode == Mode.MANUAL and self.st.state == StateID.M_ALL_RED:
            target = self.st.manual_deferred
            self.st.manual_deferred = None
            self.st.state = target
            self.st.time_left_sec = 0.0
            self.st.warning = None
            return

        #
        # Сценарий B: ALL_RED при смене режима (N_ALL_RED_1 + deferred entry state)
        #
        if self.st.mode == Mode.NORMAL and self.st.state == StateID.N_ALL_RED_1:
            # Пока таймер не истёк — остаёмся в ALL_RED
            if self.st.time_left_sec > 0.0:
                return

            target = self.st.manual_deferred
            self.st.manual_deferred = None

            # Переходим в целевое входное состояние и устанавливаем режим из этого состояния
            self.st.state = target
            self.st.mode = target.mode
            self.st.time_left_sec = get_duration_sec(target, self.cfg)
            self.st.warning = None

    # -------- Вспомогательные методы --------

    @staticmethod
    def _get_default_mode(cfg) -> Mode:
        """
        Получить стартовый режим из конфигурации.

        Ожидается, что cfg.modes.default_mode может содержать:
          - "NORMAL"
          - "EMERGENCY"
          - "MANUAL"

        Если значение не задано или некорректно — используется Mode.NORMAL.
        """
        try:
            raw = getattr(cfg.modes, "default_mode", None)
            if raw is None:
                return Mode.NORMAL
            return Mode(str(raw))
        except Exception:
            return Mode.NORMAL

from __future__ import annotations

from dataclasses import dataclass

from src.domain.events import Mode
from src.domain.signals import LightColor, OutputState, SignalGroup, ArrowColor
from src.fsm.states import StateID


# ---- Формы конфигурации (минимально ожидаемые поля) ----
# Конфигурация используется "duck typing" (без жёсткой привязки к конкретным классам),
# чтобы модуль transitions.py не зависел напрямую от загрузчика конфигов.
#
# Ожидаемые поля:
#   cfg.timings_sec.ns_through_green, ns_through_yellow, ns_left_green, ns_left_yellow,
#                   ew_through_green, ew_through_yellow, ew_left_green, ew_left_yellow,
#                   all_red, blink_period
#   cfg.modes.manual.safe_switch_via_all_red (bool)
#   cfg.safety.force_all_red_on_mode_change (bool)


@dataclass(frozen=True, slots=True)
class StateSpec:
    """
    Статическая спецификация состояния:
      - outputs: какие выходные сигналы выдаёт светофор в этом состоянии
      - duration_key: ключ тайминга в cfg.timings_sec
        (значение "0" означает отсутствие таймера, например для MANUAL)
    """
    outputs: OutputState
    duration_key: str  # имя поля в cfg.timings_sec; "0" для ручных/нетаймируемых


# ---- Таблица "состояние -> (выходы, ключ длительности)" ----

STATE_SPECS: dict[StateID, StateSpec] = {
    # ----------------
    # NORMAL (12-фазный цикл)
    # ----------------
    StateID.N_NS_T_G: StateSpec(
        OutputState.from_group(SignalGroup.NS_THROUGH, through_main=LightColor.GREEN),
        "ns_through_green",
    ),
    StateID.N_NS_T_Y: StateSpec(
        OutputState.from_group(SignalGroup.NS_THROUGH, through_main=LightColor.YELLOW),
        "ns_through_yellow",
    ),
    StateID.N_ALL_RED_1: StateSpec(OutputState.all_red(), "all_red"),

    StateID.N_NS_L_G: StateSpec(
        OutputState.from_group(SignalGroup.NS_LEFT, left_arrow=ArrowColor.GREEN),
        "ns_left_green",
    ),
    StateID.N_NS_L_Y: StateSpec(
        OutputState.from_group(SignalGroup.NS_LEFT, left_arrow=ArrowColor.YELLOW),
        "ns_left_yellow",
    ),
    StateID.N_ALL_RED_2: StateSpec(OutputState.all_red(), "all_red"),

    StateID.N_EW_T_G: StateSpec(
        OutputState.from_group(SignalGroup.EW_THROUGH, through_main=LightColor.GREEN),
        "ew_through_green",
    ),
    StateID.N_EW_T_Y: StateSpec(
        OutputState.from_group(SignalGroup.EW_THROUGH, through_main=LightColor.YELLOW),
        "ew_through_yellow",
    ),
    StateID.N_ALL_RED_3: StateSpec(OutputState.all_red(), "all_red"),

    StateID.N_EW_L_G: StateSpec(
        OutputState.from_group(SignalGroup.EW_LEFT, left_arrow=ArrowColor.GREEN),
        "ew_left_green",
    ),
    StateID.N_EW_L_Y: StateSpec(
        OutputState.from_group(SignalGroup.EW_LEFT, left_arrow=ArrowColor.YELLOW),
        "ew_left_yellow",
    ),
    StateID.N_ALL_RED_4: StateSpec(OutputState.all_red(), "all_red"),

    # ----------
    # EMERGENCY
    # ----------
    StateID.E_BLINK_ON: StateSpec(OutputState.emergency_blink(on=True), "blink_period"),
    StateID.E_BLINK_OFF: StateSpec(OutputState.emergency_blink(on=False), "blink_period"),

    # --------
    # MANUAL (нетаймируемые состояния)
    # --------
    StateID.M_ALL_RED: StateSpec(OutputState.all_red(), "0"),

    StateID.M_NS_T_G: StateSpec(
        OutputState.from_group(SignalGroup.NS_THROUGH, through_main=LightColor.GREEN),
        "0",
    ),
    StateID.M_NS_T_Y: StateSpec(
        OutputState.from_group(SignalGroup.NS_THROUGH, through_main=LightColor.YELLOW),
        "0",
    ),
    StateID.M_NS_L_G: StateSpec(
        OutputState.from_group(SignalGroup.NS_LEFT, left_arrow=ArrowColor.GREEN),
        "0",
    ),
    StateID.M_NS_L_Y: StateSpec(
        OutputState.from_group(SignalGroup.NS_LEFT, left_arrow=ArrowColor.YELLOW),
        "0",
    ),

    StateID.M_EW_T_G: StateSpec(
        OutputState.from_group(SignalGroup.EW_THROUGH, through_main=LightColor.GREEN),
        "0",
    ),
    StateID.M_EW_T_Y: StateSpec(
        OutputState.from_group(SignalGroup.EW_THROUGH, through_main=LightColor.YELLOW),
        "0",
    ),
    StateID.M_EW_L_G: StateSpec(
        OutputState.from_group(SignalGroup.EW_LEFT, left_arrow=ArrowColor.GREEN),
        "0",
    ),
    StateID.M_EW_L_Y: StateSpec(
        OutputState.from_group(SignalGroup.EW_LEFT, left_arrow=ArrowColor.YELLOW),
        "0",
    ),
}


def get_outputs(state: StateID) -> OutputState:
    """
    Получить выходные сигналы (OutputState) для заданного состояния FSM.
    """
    return STATE_SPECS[state].outputs


def get_duration_sec(state: StateID, cfg) -> float:
    """
    Получить длительность (в секундах) для заданного состояния.

    Для MANUAL-состояний возвращается 0.0 (нет таймера).

    Длительность берётся из cfg.timings_sec.<duration_key>, где duration_key
    задан в таблице STATE_SPECS.

    Проверки:
      - cfg.timings_sec должен существовать
      - ключ должен существовать
      - значение должно быть >= 0
    """
    key = STATE_SPECS[state].duration_key
    if key == "0":
        return 0.0

    timings = getattr(cfg, "timings_sec", None)
    if timings is None:
        raise ValueError("cfg.timings_sec is missing")

    value = getattr(timings, key, None)
    if value is None:
        raise ValueError(f"cfg.timings_sec.{key} is missing")

    value_f = float(value)
    if value_f < 0:
        raise ValueError(f"cfg.timings_sec.{key} must be >= 0")
    return value_f


def is_all_red_enabled(cfg) -> bool:
    """
    Проверка, включена ли фаза ALL_RED (длительность > 0).

    Используется для:
      - безопасной вставки ALL_RED между фазами/режимами (если задано)
      - логики безопасного переключения
    """
    try:
        return float(getattr(cfg.timings_sec, "all_red", 0.0)) > 0.0
    except Exception:
        return False


# ---- Переходы режимов (глобальные переходы) ----

def mode_entry_state(mode: Mode) -> StateID:
    """
    Входное (стартовое) состояние для каждого режима.

    NORMAL     -> начало штатного цикла
    EMERGENCY  -> мигающий жёлтый (включено)
    MANUAL     -> безопасное состояние "всё красное"
    """
    if mode == Mode.NORMAL:
        return StateID.N_NS_T_G
    if mode == Mode.EMERGENCY:
        return StateID.E_BLINK_ON
    if mode == Mode.MANUAL:
        return StateID.M_ALL_RED
    raise ValueError(f"Unknown mode: {mode}")


def should_force_all_red_on_mode_change(cfg) -> bool:
    """
    Опциональное safety-поведение: вставлять ALL_RED при смене режима.

    Если включено и all_red > 0, контроллер/FSM может вставить состояние ALL_RED
    перед входом в целевой режим, чтобы переключение было безопасным и "мягким".
    """
    try:
        return bool(getattr(cfg.safety, "force_all_red_on_mode_change", False))
    except Exception:
        return False


# ---- Переходы NORMAL режима ----

def next_state_normal(cur: StateID, cfg) -> StateID:
    """
    12-фазный цикл NORMAL режима (фиксированный порядок):

      1)  N_NS_T_G
      2)  N_NS_T_Y
      3)  N_ALL_RED_1
      4)  N_NS_L_G
      5)  N_NS_L_Y
      6)  N_ALL_RED_2
      7)  N_EW_T_G
      8)  N_EW_T_Y
      9)  N_ALL_RED_3
      10) N_EW_L_G
      11) N_EW_L_Y
      12) N_ALL_RED_4 -> возврат к пункту 1

    Параметр cfg здесь передаётся для совместимости интерфейса и будущих условий,
    хотя в текущей реализации порядок переходов фиксирован.
    """
    cycle = {
        StateID.N_NS_T_G: StateID.N_NS_T_Y,
        StateID.N_NS_T_Y: StateID.N_ALL_RED_1,
        StateID.N_ALL_RED_1: StateID.N_NS_L_G,

        StateID.N_NS_L_G: StateID.N_NS_L_Y,
        StateID.N_NS_L_Y: StateID.N_ALL_RED_2,
        StateID.N_ALL_RED_2: StateID.N_EW_T_G,

        StateID.N_EW_T_G: StateID.N_EW_T_Y,
        StateID.N_EW_T_Y: StateID.N_ALL_RED_3,
        StateID.N_ALL_RED_3: StateID.N_EW_L_G,

        StateID.N_EW_L_G: StateID.N_EW_L_Y,
        StateID.N_EW_L_Y: StateID.N_ALL_RED_4,
        StateID.N_ALL_RED_4: StateID.N_NS_T_G,
    }

    nxt = cycle.get(cur)
    if nxt is None:
        # Если в NORMAL режиме внезапно оказался неожиданный state,
        # безопасно сбрасываемся в начало штатного цикла.
        return StateID.N_NS_T_G
    return nxt


# ---- Переходы EMERGENCY режима ----

def next_state_emergency(cur: StateID) -> StateID:
    """
    Аварийный режим: мигание жёлтым.

    Логика перехода:
      E_BLINK_ON  <->  E_BLINK_OFF
    """
    if cur == StateID.E_BLINK_ON:
        return StateID.E_BLINK_OFF
    return StateID.E_BLINK_ON


# ---- Правила безопасного переключения в MANUAL режиме ----

def is_manual_state(state: StateID) -> bool:
    """
    Проверка, является ли состояние ручным (MANUAL).
    """
    return state.is_manual()


def manual_group_of(state: StateID) -> SignalGroup | None:
    """
    Отнести MANUAL состояние к логической группе управления (SignalGroup).

    Это нужно для определения конфликта при переключении:
      - если меняем группу (например NS_THROUGH -> EW_THROUGH), то требуем ALL_RED
      - если остаёмся в одной группе (например *_G <-> *_Y), ALL_RED не нужен

    Если состояние не распознано как движение (например M_ALL_RED),
    возвращается None.
    """
    if state == StateID.M_NS_T_G or state == StateID.M_NS_T_Y:
        return SignalGroup.NS_THROUGH

    if state == StateID.M_NS_L_G or state == StateID.M_NS_L_Y:
        return SignalGroup.NS_LEFT

    if state == StateID.M_EW_T_G or state == StateID.M_EW_T_Y:
        return SignalGroup.EW_THROUGH

    if state == StateID.M_EW_L_G or state == StateID.M_EW_L_Y:
        return SignalGroup.EW_LEFT

    return None


def is_conflicting_manual_switch(from_state: StateID, to_state: StateID) -> bool:
    """
    Правило безопасного переключения в MANUAL режиме:

      - Если переключаемся между разными группами движений -> требуется ALL_RED.
      - Переключение внутри одной группы (например *_G <-> *_Y) НЕ требует ALL_RED.
      - Состояние ALL_RED само по себе конфликтов не создаёт.

    Пример:
      M_NS_T_G -> M_NS_T_Y     (та же группа NS_THROUGH)  -> без ALL_RED
      M_NS_T_G -> M_EW_T_G     (разные группы)            -> через ALL_RED
    """
    if from_state == StateID.M_ALL_RED or to_state == StateID.M_ALL_RED:
        return False

    g1 = manual_group_of(from_state)
    g2 = manual_group_of(to_state)

    # Если какое-то состояние не распознано как движение — действуем консервативно:
    # считаем переключение конфликтным.
    if g1 is None or g2 is None:
        return True

    return g1 != g2


def manual_safe_switch_enabled(cfg) -> bool:
    """
    Включено ли безопасное переключение через ALL_RED в MANUAL режиме.

    По умолчанию включено (True), если параметр в конфиге отсутствует.
    """
    try:
        return bool(getattr(cfg.modes.manual, "safe_switch_via_all_red", True))
    except Exception:
        return True


def resolve_manual_target(cur: StateID, requested: StateID, cfg) -> tuple[StateID, StateID | None]:
    """
    Разрешение ручной команды: нужно ли вставлять ALL_RED при переключении.

    Возвращаемое значение:
      (next_state, deferred_state)

    Логика:
      - если ALL_RED не нужен:
          (requested, None)
      - если ALL_RED нужен:
          (M_ALL_RED, requested)

    Тогда FSM должна:
      1) перейти в M_ALL_RED
      2) сохранить deferred_state
      3) применить deferred_state на следующем шаге (в tick)

    Примечание:
      В MANUAL режиме ALL_RED может быть "мгновенным" (без таймера),
      что упрощает поведение и делает переключение детерминированным.
    """
    if not is_manual_state(cur) or not is_manual_state(requested):
        # Если функция вызвана не в MANUAL контексте — не падаем,
        # просто возвращаем requested без отложенного перехода.
        return requested, None

    if manual_safe_switch_enabled(cfg) and is_conflicting_manual_switch(cur, requested):
        return StateID.M_ALL_RED, requested

    return requested, None

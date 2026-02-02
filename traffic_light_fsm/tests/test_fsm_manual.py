from __future__ import annotations

from pathlib import Path

from src.domain.events import Event, EventType, Mode
from src.domain.signals import OutputState
from src.fsm.machine import StateMachine
from src.fsm.states import StateID
from src.fsm.transitions import get_outputs
from src.services.config_loader import load_config


def _load_default_cfg():
    """
    Загрузить конфигурацию по умолчанию из config/config.json.

    Путь вычисляется относительно tests/:
      tests/ -> project_root/ -> config/config.json
    """
    root = Path(__file__).resolve().parents[1]
    return load_config(root / "config" / "config.json")


def _tick(sm: StateMachine, dt: float = 0.1) -> None:
    """
    Отправить событие TICK в FSM.

    Примечание:
      - dt должен быть > 0, это валидируется в Event.__post_init__
      - в MANUAL режиме тик используется для применения "отложенного" перехода
        после безопасного шага ALL_RED (manual_deferred)
    """
    sm.dispatch(Event(type=EventType.TICK, dt_sec=float(dt)))


def _set_mode(sm: StateMachine, mode: Mode) -> None:
    """
    Отправить в FSM команду смены режима (CMD_SET_MODE).
    """
    sm.dispatch(Event(type=EventType.CMD_SET_MODE, mode=mode))


def _manual_set(sm: StateMachine, state_id: StateID) -> None:
    """
    Отправить в FSM команду ручной установки состояния (CMD_MANUAL_SET).

    В payload передаётся строковое значение StateID, чтобы событие было
    отвязано от прямых импортов FSM в доменном слое.
    """
    sm.dispatch(Event(type=EventType.CMD_MANUAL_SET, manual_state=state_id.value))


def test_enter_manual_starts_in_all_red() -> None:
    """
    Проверка: при входе в MANUAL режим стартовое состояние должно быть M_ALL_RED.

    Ожидаем:
      - mode = MANUAL
      - state = M_ALL_RED
      - outputs = all_red()
      - warning отсутствует
    """
    cfg = _load_default_cfg()
    sm = StateMachine(cfg)

    _set_mode(sm, Mode.MANUAL)

    snap = sm.snapshot()
    assert snap.mode == Mode.MANUAL
    assert snap.state_id == StateID.M_ALL_RED.value
    assert snap.outputs == OutputState.all_red()
    assert snap.warning == ""


def test_manual_command_ignored_when_not_in_manual() -> None:
    """
    Проверка: ручная команда должна игнорироваться, если FSM не в MANUAL режиме.

    По умолчанию FSM стартует в NORMAL, поэтому:
      - mode должен остаться NORMAL
      - warning должен содержать информацию, что команда игнорирована
    """
    cfg = _load_default_cfg()
    sm = StateMachine(cfg)

    # FSM всё ещё в NORMAL, ручная команда должна быть отвергнута
    _manual_set(sm, StateID.M_NS_T_G)

    snap = sm.snapshot()
    assert snap.mode == Mode.NORMAL
    assert "ignored" in snap.warning.lower()
    assert "not in MANUAL" in snap.warning


def test_manual_switch_within_same_group_no_all_red() -> None:
    """
    Проверка: переход в MANUAL внутри одной логической группы не требует ALL_RED.

    Пример:
      - M_NS_T_G -> M_NS_T_Y
    Это один и тот же SignalGroup (NS_THROUGH), поэтому безопасная вставка ALL_RED не нужна.
    """
    cfg = _load_default_cfg()
    sm = StateMachine(cfg)

    _set_mode(sm, Mode.MANUAL)

    # Устанавливаем NS through green
    _manual_set(sm, StateID.M_NS_T_G)
    snap1 = sm.snapshot()
    assert snap1.mode == Mode.MANUAL
    assert snap1.state_id == StateID.M_NS_T_G.value
    assert snap1.outputs == get_outputs(StateID.M_NS_T_G)
    assert snap1.warning == ""

    # Переход в пределах той же группы: NS through green -> NS through yellow
    _manual_set(sm, StateID.M_NS_T_Y)
    snap2 = sm.snapshot()
    assert snap2.state_id == StateID.M_NS_T_Y.value
    assert snap2.outputs == get_outputs(StateID.M_NS_T_Y)
    assert snap2.warning == ""


def test_manual_conflicting_switch_goes_via_all_red_then_deferred_target() -> None:
    """
    Проверка: конфликтующий переход в MANUAL выполняется через ALL_RED с отложенной целью.

    Пример конфликтующего переключения:
      - M_NS_T_G (NS_THROUGH) -> M_EW_T_G (EW_THROUGH)

    Ожидаемая логика:
      1) команда переводит FSM в M_ALL_RED и сохраняет цель как deferred
      2) следующий TICK в MANUAL применяет deferred-состояние
    """
    cfg = _load_default_cfg()
    sm = StateMachine(cfg)

    _set_mode(sm, Mode.MANUAL)

    # Стартуем с NS through green
    _manual_set(sm, StateID.M_NS_T_G)
    snap1 = sm.snapshot()
    assert snap1.state_id == StateID.M_NS_T_G.value
    assert snap1.warning == ""

    # Переходим на EW through green (другая группа) -> ожидаем M_ALL_RED
    _manual_set(sm, StateID.M_EW_T_G)
    snap2 = sm.snapshot()
    assert snap2.mode == Mode.MANUAL
    assert snap2.state_id == StateID.M_ALL_RED.value
    assert snap2.outputs == OutputState.all_red()

    # FSM формирует предупреждение о безопасном переключении
    assert "Safe switch via ALL_RED" in snap2.warning

    # Следующий тик применяет отложенное состояние
    _tick(sm, 0.1)
    snap3 = sm.snapshot()
    assert snap3.state_id == StateID.M_EW_T_G.value
    assert snap3.outputs == get_outputs(StateID.M_EW_T_G)
    assert snap3.warning == ""

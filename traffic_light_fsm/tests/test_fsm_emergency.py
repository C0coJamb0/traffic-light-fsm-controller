from __future__ import annotations

from pathlib import Path

from src.domain.events import Event, EventType, Mode
from src.domain.signals import OutputState
from src.fsm.machine import StateMachine
from src.fsm.states import StateID
from src.fsm.transitions import get_duration_sec, get_outputs
from src.services.config_loader import load_config


def _load_default_cfg():
    """
    Загрузить конфигурацию по умолчанию из config/config.json.

    Путь вычисляется относительно tests/:
      tests/ -> project_root/ -> config/config.json
    """
    root = Path(__file__).resolve().parents[1]
    return load_config(root / "config" / "config.json")


def _tick(sm: StateMachine, dt: float) -> None:
    """
    Отправить в FSM событие "тик времени" (TICK) на dt секунд.

    Важно:
      - dt должен быть > 0 (это проверяется в Event.__post_init__)
      - tick уменьшает таймер текущего состояния и при истечении переводит FSM дальше
    """
    sm.dispatch(Event(type=EventType.TICK, dt_sec=float(dt)))


def _set_mode(sm: StateMachine, mode: Mode) -> None:
    """
    Отправить в FSM команду смены режима работы.

    Примеры режимов:
      - Mode.NORMAL
      - Mode.EMERGENCY
      - Mode.MANUAL
    """
    sm.dispatch(Event(type=EventType.CMD_SET_MODE, mode=mode))


def test_switch_to_emergency_enters_blink_on() -> None:
    """
    Проверка: при переходе в EMERGENCY FSM должна входить в E_BLINK_ON.

    Также проверяем:
      - корректность outputs (должны соответствовать спецификации состояния)
      - корректность таймера (blink_period)
      - отсутствие предупреждений (warning == "")
    """
    cfg = _load_default_cfg()
    sm = StateMachine(cfg)

    # Переключаем режим на EMERGENCY
    _set_mode(sm, Mode.EMERGENCY)

    snap = sm.snapshot()
    assert snap.mode == Mode.EMERGENCY
    assert snap.state_id == StateID.E_BLINK_ON.value

    # Выходы и таймер должны совпасть со спецификацией
    assert snap.outputs == get_outputs(StateID.E_BLINK_ON)
    assert snap.outputs == OutputState.emergency_blink(on=True)

    expected_dt = get_duration_sec(StateID.E_BLINK_ON, cfg)
    assert expected_dt > 0.0
    assert abs(snap.time_left_sec - expected_dt) < 1e-9

    # В аварийном режиме выходы должны быть безопасны
    assert snap.warning == ""


def test_emergency_blinks_on_off_on_with_blink_period() -> None:
    """
    Проверка: аварийный режим мигает с периодом blink_period.

    Ожидаемая последовательность:
      - старт: E_BLINK_ON (жёлтый включён)
      - после blink_period: E_BLINK_OFF (все сигналы "погашены")
      - после ещё одного blink_period: E_BLINK_ON
    """
    cfg = _load_default_cfg()
    sm = StateMachine(cfg)

    _set_mode(sm, Mode.EMERGENCY)

    blink_dt = get_duration_sec(StateID.E_BLINK_ON, cfg)
    assert blink_dt > 0.0

    # Стартовое состояние: ON
    snap0 = sm.snapshot()
    assert snap0.state_id == StateID.E_BLINK_ON.value
    assert snap0.outputs == OutputState.emergency_blink(on=True)
    assert snap0.warning == ""

    # После одного периода: OFF
    _tick(sm, blink_dt)
    snap1 = sm.snapshot()
    assert snap1.state_id == StateID.E_BLINK_OFF.value
    assert snap1.outputs == OutputState.emergency_blink(on=False)
    assert snap1.warning == ""

    # После второго периода: ON снова
    _tick(sm, blink_dt)
    snap2 = sm.snapshot()
    assert snap2.state_id == StateID.E_BLINK_ON.value
    assert snap2.outputs == OutputState.emergency_blink(on=True)
    assert snap2.warning == ""


def test_emergency_off_outputs_are_all_dark_and_safe() -> None:
    """
    Проверка: состояние E_BLINK_OFF соответствует "погашенным" сигналам (OFF),
    и при этом остаётся безопасным.

    В данной реализации E_BLINK_OFF — это не ALL_RED, а именно "всё погашено",
    что корректно для мигающего аварийного режима.
    """
    cfg = _load_default_cfg()
    sm = StateMachine(cfg)

    _set_mode(sm, Mode.EMERGENCY)

    blink_dt = get_duration_sec(StateID.E_BLINK_ON, cfg)

    # Переходим в OFF
    _tick(sm, blink_dt)
    snap = sm.snapshot()

    assert snap.mode == Mode.EMERGENCY
    assert snap.state_id == StateID.E_BLINK_OFF.value

    # OFF в аварийном режиме — это "всё погашено" (не ALL_RED)
    assert snap.outputs == OutputState.emergency_blink(on=False)

    # Должно оставаться безопасным (никаких конфликтующих зелёных и т.п.)
    assert snap.warning == ""

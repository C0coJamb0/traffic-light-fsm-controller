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
    Отправить событие "тик времени" (TICK) в FSM.

    dt:
      - длительность тика в секундах
      - должна быть > 0 (проверяется в Event.__post_init__)
    """
    sm.dispatch(Event(type=EventType.TICK, dt_sec=float(dt)))


def test_normal_starts_in_ns_through_green() -> None:
    """
    Проверка: FSM по умолчанию стартует в NORMAL режиме и в состоянии N_NS_T_G.

    Ожидаем:
      - mode = NORMAL
      - state = N_NS_T_G
      - outputs соответствуют спецификации состояния
      - warning отсутствует (в корректном конфиге стартовые выходы безопасны)
    """
    cfg = _load_default_cfg()
    sm = StateMachine(cfg)

    snap = sm.snapshot()
    assert snap.mode == Mode.NORMAL
    assert snap.state_id == StateID.N_NS_T_G.value

    # Выходы должны соответствовать спецификации состояния N_NS_T_G
    assert snap.outputs == get_outputs(StateID.N_NS_T_G)

    # В корректной конфигурации стартовое состояние не должно нарушать safety-инварианты
    assert snap.warning == ""


def test_normal_cycle_order_and_all_red_after_yellow() -> None:
    """
    Проверка: NORMAL режим проходит по фиксированному 12-фазному циклу и
    после каждой жёлтой фазы следует вставка ALL_RED.

    Проверяем сразу несколько инвариантов:
      - порядок состояний соответствует ожидаемому циклу
      - outputs каждого состояния совпадают со спецификацией (get_outputs)
      - все NORMAL состояния имеют длительность > 0
      - все ALL_RED состояния действительно выдают OutputState.all_red()
      - после любого *_Y следующее состояние начинается с "N_ALL_RED"
      - после полного прохода цикла FSM возвращается в стартовое состояние
    """
    cfg = _load_default_cfg()
    sm = StateMachine(cfg)

    # Ожидаемый 12-фазный цикл NORMAL
    cycle = [
        StateID.N_NS_T_G,
        StateID.N_NS_T_Y,
        StateID.N_ALL_RED_1,
        StateID.N_NS_L_G,
        StateID.N_NS_L_Y,
        StateID.N_ALL_RED_2,
        StateID.N_EW_T_G,
        StateID.N_EW_T_Y,
        StateID.N_ALL_RED_3,
        StateID.N_EW_L_G,
        StateID.N_EW_L_Y,
        StateID.N_ALL_RED_4,
    ]

    # Стартовое состояние должно совпадать с первым элементом цикла
    snap0 = sm.snapshot()
    assert snap0.state_id == cycle[0].value

    # Проходим по всему циклу и на каждом шаге проверяем переходы
    for i, cur in enumerate(cycle):
        snap = sm.snapshot()

        # FSM должна оставаться в NORMAL режиме
        assert snap.mode == Mode.NORMAL

        # Текущее состояние должно соответствовать ожидаемому
        assert snap.state_id == cur.value

        # Выходы должны соответствовать спецификации состояния
        assert snap.outputs == get_outputs(cur)

        # В корректных выходах предупреждения не ожидаются
        assert snap.warning == ""

        # Если это ALL_RED, выходы обязаны быть "всё красное"
        if cur.value.startswith("N_ALL_RED"):
            assert snap.outputs == OutputState.all_red()

        # Переход управляется таймером: делаем тик ровно на длительность состояния
        dt = get_duration_sec(cur, cfg)
        assert dt > 0.0  # NORMAL состояния должны быть таймируемыми

        _tick(sm, dt)

        # Ожидаем следующее состояние (с переходом по кругу)
        expected_next = cycle[(i + 1) % len(cycle)]
        snap_next = sm.snapshot()
        assert snap_next.state_id == expected_next.value

        # Дополнительный инвариант: после любой жёлтой фазы идёт ALL_RED
        if cur in (StateID.N_NS_T_Y, StateID.N_NS_L_Y, StateID.N_EW_T_Y, StateID.N_EW_L_Y):
            assert expected_next.value.startswith("N_ALL_RED")

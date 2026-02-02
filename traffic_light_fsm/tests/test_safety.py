from __future__ import annotations

from src.domain.safety import check_outputs
from src.domain.signals import ArrowColor, LightColor, OutputState, SignalHead


def _out(*, n: SignalHead, s: SignalHead, e: SignalHead, w: SignalHead) -> OutputState:
    """
    Вспомогательная функция для сборки OutputState с явным заданием всех 4 сигналов.

    Используется в тестах, чтобы вручную сконструировать различные комбинации:
      - корректные (безопасные)
      - некорректные (нарушающие инварианты)
    """
    return OutputState(north=n, south=s, east=e, west=w)


def test_safety_ok_all_red() -> None:
    """
    Проверка: состояние "всё красное" должно быть безопасным.
    """
    res = check_outputs(OutputState.all_red())
    assert res.ok
    assert res.message == ""


def test_safety_rejects_inconsistent_ns_axis() -> None:
    """
    Проверка: несогласованность по оси N/S должна отклоняться.

    Инвариант:
      - NORTH и SOUTH должны иметь одинаковые значения (main и left),
        т.к. это одна ось перекрёстка.
    """
    # NORTH != SOUTH должно быть отклонено
    out = _out(
        n=SignalHead(main=LightColor.GREEN, left=ArrowColor.OFF),
        s=SignalHead(main=LightColor.RED, left=ArrowColor.OFF),
        e=SignalHead(main=LightColor.RED, left=ArrowColor.OFF),
        w=SignalHead(main=LightColor.RED, left=ArrowColor.OFF),
    )
    res = check_outputs(out)
    assert not res.ok
    assert "NS axis" in res.message


def test_safety_rejects_inconsistent_ew_axis() -> None:
    """
    Проверка: несогласованность по оси E/W должна отклоняться.

    Инвариант:
      - EAST и WEST должны иметь одинаковые значения (main и left),
        т.к. это одна ось перекрёстка.
    """
    # EAST != WEST должно быть отклонено
    out = _out(
        n=SignalHead(main=LightColor.RED, left=ArrowColor.OFF),
        s=SignalHead(main=LightColor.RED, left=ArrowColor.OFF),
        e=SignalHead(main=LightColor.GREEN, left=ArrowColor.OFF),
        w=SignalHead(main=LightColor.RED, left=ArrowColor.OFF),
    )
    res = check_outputs(out)
    assert not res.ok
    assert "EW axis" in res.message


def test_safety_rejects_protected_left_violation_ns() -> None:
    """
    Проверка: правило защищённого левого поворота (protected-left) на оси N/S.

    Инвариант:
      - если стрелка LEFT активна (не OFF), то основной сигнал MAIN на этой оси
        обязан быть RED (стрелка работает только при красном основном).
    """
    # Нарушение: LEFT активна, но MAIN не RED
    out = _out(
        n=SignalHead(main=LightColor.GREEN, left=ArrowColor.GREEN),
        s=SignalHead(main=LightColor.GREEN, left=ArrowColor.GREEN),
        e=SignalHead(main=LightColor.RED, left=ArrowColor.OFF),
        w=SignalHead(main=LightColor.RED, left=ArrowColor.OFF),
    )
    res = check_outputs(out)
    assert not res.ok
    assert "LEFT arrow active" in res.message


def test_safety_rejects_multiple_green_movements() -> None:
    """
    Проверка: одновременное включение зелёного на конфликтующих направлениях запрещено.

    Инвариант:
      - не допускается, чтобы одновременно были "зелёные" движения:
        NS_THROUGH и EW_THROUGH (или сочетания с левыми стрелками)
    """
    # Конфликт: NS main GREEN и EW main GREEN одновременно
    out = _out(
        n=SignalHead(main=LightColor.GREEN, left=ArrowColor.OFF),
        s=SignalHead(main=LightColor.GREEN, left=ArrowColor.OFF),
        e=SignalHead(main=LightColor.GREEN, left=ArrowColor.OFF),
        w=SignalHead(main=LightColor.GREEN, left=ArrowColor.OFF),
    )
    res = check_outputs(out)
    assert not res.ok
    assert "multiple GREEN" in res.message


def test_safety_ok_for_left_arrow_when_main_is_red() -> None:
    """
    Проверка: защищённая стрелка налево может гореть зелёным,
    если основной сигнал при этом красный.

    Это корректный режим для protected-left фазы.
    """
    out = _out(
        n=SignalHead(main=LightColor.RED, left=ArrowColor.GREEN),
        s=SignalHead(main=LightColor.RED, left=ArrowColor.GREEN),
        e=SignalHead(main=LightColor.RED, left=ArrowColor.OFF),
        w=SignalHead(main=LightColor.RED, left=ArrowColor.OFF),
    )
    res = check_outputs(out)
    assert res.ok


def test_safety_ok_for_emergency_blink_outputs() -> None:
    """
    Проверка: выходы аварийного режима мигания (EMERGENCY blink) должны быть безопасными.

    В аварийном режиме:
      - либо все стороны показывают жёлтый (blink ON)
      - либо все погашены (blink OFF)
    Это не должно создавать конфликтующих "зелёных" движений.
    """
    res_on = check_outputs(OutputState.emergency_blink(on=True))
    assert res_on.ok

    res_off = check_outputs(OutputState.emergency_blink(on=False))
    assert res_off.ok

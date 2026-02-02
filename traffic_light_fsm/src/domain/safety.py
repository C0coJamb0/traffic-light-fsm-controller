from __future__ import annotations

from dataclasses import dataclass

from src.domain.signals import ArrowColor, LightColor, OutputState


@dataclass(frozen=True, slots=True)
class SafetyResult:
    """
    Результат проверки безопасности выходных сигналов.

    ok       — признак того, что состояние допустимо с точки зрения safety-инвариантов
    message  — текстовое описание нарушения (пустое, если ok == True)
    """
    ok: bool
    message: str = ""


def check_outputs(out: OutputState) -> SafetyResult:
    """
    Проверка инвариантов безопасности для выходных сигналов светофора.

    Функция используется для контроля того, что FSM не формирует
    опасных или логически некорректных комбинаций сигналов.

    Проверяемые правила:
      1) Симметрия осей:
         - NORTH и SOUTH должны иметь одинаковые сигналы
         - EAST и WEST должны иметь одинаковые сигналы

      2) Защищённый поворот налево:
         - если стрелка налево активна, основной сигнал на этой оси
           обязан быть КРАСНЫМ

      3) Взаимоисключение зелёных направлений:
         - одновременно может быть активно не более одного
           "зелёного движения" (прямо или налево)
    """

    #
    # Проверка согласованности оси Север–Юг
    #
    if out.north.main != out.south.main or out.north.left != out.south.left:
        return SafetyResult(False, "Inconsistent outputs on NS axis: NORTH != SOUTH")

    #
    # Проверка согласованности оси Восток–Запад
    #
    if out.east.main != out.west.main or out.east.left != out.west.left:
        return SafetyResult(False, "Inconsistent outputs on EW axis: EAST != WEST")

    #
    # Правило защищённого левого поворота (Север–Юг)
    #
    ns_left_active = (
        out.north.left != ArrowColor.OFF
        or out.south.left != ArrowColor.OFF
    )
    if ns_left_active and out.north.main != LightColor.RED:
        return SafetyResult(False, "Invalid NS: LEFT arrow active while MAIN is not RED")

    #
    # Правило защищённого левого поворота (Восток–Запад)
    #
    ew_left_active = (
        out.east.left != ArrowColor.OFF
        or out.west.left != ArrowColor.OFF
    )
    if ew_left_active and out.east.main != LightColor.RED:
        return SafetyResult(False, "Invalid EW: LEFT arrow active while MAIN is not RED")

    #
    # Проверка конфликтов зелёных направлений
    #
    ns_main_green = out.north.main == LightColor.GREEN
    ew_main_green = out.east.main == LightColor.GREEN
    ns_left_green = out.north.left == ArrowColor.GREEN
    ew_left_green = out.east.left == ArrowColor.GREEN

    # Список активных (зелёных) движений
    active = [
        name for name, is_on in [
            ("NS_THROUGH", ns_main_green),
            ("EW_THROUGH", ew_main_green),
            ("NS_LEFT", ns_left_green),
            ("EW_LEFT", ew_left_green),
        ]
        if is_on
    ]

    # Одновременно допускается только одно зелёное направление
    if len(active) > 1:
        return SafetyResult(
            False,
            f"Conflict: multiple GREEN movements active: {', '.join(active)}"
        )

    # Если все проверки пройдены — состояние безопасно
    return SafetyResult(True, "")

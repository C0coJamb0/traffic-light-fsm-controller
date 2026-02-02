from __future__ import annotations

from enum import Enum

from .signals import ArrowColor, LightColor, OutputState


class Movement(str, Enum):
    """
    Допустимые направления движения транспорта.

    Этот слой носит информационный характер:
      - используется для UI, документации и визуализации,
      - не управляет напрямую FSM, а выводится из текущих выходных сигналов.

    Обозначения:
      NS_* — движение по оси Север–Юг
      EW_* — движение по оси Восток–Запад
    """

    NS_STRAIGHT = "NS_STRAIGHT"  # движение прямо Север–Юг
    NS_RIGHT = "NS_RIGHT"        # поворот направо Север–Юг
    NS_LEFT = "NS_LEFT"          # поворот налево Север–Юг

    EW_STRAIGHT = "EW_STRAIGHT"  # движение прямо Восток–Запад
    EW_RIGHT = "EW_RIGHT"        # поворот направо Восток–Запад
    EW_LEFT = "EW_LEFT"          # поворот налево Восток–Запад


def derive_permissions(outputs: OutputState) -> tuple[Movement, ...]:
    """
    Определить разрешённые направления движения на основе текущих выходных сигналов.

    Функция анализирует состояние светофоров и стрелок и возвращает
    кортеж разрешённых направлений движения.

    Упрощения и допущения (явно задокументированы):
      - Поворот направо разрешён, если основной сигнал на оси горит ЗЕЛЁНЫМ.
      - Поворот налево разрешён только при ЗЕЛЁНОЙ стрелке налево.
      - Поворот направо на красный не моделируется.
      - ЖЁЛТЫЙ сигнал считается переходным и не даёт разрешения на движение.
    """
    allowed: list[Movement] = []

    # Зелёный основной сигнал по оси Север–Юг
    ns_main_green = (
        outputs.north.main == LightColor.GREEN
        or outputs.south.main == LightColor.GREEN
    )

    # Зелёный основной сигнал по оси Восток–Запад
    ew_main_green = (
        outputs.east.main == LightColor.GREEN
        or outputs.west.main == LightColor.GREEN
    )

    # Зелёная стрелка налево по оси Север–Юг
    ns_left_green = (
        outputs.north.left == ArrowColor.GREEN
        or outputs.south.left == ArrowColor.GREEN
    )

    # Зелёная стрелка налево по оси Восток–Запад
    ew_left_green = (
        outputs.east.left == ArrowColor.GREEN
        or outputs.west.left == ArrowColor.GREEN
    )

    # Если основной сигнал Север–Юг зелёный — разрешаем движение прямо и направо
    if ns_main_green:
        allowed.extend([Movement.NS_STRAIGHT, Movement.NS_RIGHT])

    # Если основной сигнал Восток–Запад зелёный — разрешаем движение прямо и направо
    if ew_main_green:
        allowed.extend([Movement.EW_STRAIGHT, Movement.EW_RIGHT])

    # Если зелёная стрелка налево Север–Юг — разрешаем поворот налево
    if ns_left_green:
        allowed.append(Movement.NS_LEFT)

    # Если зелёная стрелка налево Восток–Запад — разрешаем поворот налево
    if ew_left_green:
        allowed.append(Movement.EW_LEFT)

    return tuple(allowed)

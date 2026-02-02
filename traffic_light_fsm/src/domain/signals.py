from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Side(str, Enum):
    """
    Стороны перекрёстка (подходы).

    Используются для обозначения направления, с какой стороны
    транспорт подъезжает к перекрёстку.
    """
    NORTH = "NORTH"
    SOUTH = "SOUTH"
    EAST = "EAST"
    WEST = "WEST"


class LightColor(str, Enum):
    """
    Цвет основного (круглого) сигнала светофора.

    OFF используется для фазы "мигания" в аварийном режиме,
    когда лампа должна быть выключена.
    """
    RED = "RED"
    YELLOW = "YELLOW"
    GREEN = "GREEN"
    OFF = "OFF"  # используется в EMERGENCY для фазы "выкл" при мигании


class ArrowColor(str, Enum):
    """
    Цвет стрелки поворота налево (отдельный канал).

    OFF — стрелка выключена.
    GREEN/YELLOW — активная индикация для защищённого левого поворота.
    """
    OFF = "OFF"
    GREEN = "GREEN"
    YELLOW = "YELLOW"


class SignalGroup(str, Enum):
    """
    Логические группы управления сигналами (каналы управления движениями).

    THROUGH — прямое движение / поворот направо (основной сигнал)
    LEFT    — защищённый левый поворот (стрелка налево)

    Группы описывают не конкретную сторону, а ось перекрёстка:
      - NS_* : Север–Юг
      - EW_* : Восток–Запад
    """
    NS_THROUGH = "NS_THROUGH"
    NS_LEFT = "NS_LEFT"
    EW_THROUGH = "EW_THROUGH"
    EW_LEFT = "EW_LEFT"


@dataclass(frozen=True, slots=True)
class SignalHead:
    """
    Одна "головка" светофора для одного подхода (стороны).

    main — основной круглый сигнал (красный/жёлтый/зелёный/выкл)
    left — стрелка налево (по умолчанию выключена)
    """
    main: LightColor
    left: ArrowColor = ArrowColor.OFF

    def as_text(self) -> str:
        """
        Текстовое представление сигналов для логов/CLI.

        Примеры:
          - "GREEN"
          - "RED + L:GREEN" (если стрелка налево включена)
        """
        if self.left == ArrowColor.OFF:
            return self.main.value
        return f"{self.main.value} + L:{self.left.value}"


@dataclass(frozen=True, slots=True)
class OutputState:
    """
    Выходные сигналы контроллера для 4-стороннего перекрёстка.

    Содержит набор SignalHead для всех четырёх подходов:
      - north, south, east, west
    """
    north: SignalHead
    south: SignalHead
    east: SignalHead
    west: SignalHead

    def as_text(self) -> str:
        """
        Компактное строковое представление состояния всех подходов.

        Формат:
          N=... | S=... | E=... | W=...
        """
        return (
            f"N={self.north.as_text()} | "
            f"S={self.south.as_text()} | "
            f"E={self.east.as_text()} | "
            f"W={self.west.as_text()}"
        )

    @staticmethod
    def all_red() -> "OutputState":
        """
        Служебное состояние: все направления красные, стрелки выключены.

        Используется как базовое безопасное состояние.
        """
        h = SignalHead(main=LightColor.RED, left=ArrowColor.OFF)
        return OutputState(north=h, south=h, east=h, west=h)

    @staticmethod
    def emergency_blink(on: bool) -> "OutputState":
        """
        Служебное состояние для аварийного режима: мигающий жёлтый.

        on=True  -> жёлтый включён
        on=False -> лампа выключена (OFF)

        Стрелки всегда выключены.
        """
        main = LightColor.YELLOW if on else LightColor.OFF
        h = SignalHead(main=main, left=ArrowColor.OFF)
        return OutputState(north=h, south=h, east=h, west=h)

    @staticmethod
    def from_axes(ns: LightColor, ew: LightColor) -> "OutputState":
        """
        Вспомогательный метод для старой (двухосевой) модели без стрелок.

        Смысл:
          - по оси Север–Юг выставляется основной сигнал ns
          - по оси Восток–Запад выставляется основной сигнал ew
          - стрелки налево отключены

        Замечание:
          В рамках данного FSM обычно предполагается, что одновременно
          только одна ось может быть "не красной" (для исключения конфликтов).
        """
        return OutputState(
            north=SignalHead(main=ns, left=ArrowColor.OFF),
            south=SignalHead(main=ns, left=ArrowColor.OFF),
            east=SignalHead(main=ew, left=ArrowColor.OFF),
            west=SignalHead(main=ew, left=ArrowColor.OFF),
        )

    @staticmethod
    def from_group(
        group: SignalGroup,
        *,
        through_main: LightColor | None = None,
        left_arrow: ArrowColor | None = None,
    ) -> "OutputState":
        """
        Построить OutputState из одной активной логической группы (SignalGroup).

        Правила формирования:
          - База всегда ALL_RED (везде main=RED, left=OFF)
          - THROUGH-группа:
              * на соответствующей оси (NS или EW) выставляется through_main
              * стрелки выключены
          - LEFT-группа:
              * на соответствующей оси включается стрелка left_arrow
              * основной сигнал остаётся RED (защищённый левый поворот)

        Ограничение:
          Нельзя одновременно передавать through_main и left_arrow —
          активной может быть только одна логическая группа управления.
        """
        if through_main is not None and left_arrow is not None:
            raise ValueError("Provide only one of through_main or left_arrow")

        # Начинаем с безопасного состояния: всё красное
        out = OutputState.all_red()

        def set_ns(main: LightColor = LightColor.RED, left: ArrowColor = ArrowColor.OFF) -> OutputState:
            """
            Вернуть новое состояние, изменив только ось Север–Юг,
            а ось Восток–Запад оставить как в текущем out.
            """
            return OutputState(
                north=SignalHead(main=main, left=left),
                south=SignalHead(main=main, left=left),
                east=out.east,
                west=out.west,
            )

        def set_ew(main: LightColor = LightColor.RED, left: ArrowColor = ArrowColor.OFF) -> OutputState:
            """
            Вернуть новое состояние, изменив только ось Восток–Запад,
            а ось Север–Юг оставить как в текущем out.
            """
            return OutputState(
                north=out.north,
                south=out.south,
                east=SignalHead(main=main, left=left),
                west=SignalHead(main=main, left=left),
            )

        #
        # Прямо/направо по оси Север–Юг
        #
        if group == SignalGroup.NS_THROUGH:
            if through_main is None:
                raise ValueError("NS_THROUGH requires through_main")
            return set_ns(main=through_main, left=ArrowColor.OFF)

        #
        # Прямо/направо по оси Восток–Запад
        #
        if group == SignalGroup.EW_THROUGH:
            if through_main is None:
                raise ValueError("EW_THROUGH requires through_main")
            return set_ew(main=through_main, left=ArrowColor.OFF)

        #
        # Защищённый левый поворот по оси Север–Юг
        #
        if group == SignalGroup.NS_LEFT:
            if left_arrow is None:
                raise ValueError("NS_LEFT requires left_arrow")
            return set_ns(main=LightColor.RED, left=left_arrow)

        #
        # Защищённый левый поворот по оси Восток–Запад
        #
        if group == SignalGroup.EW_LEFT:
            if left_arrow is None:
                raise ValueError("EW_LEFT requires left_arrow")
            return set_ew(main=LightColor.RED, left=left_arrow)

        # Если сюда дошли — группа неизвестна
        raise ValueError(f"Unknown group: {group}")

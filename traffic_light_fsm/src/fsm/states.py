from __future__ import annotations

from enum import Enum

from src.domain.events import Mode


class StateID(str, Enum):
    """
    Идентификаторы состояний конечного автомата (FSM).

    Состояния сгруппированы по режимам:
      - NORMAL     — автоматический 12-фазный цикл
      - EMERGENCY  — аварийный режим (мигающий жёлтый)
      - MANUAL     — ручное управление оператором

    Соглашение по именованию:
      - Префикс N_ / E_ / M_ указывает на режим
      - NS / EW    — ось движения (Север–Юг / Восток–Запад)
      - T / L      — тип движения (Through / Left)
      - G / Y      — цвет сигнала (Green / Yellow)
      - ALL_RED    — защитная фаза "всё красное"
    """

    # ----------------
    # NORMAL (12 фаз)
    # ----------------
    N_NS_T_G = "N_NS_T_G"       # Север–Юг прямо: зелёный
    N_NS_T_Y = "N_NS_T_Y"       # Север–Юг прямо: жёлтый
    N_ALL_RED_1 = "N_ALL_RED_1" # Защитная фаза "всё красное" (после NS_T)

    N_NS_L_G = "N_NS_L_G"       # Север–Юг налево: зелёный
    N_NS_L_Y = "N_NS_L_Y"       # Север–Юг налево: жёлтый
    N_ALL_RED_2 = "N_ALL_RED_2" # Защитная фаза "всё красное" (после NS_L)

    N_EW_T_G = "N_EW_T_G"       # Восток–Запад прямо: зелёный
    N_EW_T_Y = "N_EW_T_Y"       # Восток–Запад прямо: жёлтый
    N_ALL_RED_3 = "N_ALL_RED_3" # Защитная фаза "всё красное" (после EW_T)

    N_EW_L_G = "N_EW_L_G"       # Восток–Запад налево: зелёный
    N_EW_L_Y = "N_EW_L_Y"       # Восток–Запад налево: жёлтый
    N_ALL_RED_4 = "N_ALL_RED_4" # Защитная фаза "всё красное" (после EW_L)

    # ----------
    # EMERGENCY
    # ----------
    E_BLINK_ON = "E_BLINK_ON"   # Аварийный режим: жёлтый включён
    E_BLINK_OFF = "E_BLINK_OFF" # Аварийный режим: жёлтый выключён

    # --------
    # MANUAL
    # --------
    M_ALL_RED = "M_ALL_RED"     # Ручной режим: все сигналы красные

    M_NS_T_G = "M_NS_T_G"       # Ручной режим: Север–Юг прямо, зелёный
    M_NS_T_Y = "M_NS_T_Y"       # Ручной режим: Север–Юг прямо, жёлтый
    M_NS_L_G = "M_NS_L_G"       # Ручной режим: Север–Юг налево, зелёный
    M_NS_L_Y = "M_NS_L_Y"       # Ручной режим: Север–Юг налево, жёлтый

    M_EW_T_G = "M_EW_T_G"       # Ручной режим: Восток–Запад прямо, зелёный
    M_EW_T_Y = "M_EW_T_Y"       # Ручной режим: Восток–Запад прямо, жёлтый
    M_EW_L_G = "M_EW_L_G"       # Ручной режим: Восток–Запад налево, зелёный
    M_EW_L_Y = "M_EW_L_Y"       # Ручной режим: Восток–Запад налево, жёлтый

    @property
    def mode(self) -> Mode:
        """
        Определить режим работы по идентификатору состояния.

        Используется соглашение:
          - "N_*" -> NORMAL
          - "E_*" -> EMERGENCY
          - "M_*" -> MANUAL
        """
        if self.value.startswith("N_"):
            return Mode.NORMAL
        if self.value.startswith("E_"):
            return Mode.EMERGENCY
        if self.value.startswith("M_"):
            return Mode.MANUAL
        raise ValueError(f"Cannot infer mode from state_id: {self.value}")

    def is_normal(self) -> bool:
        """
        Проверка: относится ли состояние к NORMAL режиму.
        """
        return self.mode == Mode.NORMAL

    def is_emergency(self) -> bool:
        """
        Проверка: относится ли состояние к EMERGENCY режиму.
        """
        return self.mode == Mode.EMERGENCY

    def is_manual(self) -> bool:
        """
        Проверка: относится ли состояние к MANUAL режиму.
        """
        return self.mode == Mode.MANUAL

from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from typing import Optional
from collections import deque
from datetime import datetime

from src.controller.controller import TrafficController
from src.controller.runner import ControllerRunner
from src.domain.events import Mode
from src.domain.snapshot import Snapshot
from src.domain.signals import ArrowColor, LightColor
from src.fsm.states import StateID


@dataclass(slots=True)
class TkUIConfig:
    """
    Конфигурация окна Tkinter UI.

    title  — заголовок окна
    width  — ширина окна
    height — высота окна
    """
    title: str = "Контроллер светофора (FSM)"
    width: int = 820
    height: int = 1200


class TkTrafficLightUI:
    """
    Графический интерфейс (Tkinter) для управления и отображения светофора на перекрёстке.

    Возможности UI:
      - Отображение 4 сторон перекрёстка: NORTH / SOUTH / EAST / WEST
      - Для каждой стороны показываются:
          * MAIN — основной круглый сигнал (RED/YELLOW/GREEN/OFF)
          * LEFT — защищённая стрелка налево (OFF/GREEN/YELLOW)
      - Управление режимами:
          * NORMAL / EMERGENCY / MANUAL
      - Управление в MANUAL режиме:
          * выбор конкретного состояния FSM через кнопки
      - Отображение статуса безопасности (warning), разрешённых движений (allowed),
        последнего события (last_event)
      - Мини-журнал событий (последние N строк) с защитой от "спама" одинаковыми строками
    """

    def __init__(
        self,
        root: tk.Tk,
        controller: TrafficController,
        runner: ControllerRunner,
        cfg: Optional[TkUIConfig] = None,
        logger=None,
    ) -> None:
        # Ссылки на внешние компоненты
        self.root = root
        self.controller = controller
        self.runner = runner
        self.ui_cfg = cfg or TkUIConfig()
        self.log = logger

        #
        # Настройка окна
        #
        self.root.title(self.ui_cfg.title)
        self.root.geometry(f"{self.ui_cfg.width}x{self.ui_cfg.height}")
        self.root.resizable(True, True)
        self.root.minsize(self.ui_cfg.width, self.ui_cfg.height)

        #
        # Переменные UI (StringVar)
        #
        # Текущие значения режима/состояния/таймера
        self.var_mode = tk.StringVar(value="-")
        self.var_state = tk.StringVar(value="-")
        self.var_timer = tk.StringVar(value="-")

        # Строка статуса (безопасность/предупреждения/allowed/last_event)
        self.var_status = tk.StringVar(value="")

        #
        # Мини-журнал событий (последние N строк)
        #
        self._event_log = deque(maxlen=12)
        self._last_log_line: str = ""

        #
        # Переменные отображения сигналов по сторонам
        #
        # NORTH
        self.var_n_main = tk.StringVar(value="MAIN: -")
        self.var_n_left = tk.StringVar(value="LEFT: -")

        # SOUTH
        self.var_s_main = tk.StringVar(value="MAIN: -")
        self.var_s_left = tk.StringVar(value="LEFT: -")

        # EAST
        self.var_e_main = tk.StringVar(value="MAIN: -")
        self.var_e_left = tk.StringVar(value="LEFT: -")

        # WEST
        self.var_w_main = tk.StringVar(value="MAIN: -")
        self.var_w_left = tk.StringVar(value="LEFT: -")

        #
        # Построение UI
        #
        self._build_header()
        self._build_cross()
        self._build_controls()
        self._build_status()

        # Корректное завершение: останов runner и закрытие окна
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------------- Построение UI ----------------

    def _build_header(self) -> None:
        """
        Шапка окна:
          - заголовок
          - отображение текущих Mode / State / таймера
        """
        frm = tk.Frame(self.root, padx=12, pady=10)
        frm.pack(fill="x")

        title = tk.Label(frm, text="Контроллер светофора (FSM)", font=("Arial", 16, "bold"))
        title.pack(anchor="w")

        line = tk.Frame(frm)
        line.pack(fill="x", pady=(8, 0))

        tk.Label(line, text="Режим:", font=("Arial", 11, "bold")).grid(row=0, column=0, sticky="w")
        tk.Label(line, textvariable=self.var_mode, font=("Arial", 11)).grid(row=0, column=1, sticky="w", padx=(6, 18))

        tk.Label(line, text="Состояние:", font=("Arial", 11, "bold")).grid(row=0, column=2, sticky="w")
        tk.Label(line, textvariable=self.var_state, font=("Arial", 11)).grid(row=0, column=3, sticky="w", padx=(6, 18))

        tk.Label(line, text="Осталось времени:", font=("Arial", 11, "bold")).grid(row=0, column=4, sticky="w")
        tk.Label(line, textvariable=self.var_timer, font=("Arial", 11)).grid(row=0, column=5, sticky="w", padx=(6, 0))

    def _build_cross(self) -> None:
        """
        Отрисовка "схемы" перекрёстка в виде 3x3 сетки:

                 [ NORTH ]
        [ WEST ] [ center ] [ EAST ]
                 [ SOUTH ]

        Для каждой стороны создаётся панель с MAIN и LEFT индикаторами.
        """
        frm = tk.Frame(self.root, padx=12, pady=6)
        frm.pack(fill="x")

        grid = tk.Frame(frm)
        grid.pack(fill="x")

        grid.grid_columnconfigure(0, weight=1)
        grid.grid_columnconfigure(1, weight=1)
        grid.grid_columnconfigure(2, weight=1)

        #
        # NORTH (row 0, col 1)
        #
        self.n_box, self.n_main_label, self.n_left_label = self._make_side_panel(
            parent=grid,
            title="NORTH",
            main_var=self.var_n_main,
            left_var=self.var_n_left,
        )
        self.n_box.grid(row=0, column=1, padx=6, pady=6, sticky="nsew")

        #
        # WEST (row 1, col 0)
        #
        self.w_box, self.w_main_label, self.w_left_label = self._make_side_panel(
            parent=grid,
            title="WEST",
            main_var=self.var_w_main,
            left_var=self.var_w_left,
        )
        self.w_box.grid(row=1, column=0, padx=6, pady=6, sticky="nsew")

        #
        # CENTER (row 1, col 1)
        #
        center = tk.LabelFrame(grid, text="Перекрёсток", padx=10, pady=10)
        center.grid(row=1, column=1, padx=6, pady=6, sticky="nsew")
        tk.Label(center, text="Схема перекрёстка\n(4 стороны + левые стрелки)", font=("Arial", 10)).pack()

        #
        # EAST (row 1, col 2)
        #
        self.e_box, self.e_main_label, self.e_left_label = self._make_side_panel(
            parent=grid,
            title="EAST",
            main_var=self.var_e_main,
            left_var=self.var_e_left,
        )
        self.e_box.grid(row=1, column=2, padx=6, pady=6, sticky="nsew")

        #
        # SOUTH (row 2, col 1)
        #
        self.s_box, self.s_main_label, self.s_left_label = self._make_side_panel(
            parent=grid,
            title="SOUTH",
            main_var=self.var_s_main,
            left_var=self.var_s_left,
        )
        self.s_box.grid(row=2, column=1, padx=6, pady=6, sticky="nsew")

        # Подсказки по смыслу индикаторов
        hint = tk.Label(
            frm,
            text="MAIN показывает основной круглый сигнал. LEFT показывает защищённую стрелку налево.",
            font=("Arial", 9),
        )
        hint.pack(anchor="w", pady=(6, 0))

        hint2 = tk.Label(
            frm,
            text="Примечание: поворот направо разрешён, когда MAIN = GREEN.",
            font=("Arial", 9),
        )
        hint2.pack(anchor="w", pady=(2, 0))

    def _make_side_panel(self, parent: tk.Widget, title: str, main_var: tk.StringVar, left_var: tk.StringVar):
        """
        Создать панель одной стороны перекрёстка (NORTH/WEST/EAST/SOUTH).

        На панели отображаются:
          - MAIN (крупнее)
          - LEFT (стрелка налево)
        """
        box = tk.LabelFrame(parent, text=title, padx=10, pady=10)

        main_lbl = tk.Label(box, textvariable=main_var, font=("Arial", 14, "bold"), width=18, anchor="w")
        main_lbl.pack(pady=(4, 6), fill="x")

        left_lbl = tk.Label(box, textvariable=left_var, font=("Arial", 12, "bold"), width=18, anchor="w")
        left_lbl.pack(pady=(0, 4), fill="x")

        return box, main_lbl, left_lbl

    def _build_controls(self) -> None:
        """
        Блок управления:
          - кнопки режимов NORMAL/EMERGENCY/MANUAL
          - кнопки ручного выбора состояний FSM (используются в MANUAL режиме)
        """
        frm = tk.Frame(self.root, padx=12, pady=8)
        frm.pack(fill="x")

        #
        # Кнопки режимов
        #
        mode_box = tk.LabelFrame(frm, text="Режим", padx=10, pady=10)
        mode_box.pack(fill="x")

        row = tk.Frame(mode_box)
        row.pack(fill="x")

        tk.Button(
            row,
            text="НОРМАЛЬНЫЙ",
            width=12,
            command=lambda: self._cmd_set_mode(Mode.NORMAL),
        ).pack(side="left", padx=(0, 8))

        tk.Button(
            row,
            text="ЭКСТРЕННЫЙ",
            width=12,
            command=lambda: self._cmd_set_mode(Mode.EMERGENCY),
        ).pack(side="left", padx=(0, 8))

        tk.Button(
            row,
            text="РУЧНОЙ",
            width=12,
            command=lambda: self._cmd_set_mode(Mode.MANUAL),
        ).pack(side="left")

        #
        # Ручные кнопки состояний FSM
        #
        manual_box = tk.LabelFrame(frm, text="Ручной режим (выбор состояний FSM)", padx=10, pady=10)
        manual_box.pack(fill="x", pady=(10, 0))

        r1 = tk.Frame(manual_box)
        r1.pack(fill="x")

        tk.Button(r1, text="ALL RED", width=12, command=lambda: self._cmd_manual(StateID.M_ALL_RED)).pack(side="left", padx=(0, 8))
        tk.Button(r1, text="NS T GREEN", width=12, command=lambda: self._cmd_manual(StateID.M_NS_T_G)).pack(side="left", padx=(0, 8))
        tk.Button(r1, text="NS T YELLOW", width=12, command=lambda: self._cmd_manual(StateID.M_NS_T_Y)).pack(side="left")

        r2 = tk.Frame(manual_box)
        r2.pack(fill="x", pady=(8, 0))
        tk.Button(r2, text="NS L GREEN", width=12, command=lambda: self._cmd_manual(StateID.M_NS_L_G)).pack(side="left", padx=(0, 8))
        tk.Button(r2, text="NS L YELLOW", width=12, command=lambda: self._cmd_manual(StateID.M_NS_L_Y)).pack(side="left", padx=(0, 8))
        tk.Button(r2, text="EW T GREEN", width=12, command=lambda: self._cmd_manual(StateID.M_EW_T_G)).pack(side="left")

        r3 = tk.Frame(manual_box)
        r3.pack(fill="x", pady=(8, 0))
        tk.Button(r3, text="EW T YELLOW", width=12, command=lambda: self._cmd_manual(StateID.M_EW_T_Y)).pack(side="left", padx=(0, 8))
        tk.Button(r3, text="EW L GREEN", width=12, command=lambda: self._cmd_manual(StateID.M_EW_L_G)).pack(side="left", padx=(0, 8))
        tk.Button(r3, text="EW L YELLOW", width=12, command=lambda: self._cmd_manual(StateID.M_EW_L_Y)).pack(side="left")

    def _build_status(self) -> None:
        """
        Нижняя часть окна:
          - блок статуса (warning / allowed / last_event)
          - текстовый мини-журнал событий
          - кнопки управления журналом (очистить/скопировать)
        """
        frm = tk.Frame(self.root, padx=12, pady=8)
        frm.pack(fill="both", expand=True)

        status = tk.LabelFrame(frm, text="Статус", padx=5, pady=5)
        status.pack(fill="both", expand=True)

        self.status_label = tk.Label(
            status,
            textvariable=self.var_status,
            font=("Arial", 10),
            justify="left",
            anchor="w",
        )
        self.status_label.pack(fill="both", expand=True)

        log_box = tk.LabelFrame(frm, text="Журнал событий (последние 12)", padx=10, pady=10)
        log_box.pack(fill="both", expand=True, pady=(10, 0))

        self.txt_log = tk.Text(log_box, height=8, wrap="none")
        self.txt_log.pack(fill="both", expand=True)

        btn_row = tk.Frame(log_box)
        btn_row.pack(fill="x", pady=(8, 0))

        tk.Button(btn_row, text="Очистить лог", width=12, command=self._cmd_clear_log).pack(side="left", padx=(0, 8))
        tk.Button(btn_row, text="Копировать лог", width=16, command=self._cmd_copy_log).pack(side="left")

        # По умолчанию текстовое поле read-only
        self.txt_log.config(state="disabled")

    # ---------------- Интеграция с runner ----------------

    def start(self) -> None:
        """
        Запуск цикла обновлений UI от runner.

        Runner периодически вызывает controller.tick(), формирует Snapshot
        и передаёт его в callback on_update (в данном UI это on_snapshot).
        """
        self.runner.on_update = self.on_snapshot
        self.runner.start()
        self._schedule_next_step()

    def _schedule_next_step(self) -> None:
        """
        Планирование следующего шага runner через Tkinter after().

        Здесь используется схема:
          - runner.step() делает один "тик"
          - root.after(...) планирует следующий вызов через next_delay_ms()
        """
        if not self.runner.is_running():
            return
        self.runner.step()
        self.root.after(self.runner.next_delay_ms(), self._schedule_next_step)

    # ---------------- Отрисовка Snapshot ----------------

    def on_snapshot(self, snap: Snapshot) -> None:
        """
        Отрисовать снимок состояния (Snapshot) в UI.

        Обновляется:
          - режим, состояние, таймер
          - сигналы по сторонам (MAIN/LEFT)
          - статус безопасности/allowed/last_event
          - мини-журнал событий
        """
        # Основные поля
        self.var_mode.set(snap.mode.value)
        self.var_state.set(snap.state_id)
        self.var_timer.set(f"{snap.time_left_sec:.2f}s")

        out = snap.outputs

        # Обновляем отображение сигналов по сторонам
        self._set_side("N", out.north.main, out.north.left, self.var_n_main, self.var_n_left, self.n_main_label, self.n_left_label)
        self._set_side("S", out.south.main, out.south.left, self.var_s_main, self.var_s_left, self.s_main_label, self.s_left_label)
        self._set_side("E", out.east.main, out.east.left, self.var_e_main, self.var_e_left, self.e_main_label, self.e_left_label)
        self._set_side("W", out.west.main, out.west.left, self.var_w_main, self.var_w_left, self.w_main_label, self.w_left_label)

        # Формируем статус:
        # safety: OK если warning нет, иначе WARNING
        safety = "OK" if not snap.warning else "WARNING"

        # Разрешённые движения (информационный слой)
        allowed_txt = ", ".join(m.value for m in snap.allowed) if getattr(snap, "allowed", None) else "-"

        # Вывод статуса с предупреждением (если есть)
        if snap.warning:
            self.var_status.set(
                f"Безопасность: {safety}\n"
                f"{snap.warning}\n\n"
                f"Разрешено: {allowed_txt}\n"
                f"Последнее событие: {snap.last_event}"
            )
        else:
            self.var_status.set(
                f"Безопасность: {safety}\n\n"
                f"Разрешено: {allowed_txt}\n"
                f"Последнее событие: {snap.last_event}"
            )

        # Добавляем строку в мини-журнал
        self._append_log_line(snap)

    def _set_side(
        self,
        side_short: str,
        main: LightColor,
        left: ArrowColor,
        main_var: tk.StringVar,
        left_var: tk.StringVar,
        main_lbl: tk.Label,
        left_lbl: tk.Label,
    ) -> None:
        """
        Обновить отображение одной стороны перекрёстка:
          - текст MAIN/LEFT
          - цвет текста по значению сигналов

        side_short оставлен как параметр для читаемости вызовов (N/S/E/W),
        но текущая реализация использует его только как "метку" в интерфейсе вызова.
        """
        main_var.set(f"MAIN: {main.value}")
        left_var.set(f"LEFT: {left.value}")

        self._apply_main_color(main_lbl, main.value)
        self._apply_arrow_color(left_lbl, left.value)

    @staticmethod
    def _apply_main_color(label: tk.Label, color_name: str) -> None:
        """
        Установить цвет текста для основного сигнала (MAIN).
        """
        mapping = {
            "RED": "red",
            "YELLOW": "goldenrod",
            "GREEN": "green",
            "OFF": "gray40",
        }
        label.config(fg=mapping.get(color_name, "black"))

    @staticmethod
    def _apply_arrow_color(label: tk.Label, color_name: str) -> None:
        """
        Установить цвет текста для стрелки налево (LEFT).
        """
        mapping = {
            "OFF": "gray40",
            "GREEN": "green",
            "YELLOW": "goldenrod",
        }
        label.config(fg=mapping.get(color_name, "black"))

    def _append_log_line(self, snap: Snapshot) -> None:
        """
        Добавить компактную строку в мини-журнал событий.

        Особенности:
          - записываются только последние 12 строк (deque(maxlen=12))
          - одинаковые подряд строки отсекаются (антиспам)
          - текстовое поле перерисовывается целиком, т.к. объём малый
        """
        ts = datetime.now().strftime("%H:%M:%S")

        allowed_txt = ", ".join(m.value for m in snap.allowed) if getattr(snap, "allowed", None) else "-"
        warn_short = " | WARN" if snap.warning else ""

        line = (
            f"{ts} | {snap.mode.value} | {snap.state_id} | "
            f"t={snap.time_left_sec:.2f}s | allowed={allowed_txt}{warn_short}"
        )

        # Антиспам: не добавляем одинаковые строки подряд
        if line == self._last_log_line:
            return
        self._last_log_line = line

        self._event_log.append(line)
        text = "\n".join(self._event_log)

        # Перерисовываем текстовое поле целиком
        self.txt_log.config(state="normal")
        self.txt_log.delete("1.0", "end")
        self.txt_log.insert("1.0", text)
        self.txt_log.config(state="disabled")
        self.txt_log.see("end")

    # ---------------- Команды UI ----------------

    def _cmd_set_mode(self, mode: Mode) -> None:
        """
        Команда UI: установить режим контроллера.

        В случае ошибки:
          - сообщение выводится в статус
          - если задан logger, записывается stacktrace
        """
        try:
            self.controller.set_mode(mode)
        except Exception as e:
            self.var_status.set(f"Ошибка: {e}")
            if self.log:
                self.log.exception("UI set_mode failed: %s", e)

    def _cmd_manual(self, target: StateID) -> None:
        """
        Команда UI: вручную установить состояние FSM (для MANUAL режима).
        """
        try:
            self.controller.manual_set(target)
        except Exception as e:
            self.var_status.set(f"Ошибка: {e}")
            if self.log:
                self.log.exception("UI manual_set failed: %s", e)

    def _cmd_clear_log(self) -> None:
        """
        Очистить мини-журнал событий и очистить текстовое поле.
        """
        self._event_log.clear()
        self._last_log_line = ""

        if hasattr(self, "txt_log"):
            self.txt_log.config(state="normal")
            self.txt_log.delete("1.0", "end")
            self.txt_log.config(state="disabled")

    def _cmd_copy_log(self) -> None:
        """
        Скопировать мини-журнал событий в буфер обмена.
        """
        text = "\n".join(self._event_log)
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)

            # Короткое подтверждение в статусе
            cur = self.var_status.get() or ""
            if cur:
                self.var_status.set(cur + "\n\nЛог скопирован в буфер обмена.")
            else:
                self.var_status.set("Лог скопирован в буфер обмена.")
        except Exception as e:
            self.var_status.set(f"Ошибка копирования лога: {e}")
            if self.log:
                self.log.exception("Copy log failed: %s", e)

    def _on_close(self) -> None:
        """
        Закрытие окна:
          1) останавливаем runner
          2) уничтожаем root (закрываем приложение)
        """
        try:
            self.runner.stop()
        finally:
            self.root.destroy()

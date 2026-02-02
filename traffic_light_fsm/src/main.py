from __future__ import annotations

import argparse
import threading
import time
from pathlib import Path

from src.app_context import build_app_context
from src.domain.events import Mode
from src.fsm.states import StateID
from src.services.config_loader import ConfigError


def main() -> int:
    """
    Точка входа приложения.

    Поддерживаются два режима запуска:
      - CLI (по умолчанию): текстовый интерфейс в консоли + печать снапшотов.
      - TK: графический интерфейс на Tkinter.

    В обоих режимах используется единый "контекст приложения" (AppContext),
    который собирает конфигурацию, логгер, контроллер и раннер (движок тиков FSM).
    """
    #
    # Парсинг аргументов командной строки
    #
    parser = argparse.ArgumentParser(description="Traffic Light FSM (SPO diploma prototype)")
    parser.add_argument(
        "--config",
        default=str(Path("config") / "config.json"),
        help="Путь к JSON-конфигу (по умолчанию: config/config.json)",
    )
    parser.add_argument(
        "--ui",
        choices=["cli", "tk"],
        default="cli",
        help="Режим интерфейса: cli (по умолчанию) или tk (Tkinter).",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=0.0,
        help="Если >0, запустить на N секунд и завершить (только для CLI).",
    )
    args = parser.parse_args()

    #
    # Сборка контекста приложения
    #
    try:
        # Колбэк обновления "снапшота" (снимка состояния).
        # В CLI режиме печатаем состояние в консоль при каждом обновлении.
        # В TK режиме обработчик подключается на уровне UI.
        def on_update(snap):
            if args.ui == "cli":
                print(snap.as_text())

        # build_app_context:
        #   - читает и валидирует конфиг
        #   - настраивает логгер
        #   - создаёт FSM/контроллер/раннер
        #   - подключает колбэк обновлений (on_update)
        ctx = build_app_context(config_path=args.config, project_root=Path.cwd(), on_update=on_update)
    except ConfigError as e:
        # Ошибка загрузки/валидации конфигурации: завершаем приложение с кодом 2
        print(f"CONFIG ERROR: {e}")
        return 2

    # Из контекста берём общие компоненты приложения
    log = ctx.log
    controller = ctx.controller
    runner = ctx.runner

    log.info("Application started. Config=%s ui=%s", args.config, args.ui)

    #
    # РЕЖИМ TKINTER (GUI)
    #
    if args.ui == "tk":
        # Импорт Tkinter выполняем внутри ветки, чтобы не тянуть GUI-зависимости
        # при запуске в консоли (CLI режим).
        import tkinter as tk
        from src.ui.tk_ui import TkTrafficLightUI

        # Создание главного окна Tkinter
        root = tk.Tk()

        # UI получает:
        #   - controller: смена режимов/ручные команды
        #   - runner: управление исполнением FSM (старт/стоп/step)
        #   - logger: логирование пользовательских действий
        ui = TkTrafficLightUI(root=root, controller=controller, runner=runner, logger=log)

        # Инициализация UI (подписки, старт раннера/таймеров, первичная отрисовка и т.д.)
        ui.start()

        # Главный цикл обработки событий Tkinter
        root.mainloop()

        log.info("Application stopped (tk).")
        return 0

    #
    # РЕЖИМ CLI (консоль)
    #

    # Для CLI раннер запускается как "фоновый сервис": он держит состояние и может
    # пошагово исполнять FSM (step) по таймингу, пока пользователь вводит команды.
    runner.start()

    # Событие для остановки фонового потока
    stop_evt = threading.Event()

    def run_loop():
        """
        Фоновый цикл тиков FSM для CLI режима.

        Пока приложение не остановлено и раннер активен:
          - выполняется один шаг FSM: runner.step()
          - делается пауза согласно следующей задержке, рассчитанной раннером

        В finally гарантированно вызывается runner.stop(), чтобы корректно завершить работу.
        """
        try:
            while not stop_evt.is_set() and runner.is_running():
                runner.step()
                time.sleep(runner.next_delay_ms() / 1000.0)
        finally:
            runner.stop()

    # Поток-исполнитель тиков FSM
    t = threading.Thread(target=run_loop, name="runner-thread", daemon=True)
    t.start()

    try:
        # Если задана длительность работы (duration), то просто ждём и выходим.
        # Используется для демонстраций/автотеста CLI режима без интерактива.
        if args.duration and args.duration > 0:
            time.sleep(args.duration)
            return 0

        #
        # Интерактивный CLI
        #
        print("\nCommands:")
        print("  mode normal|emergency|manual")
        print("  manual all_red|ns_g|ns_y|ew_g|ew_y")
        print("  snap")
        print("  quit\n")

        while True:
            # Читаем команду пользователя
            cmd = input("> ").strip().lower()
            if not cmd:
                continue

            # Выход из приложения
            if cmd in ("quit", "exit", "q"):
                break

            # Печать текущего снапшота (снимка состояния)
            if cmd == "snap":
                print(controller.get_snapshot().as_text())
                continue

            # Смена режима работы FSM (NORMAL / EMERGENCY / MANUAL)
            if cmd.startswith("mode "):
                v = cmd.split(maxsplit=1)[1].strip()
                if v == "normal":
                    controller.set_mode(Mode.NORMAL)
                elif v == "emergency":
                    controller.set_mode(Mode.EMERGENCY)
                elif v == "manual":
                    controller.set_mode(Mode.MANUAL)
                else:
                    print("Unknown mode. Use: normal|emergency|manual")
                continue

            # Ручная установка состояния (только в MANUAL режиме логически имеет смысл)
            # Команда преобразуется в конкретный идентификатор состояния FSM (StateID).
            if cmd.startswith("manual "):
                v = cmd.split(maxsplit=1)[1].strip()
                mapping = {
                    # Режим "все красные" (типовое безопасное состояние)
                    "all_red": StateID.M_ALL_RED,

                    # Ниже оставлены закомментированные варианты (исторические/упрощённые)
                    # "ns_g": StateID.M_NS_G,
                    # "ns_y": StateID.M_NS_Y,
                    # "ew_g": StateID.M_EW_G,
                    # "ew_y": StateID.M_EW_Y,

                    # Ручные состояния по направлениям движения:
                    # ns_t_* — Север-Юг прямо (through)
                    # ns_l_* — Север-Юг налево (left)
                    # ew_t_* — Восток-Запад прямо (through)
                    # ew_l_* — Восток-Запад налево (left)
                    "ns_t_g": StateID.M_NS_T_G,
                    "ns_t_y": StateID.M_NS_T_Y,
                    "ns_l_g": StateID.M_NS_L_G,
                    "ns_l_g": StateID.M_NS_L_Y,
                    "ew_t_g": StateID.M_EW_T_G,
                    "ew_t_y": StateID.M_EW_T_Y,
                    "ew_l_g": StateID.M_EW_L_G,
                    "ew_l_y": StateID.M_EW_L_Y
                }
                target = mapping.get(v)
                if target is None:
                    print("Unknown manual state. Use: all_red|ns_g|ns_y|ew_g|ew_y")
                    continue

                # Передаём команду контроллеру: установить конкретное состояние FSM вручную
                controller.manual_set(target)
                continue

            # Неизвестная команда
            print("Unknown command. Type: snap | mode ... | manual ... | quit")

        return 0

    finally:
        # Корректное завершение: останавливаем фон и раннер
        stop_evt.set()
        runner.stop()
        t.join(timeout=1.0)
        log.info("Application stopped (cli).")


if __name__ == "__main__":
    # Запуск как скрипт: пробрасываем код завершения наружу
    raise SystemExit(main())

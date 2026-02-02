from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from src.controller.controller import TrafficController
from src.controller.runner import ControllerRunner, RunnerConfig
from src.services.config_loader import AppConfig, ConfigError, load_config
from src.services.logger_setup import setup_logger


@dataclass(frozen=True, slots=True)
class AppContext:
    """
    Контекст приложения — единое место, где собираются и хранятся
    основные компоненты программы.

    Смысл контекста:
      - централизованно создать и связать объекты (конфиг, логгер, контроллер, раннер),
      - передать их в UI/точку входа,
      - обеспечить единый "каркас" приложения без глобальных переменных.
    """
    project_root: Path
    cfg: AppConfig
    log: object  # logging.Logger, но не типизируем жёстко
    controller: TrafficController
    runner: ControllerRunner


def build_app_context(
    config_path: str | Path,
    project_root: Optional[str | Path] = None,
    on_update=None,
) -> AppContext:
    """
    Сборка контекста приложения в фиксированном порядке:

      1) загрузка и валидация конфигурации (JSON) -> AppConfig
      2) настройка логгера по параметрам из конфига
      3) создание контроллера (высокоуровневое управление режимами/командами)
      4) создание раннера (движок тиков, который регулярно вызывает шаг FSM)

    Параметры:
      - config_path: путь к JSON-конфигу
      - project_root: базовая папка проекта (нужна для логов/относительных путей)
      - on_update: колбэк, вызываемый при обновлении снапшота состояния (для UI/CLI)

    Исключения:
      - ConfigError выбрасывается, если конфиг не читается или не проходит проверку.
    """
    # Корень проекта: либо задан явно, либо берём текущую директорию
    root = Path(project_root) if project_root is not None else Path.cwd()

    # Загрузка/валидация конфигурации приложения
    cfg = load_config(config_path)

    # Настройка логгера: имя логгера фиксируем, параметры берём из cfg.logging
    log = setup_logger("traffic_light", cfg.logging, base_dir=root)

    # Контроллер — основной интерфейс для UI/CLI:
    # смена режима, ручное управление, получение снапшота, доступ к FSM-логике.
    controller = TrafficController(cfg, logger=log)

    # Раннер — исполнитель, который "тикает" FSM:
    #   - регулирует частоту обновлений (tick_hz),
    #   - ограничивает максимальный dt (max_dt_sec),
    #   - вызывает on_update при изменениях/обновлениях состояния.
    runner = ControllerRunner(
        controller=controller,
        on_update=on_update,
        cfg=RunnerConfig(tick_hz=20.0, max_dt_sec=0.2),
        logger=log,
    )

    # Возвращаем готовый контекст
    return AppContext(
        project_root=root,
        cfg=cfg,
        log=log,
        controller=controller,
        runner=runner,
    )

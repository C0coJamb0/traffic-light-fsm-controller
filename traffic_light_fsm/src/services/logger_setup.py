from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from src.services.config_loader import LoggingConfig


def setup_logger(
    name: str,
    cfg: LoggingConfig,
    base_dir: Optional[str | Path] = None,
) -> logging.Logger:
    """
    Создать и настроить логгер по конфигурации.

    Возможности:
      - поддержка вывода в консоль и/или в файл
      - предотвращение дублирования обработчиков (handlers), если логгер создаётся повторно
      - единый читаемый формат логов, подходящий для дипломного проекта

    Параметры:
      - name: имя логгера (обычно фиксированное, например "traffic_light")
      - cfg: настройки логирования (уровень, консоль/файл, путь к файлу)
      - base_dir: базовая директория проекта (для относительного file_path)

    Возвращает:
      - logging.Logger, готовый к использованию
    """
    logger = logging.getLogger(name)

    # Уровень логирования (INFO/DEBUG/...)
    level = _parse_level(cfg.level)
    logger.setLevel(level)

    # Отключаем "проброс" в root-логгер, чтобы не было двойного вывода
    logger.propagate = False

    # Удаляем старые обработчики, чтобы при повторном запуске не было дублей
    if logger.handlers:
        for h in list(logger.handlers):
            logger.removeHandler(h)
            try:
                h.close()
            except Exception:
                # Если handler не закрывается — это не критично для работы приложения
                pass

    # Единый формат записей
    fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    #
    # Вывод в консоль
    #
    if cfg.to_console:
        ch = logging.StreamHandler()
        ch.setLevel(level)
        ch.setFormatter(fmt)
        logger.addHandler(ch)

    #
    # Вывод в файл
    #
    if cfg.to_file:
        # Разрешаем путь (абсолютный или относительно base_dir)
        log_path = _resolve_log_path(cfg.file_path, base_dir)

        # На всякий случай создаём директории под файл логов
        log_path.parent.mkdir(parents=True, exist_ok=True)

        fh = logging.FileHandler(log_path, encoding="utf-8")
        fh.setLevel(level)
        fh.setFormatter(fmt)
        logger.addHandler(fh)

    return logger


def _parse_level(level: str) -> int:
    """
    Преобразовать строковый уровень логирования в значение logging.<LEVEL>.

    Поддерживаются:
      CRITICAL, ERROR, WARNING/WARN, INFO, DEBUG

    Если значение неизвестно — используется INFO.
    """
    value = str(level).upper().strip()
    mapping = {
        "CRITICAL": logging.CRITICAL,
        "ERROR": logging.ERROR,
        "WARNING": logging.WARNING,
        "WARN": logging.WARNING,
        "INFO": logging.INFO,
        "DEBUG": logging.DEBUG,
    }
    return mapping.get(value, logging.INFO)


def _resolve_log_path(file_path: str, base_dir: Optional[str | Path]) -> Path:
    """
    Разрешить путь к файлу логов.

    Правила:
      - если file_path абсолютный -> возвращаем как есть
      - если относительный:
          * без base_dir -> используем относительный путь
          * с base_dir   -> путь относительно base_dir
    """
    p = Path(file_path)
    if p.is_absolute():
        return p
    if base_dir is None:
        return p
    return Path(base_dir) / p

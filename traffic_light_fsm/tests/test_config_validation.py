from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.services.config_loader import ConfigError, load_config


def _project_root() -> Path:
    """
    Получить корень проекта относительно папки tests/.

    Структура проекта предполагается такая:
      project_root/
        config/
        src/
        tests/

    Текущий файл лежит в tests/, поэтому parents[1] -> project_root.
    """
    return Path(__file__).resolve().parents[1]


def test_default_config_loads_ok() -> None:
    """
    Проверка: конфиг по умолчанию успешно загружается.

    Здесь выполняются минимальные проверки "на здравый смысл":
      - blink_period должен быть > 0 (иначе аварийный режим невозможен)
      - logging.level должен быть задан (не пустой)
    """
    cfg = load_config(_project_root() / "config" / "config.json")

    # Минимальные структурные проверки
    assert cfg.timings_sec.blink_period > 0
    assert cfg.logging.level


def test_invalid_blink_period_rejected(tmp_path: Path) -> None:
    """
    Проверка: некорректный blink_period должен отклоняться.

    Условие:
      - blink_period должен быть строго > 0
    """
    bad = {
        "timings_sec": {
            "blink_period": 0,  # должно быть > 0
        }
    }
    p = tmp_path / "bad_config.json"
    p.write_text(json.dumps(bad), encoding="utf-8")

    # Ожидаем ConfigError при загрузке
    with pytest.raises(ConfigError) as e:
        load_config(p)

    # Сообщение об ошибке должно содержать конкретную причину
    assert "timings_sec.blink_period must be > 0" in str(e.value)


def test_invalid_logging_level_rejected(tmp_path: Path) -> None:
    """
    Проверка: некорректный уровень логирования должен отклоняться.

    Условие:
      - logging.level должен быть одним из: CRITICAL/ERROR/WARNING/INFO/DEBUG
    """
    bad = {
        "logging": {
            "level": "VERBOSE",  # недопустимо
        }
    }
    p = tmp_path / "bad_config.json"
    p.write_text(json.dumps(bad), encoding="utf-8")

    with pytest.raises(ConfigError) as e:
        load_config(p)

    assert "logging.level must be one of" in str(e.value)


def test_invalid_default_mode_rejected(tmp_path: Path) -> None:
    """
    Проверка: некорректный стартовый режим должен отклоняться.

    Условие:
      - modes.default_mode должен быть одним из значений enum Mode:
        NORMAL / EMERGENCY / MANUAL
    """
    bad = {
        "modes": {
            "default_mode": "AUTO",  # отсутствует в Mode enum
        }
    }
    p = tmp_path / "bad_config.json"
    p.write_text(json.dumps(bad), encoding="utf-8")

    with pytest.raises(ConfigError) as e:
        load_config(p)

    assert "modes.default_mode must be one of" in str(e.value)

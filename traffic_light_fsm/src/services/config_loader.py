from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from src.domain.events import Mode


#--
# Датаклассы конфигурации
#--

@dataclass(frozen=True, slots=True)
class TimingsSec:
    """
    Тайминги фаз в секундах.

    Структура содержит:
      - legacy-тайминги (для ранних итераций/совместимости)
      - новые тайминги для 12-фазного цикла (прямо/налево по осям)
      - общие параметры (all_red, blink_period)
    """

    # Legacy (старые поля, использовались в Итерациях 1–2)
    ns_green: float = 15.0
    ns_yellow: float = 3.0
    ew_green: float = 15.0
    ew_yellow: float = 3.0

    # Новые поля (для фаз THROUGH/LEFT)
    ns_through_green: float = 15.0
    ns_through_yellow: float = 3.0
    ns_left_green: float = 6.0
    ns_left_yellow: float = 2.0

    ew_through_green: float = 15.0
    ew_through_yellow: float = 3.0
    ew_left_green: float = 6.0
    ew_left_yellow: float = 2.0

    # Общие параметры
    all_red: float = 1.0        # длительность безопасной вставки "всё красное"
    blink_period: float = 1.0   # период мигания в EMERGENCY


@dataclass(frozen=True, slots=True)
class EmergencyConfig:
    """
    Настройки аварийного режима.

    Для дипломного прототипа достаточно blink_period (в TimingsSec),
    а цвет мигания по факту подразумевается как YELLOW.

    Поля ниже оставлены для полноты документации и возможного расширения.
    """
    blink_color: str = "YELLOW"          # "YELLOW" или "RED" (опционально)
    blink_behavior: str = "ON_OFF"       # "ON_OFF" (опционально)


@dataclass(frozen=True, slots=True)
class ManualConfig:
    """
    Настройки ручного режима (MANUAL).

    start_state — информационное поле (точка входа в FSM фиксирована как M_ALL_RED)
    safe_switch_via_all_red — включать ли безопасное переключение через ALL_RED
    """
    start_state: str = "ALL_RED"
    safe_switch_via_all_red: bool = True


@dataclass(frozen=True, slots=True)
class ModesConfig:
    """
    Настройки режимов работы.

    default_mode — стартовый режим приложения
    emergency/manual — вложенные конфиги режимов
    """
    default_mode: Mode = Mode.NORMAL
    emergency: EmergencyConfig = EmergencyConfig()
    manual: ManualConfig = ManualConfig()


@dataclass(frozen=True, slots=True)
class SafetyConfig:
    """
    Настройки требований безопасности.

    forbid_conflicting_greens       — запрет конфликтующих "зелёных" направлений
    force_all_red_on_mode_change    — вставлять ALL_RED при смене режимов
    """
    forbid_conflicting_greens: bool = True
    force_all_red_on_mode_change: bool = False


@dataclass(frozen=True, slots=True)
class LoggingConfig:
    """
    Настройки логирования.

    level      — уровень логов (INFO/DEBUG/...)
    to_console — вывод в консоль
    to_file    — вывод в файл
    file_path  — путь к файлу логов (относительно project_root)
    """
    level: str = "INFO"
    to_console: bool = True
    to_file: bool = True
    file_path: str = "traffic_light.log"


@dataclass(frozen=True, slots=True)
class AppConfig:
    """
    Корневой объект конфигурации приложения.

    Содержит:
      - timings_sec: тайминги фаз
      - modes: настройки режимов
      - safety: safety-настройки
      - logging: настройки логирования
    """
    timings_sec: TimingsSec = TimingsSec()
    modes: ModesConfig = ModesConfig()
    safety: SafetyConfig = SafetyConfig()
    logging: LoggingConfig = LoggingConfig()


#--
# Загрузка / валидация
#--

class ConfigError(ValueError):
    """
    Ошибка конфигурации (чтение/парсинг/валидация).

    Выбрасывается при любых проблемах:
      - файл не найден
      - JSON некорректен
      - типы/поля не соответствуют ожидаемым
      - значения таймингов выходят за допустимые границы
    """
    pass


def load_config(path: str | Path) -> AppConfig:
    """
    Загрузить конфиг из JSON-файла и вернуть валидированный AppConfig.

    Алгоритм:
      1) проверить наличие файла
      2) прочитать и распарсить JSON
      3) распарсить секции (timings_sec/modes/safety/logging)
      4) выполнить перекрёстную валидацию значений
      5) собрать AppConfig

    Исключения:
      - ConfigError при любых проблемах с конфигом
    """
    p = Path(path)
    if not p.exists():
        raise ConfigError(f"Config file not found: {p}")

    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        raise ConfigError(f"Failed to read/parse JSON config: {e}") from e

    if not isinstance(raw, dict):
        raise ConfigError("Config root must be a JSON object")

    # Парсим отдельные секции конфига
    timings = _parse_timings(raw.get("timings_sec", {}))
    modes = _parse_modes(raw.get("modes", {}))
    safety = _parse_safety(raw.get("safety", {}))
    logging_cfg = _parse_logging(raw.get("logging", {}))

    # Перекрёстные проверки (диапазоны значений, допустимые строки и т.п.)
    _validate_cross(timings, modes, safety, logging_cfg)

    return AppConfig(
        timings_sec=timings,
        modes=modes,
        safety=safety,
        logging=logging_cfg,
    )


#--
# Парсеры секций
#--

def _parse_timings(obj: Any) -> TimingsSec:
    """
    Парсинг секции timings_sec.

    Поддерживаются:
      - legacy-ключи (ns_green/ns_yellow/ew_green/ew_yellow)
      - новые ключи для 12-фазного цикла
      - fallback: если ns_through_* / ew_through_* отсутствуют, берём значения legacy
    """
    if obj is None:
        obj = {}
    if not isinstance(obj, dict):
        raise ConfigError("timings_sec must be an object")

    # Legacy тайминги
    ns_green = _num(obj, "ns_green", 15.0)
    ns_yellow = _num(obj, "ns_yellow", 3.0)
    ew_green = _num(obj, "ew_green", 15.0)
    ew_yellow = _num(obj, "ew_yellow", 3.0)

    # Новые тайминги (если не заданы — используем legacy как значение по умолчанию)
    ns_through_green = _num(obj, "ns_through_green", ns_green)
    ns_through_yellow = _num(obj, "ns_through_yellow", ns_yellow)
    ns_left_green = _num(obj, "ns_left_green", 6.0)
    ns_left_yellow = _num(obj, "ns_left_yellow", 2.0)

    ew_through_green = _num(obj, "ew_through_green", ew_green)
    ew_through_yellow = _num(obj, "ew_through_yellow", ew_yellow)
    ew_left_green = _num(obj, "ew_left_green", 6.0)
    ew_left_yellow = _num(obj, "ew_left_yellow", 2.0)

    return TimingsSec(
        # legacy
        ns_green=ns_green,
        ns_yellow=ns_yellow,
        ew_green=ew_green,
        ew_yellow=ew_yellow,

        # new
        ns_through_green=ns_through_green,
        ns_through_yellow=ns_through_yellow,
        ns_left_green=ns_left_green,
        ns_left_yellow=ns_left_yellow,
        ew_through_green=ew_through_green,
        ew_through_yellow=ew_through_yellow,
        ew_left_green=ew_left_green,
        ew_left_yellow=ew_left_yellow,

        # common
        all_red=_num(obj, "all_red", 1.0),
        blink_period=_num(obj, "blink_period", 1.0),
    )


def _parse_modes(obj: Any) -> ModesConfig:
    """
    Парсинг секции modes.

    Содержит:
      - default_mode: стартовый режим
      - emergency: параметры аварийного режима
      - manual: параметры ручного режима
    """
    if obj is None:
        obj = {}
    if not isinstance(obj, dict):
        raise ConfigError("modes must be an object")

    default_mode_raw = obj.get("default_mode", "NORMAL")
    default_mode = _parse_mode(default_mode_raw)

    emergency_obj = obj.get("emergency", {}) or {}
    if not isinstance(emergency_obj, dict):
        raise ConfigError("modes.emergency must be an object")

    manual_obj = obj.get("manual", {}) or {}
    if not isinstance(manual_obj, dict):
        raise ConfigError("modes.manual must be an object")

    emergency = EmergencyConfig(
        blink_color=str(emergency_obj.get("blink_color", "YELLOW")),
        blink_behavior=str(emergency_obj.get("blink_behavior", "ON_OFF")),
    )

    manual = ManualConfig(
        start_state=str(manual_obj.get("start_state", "ALL_RED")),
        safe_switch_via_all_red=bool(manual_obj.get("safe_switch_via_all_red", True)),
    )

    return ModesConfig(
        default_mode=default_mode,
        emergency=emergency,
        manual=manual,
    )


def _parse_safety(obj: Any) -> SafetyConfig:
    """
    Парсинг секции safety.
    """
    if obj is None:
        obj = {}
    if not isinstance(obj, dict):
        raise ConfigError("safety must be an object")

    return SafetyConfig(
        forbid_conflicting_greens=bool(obj.get("forbid_conflicting_greens", True)),
        force_all_red_on_mode_change=bool(obj.get("force_all_red_on_mode_change", False)),
    )


def _parse_logging(obj: Any) -> LoggingConfig:
    """
    Парсинг секции logging.
    """
    if obj is None:
        obj = {}
    if not isinstance(obj, dict):
        raise ConfigError("logging must be an object")

    return LoggingConfig(
        level=str(obj.get("level", "INFO")),
        to_console=bool(obj.get("to_console", True)),
        to_file=bool(obj.get("to_file", True)),
        file_path=str(obj.get("file_path", "traffic_light.log")),
    )


#--
# Валидационные helpers
#--

def _validate_cross(t: TimingsSec, m: ModesConfig, s: SafetyConfig, l: LoggingConfig) -> None:
    """
    Перекрёстная валидация значений конфига.

    Проверяем:
      - тайминги >= 0, а критичные тайминги > 0
      - корректность уровня логирования
      - допустимые значения строковых параметров emergency
      - типы булевых safety-полей
    """
    # Все тайминги должны быть >= 0
    for name, val in [
        ("ns_green", t.ns_green),
        ("ns_yellow", t.ns_yellow),
        ("ew_green", t.ew_green),
        ("ew_yellow", t.ew_yellow),

        ("ns_through_green", t.ns_through_green),
        ("ns_through_yellow", t.ns_through_yellow),
        ("ns_left_green", t.ns_left_green),
        ("ns_left_yellow", t.ns_left_yellow),

        ("ew_through_green", t.ew_through_green),
        ("ew_through_yellow", t.ew_through_yellow),
        ("ew_left_green", t.ew_left_green),
        ("ew_left_yellow", t.ew_left_yellow),

        ("all_red", t.all_red),
        ("blink_period", t.blink_period),
    ]:
        if val < 0:
            raise ConfigError(f"timings_sec.{name} must be >= 0")

    # Проверка аварийного мигания: период должен быть > 0
    if t.blink_period <= 0:
        raise ConfigError("timings_sec.blink_period must be > 0")

    # Критичные тайминги для штатного цикла должны быть > 0
    if t.ns_through_green <= 0 or t.ew_through_green <= 0:
        raise ConfigError("timings_sec.ns_through_green and timings_sec.ew_through_green must be > 0")

    if t.ns_through_yellow <= 0 or t.ew_through_yellow <= 0:
        raise ConfigError("timings_sec.ns_through_yellow and timings_sec.ew_through_yellow must be > 0")

    if t.ns_left_green <= 0 or t.ew_left_green <= 0:
        raise ConfigError("timings_sec.ns_left_green and timings_sec.ew_left_green must be > 0")

    if t.ns_left_yellow <= 0 or t.ew_left_yellow <= 0:
        raise ConfigError("timings_sec.ns_left_yellow and timings_sec.ew_left_yellow must be > 0")

    # Проверка уровня логирования
    allowed_levels = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
    if l.level.upper() not in allowed_levels:
        raise ConfigError(f"logging.level must be one of {sorted(allowed_levels)}")

    # Проверка допустимых строковых значений emergency-конфига
    if m.emergency.blink_behavior.upper() not in {"ON_OFF"}:
        raise ConfigError("modes.emergency.blink_behavior must be 'ON_OFF'")

    if m.emergency.blink_color.upper() not in {"YELLOW", "RED"}:
        raise ConfigError("modes.emergency.blink_color must be 'YELLOW' or 'RED'")

    # Проверка типов safety-полей
    if not isinstance(s.forbid_conflicting_greens, bool) or not isinstance(s.force_all_red_on_mode_change, bool):
        raise ConfigError("safety fields must be boolean")


def _parse_mode(value: Any) -> Mode:
    """
    Преобразовать значение default_mode в Mode.

    При некорректном значении выбрасывается ConfigError.
    """
    try:
        return Mode(str(value))
    except Exception as e:
        raise ConfigError(f"modes.default_mode must be one of {[m.value for m in Mode]}") from e


def _num(obj: dict[str, Any], key: str, default: float) -> float:
    """
    Прочитать числовой параметр из словаря.

    Если ключ отсутствует — используется default.
    Если значение нельзя привести к float — выбрасывается ConfigError.
    """
    v = obj.get(key, default)
    try:
        return float(v)
    except Exception as e:
        raise ConfigError(f"timings_sec.{key} must be a number") from e

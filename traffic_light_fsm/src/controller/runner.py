from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Optional

from src.controller.controller import TrafficController
from src.domain.snapshot import Snapshot


# Тип колбэка: функция, которая принимает Snapshot (снимок состояния)
# и, например, обновляет UI или печатает текст в консоль.
OnUpdate = Callable[[Snapshot], None]


@dataclass(slots=True)
class RunnerConfig:
    """
    Конфигурация таймингов для раннера.

    Параметры:
      - tick_hz: с какой частотой (в Гц) вызывать controller.tick()
                (например, 20 Гц ≈ 50 мс между обновлениями)
      - max_dt_sec: ограничение (clamp) dt, чтобы избежать больших скачков времени
                    после пауз (отладчик, свернутое окно, фризы и т.п.)
    """
    tick_hz: float = 20.0
    max_dt_sec: float = 0.2


class ControllerRunner:
    """
    Раннер (движок времени), который "крутит" контроллер и FSM.

    Роль раннера:
      - периодически вычислять dt (прошедшее время) и вызывать controller.tick(dt)
      - после каждого шага получать Snapshot и передавать его в on_update(snapshot)

    Раннер не зависит от конкретного UI:
      - В Tkinter step() обычно планируется через root.after(...)
      - В CLI можно запускать блокирующий цикл run_blocking()
    """

    def __init__(
        self,
        controller: TrafficController,
        on_update: Optional[OnUpdate] = None,
        cfg: Optional[RunnerConfig] = None,
        logger=None,
    ) -> None:
        # Контроллер — единый интерфейс управления FSM (tick, set_mode, manual_set)
        self.controller = controller

        # Колбэк обновлений — получает снапшоты для UI/CLI
        self.on_update = on_update

        # Конфигурация раннера (частота, ограничение dt)
        self.cfg = cfg or RunnerConfig()

        # Логгер (может быть None)
        self.log = logger

        # Внутреннее состояние: флаг работы и последний timestamp (monotonic)
        self._running = False
        self._last_ts = 0.0

    def start(self) -> None:
        """
        Запуск раннера.

        Действия:
          - включаем флаг _running
          - фиксируем стартовый timestamp
          - сразу "пропушиваем" первоначальный снапшот в on_update,
            чтобы UI/CLI увидели состояние без ожидания первого тика.
        """
        self._running = True
        self._last_ts = time.monotonic()
        # Сразу отправляем текущее состояние (до тиков)
        self._emit(self.controller.get_snapshot())

    def stop(self) -> None:
        """
        Остановка раннера (мягкая): просто сбрасываем флаг работы.
        """
        self._running = False

    def is_running(self) -> bool:
        """
        Проверка: активен ли раннер.
        """
        return self._running

    def step(self) -> None:
        """
        Выполнить один "шаг" (тик) раннера, если он запущен.

        Этот метод рассчитан на периодический вызов планировщиком UI:
          - Tkinter: root.after(delay_ms, runner.step)
          - CLI/демо: в цикле + sleep

        Алгоритм:
          1) вычислить dt = now - last_ts
          2) ограничить dt (clamp) по max_dt_sec
          3) если dt <= 0 — пропустить тик
          4) передать dt в controller.tick(dt)
          5) отправить снапшот в on_update
        """
        if not self._running:
            return

        now = time.monotonic()
        dt = now - self._last_ts
        self._last_ts = now

        # Защита от отрицательного dt (на практике редко, но формально возможно)
        if dt < 0:
            dt = 0.0

        # Ограничение dt: если окно "заморозилось" или был стоп в отладчике,
        # мы не делаем гигантский прыжок времени.
        if dt > self.cfg.max_dt_sec:
            dt = self.cfg.max_dt_sec

        # В GUI первый вызов step() может дать dt == 0.0 (или очень малое значение).
        # Такой тик пропускаем, чтобы не создавать лишние переходы.
        if dt <= 0.0:
            return

        # Передаём тик времени в контроллер/FSM и получаем обновлённый снапшот
        snap = self.controller.tick(dt_sec=dt)

        # Отдаём снапшот наружу (UI/CLI)
        self._emit(snap)

    def next_delay_ms(self) -> int:
        """
        Рекомендуемая задержка (в миллисекундах) до следующего вызова step().

        Рассчитывается по tick_hz:
          delay_ms = 1000 / tick_hz

        Защиты:
          - если tick_hz <= 0, используем дефолт 20 Гц
          - минимальная задержка: 1 мс
        """
        hz = float(self.cfg.tick_hz)
        if hz <= 0:
            hz = 20.0
        return max(1, int(1000.0 / hz))

    def run_blocking(self, duration_sec: Optional[float] = None) -> None:
        """
        Блокирующий цикл раннера (без GUI).

        Использование:
          - демонстрационный запуск
          - CLI режим без внешнего планировщика

        Если duration_sec задан:
          - работаем указанное время и завершаем цикл.
        """
        self.start()
        t0 = time.monotonic()

        try:
            while self._running:
                self.step()
                time.sleep(self.next_delay_ms() / 1000.0)

                if duration_sec is not None and (time.monotonic() - t0) >= duration_sec:
                    break
        finally:
            self.stop()

    def _emit(self, snap: Snapshot) -> None:
        """
        Передать снапшот во внешний обработчик on_update.

        Важно:
          - on_update может быть любым пользовательским кодом (UI/печать/логика),
            поэтому ошибки внутри on_update не должны "ронять" раннер.
          - если есть логгер, пишем stacktrace через log.exception.
        """
        if self.on_update:
            try:
                self.on_update(snap)
            except Exception as e:
                if self.log:
                    self.log.exception("on_update callback failed: %s", e)
                else:
                    # Последняя линия защиты: не падаем из-за ошибок колбэка.
                    pass

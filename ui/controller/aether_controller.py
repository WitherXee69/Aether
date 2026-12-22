from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal

from core.engine import Engine


def _delay_ms(value: Any, default: int = 0) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return default


def _result_pair(result: Any, default_message: str) -> tuple[bool, str]:
    if isinstance(result, (tuple, list)) and len(result) >= 2:
        return bool(result[0]), str(result[1] or default_message)
    if isinstance(result, dict):
        ok = bool(result.get("ok", False))
        return ok, str(result.get("message") or default_message)
    return False, default_message


class AetherController(QObject):
    """Single Qt seam connecting the desktop UI and the backend engine.

    The engine is a plain Python object and never touches Qt. The controller
    invokes engine methods, turns their return values into Qt signals and
    guards every call so backend failures surface honestly in the UI.
    """

    bootStarted = Signal()
    bootStep = Signal(str, str, str, str)
    bootFinished = Signal(bool, str)
    profileChanged = Signal(dict)
    providersChanged = Signal(list)
    profileSaved = Signal(bool, str)
    providerTestFinished = Signal(str, bool, str)
    messageReceived = Signal(str)
    responseReady = Signal(str)
    statusChanged = Signal(str)
    coreStateChanged = Signal(str)

    def __init__(self, engine: Engine | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.engine = engine if engine is not None else Engine()
        self._boot_token = 0
        self._test_serial = 0

    def is_connected(self) -> bool:
        try:
            return bool(self.engine.is_connected())
        except Exception:  # noqa: BLE001
            return False

    def get_profile(self) -> dict[str, Any]:
        try:
            profile = self.engine.get_profile()
        except Exception:  # noqa: BLE001
            return {}
        return dict(profile) if isinstance(profile, dict) else {}

    def get_providers(self) -> list[dict[str, Any]]:
        try:
            providers = self.engine.get_providers()
        except Exception:  # noqa: BLE001
            return []
        if not isinstance(providers, (list, tuple)):
            return []
        return [dict(item) for item in providers if isinstance(item, dict)]

    def save_profile(self, profile: dict[str, Any]) -> None:
        try:
            result = self.engine.save_profile(dict(profile))
        except Exception as exc:  # noqa: BLE001
            self.profileSaved.emit(False, f"Backend failed to save profile: {exc}")
            return
        ok, message = _result_pair(result, "Backend did not confirm the save.")
        stored = self.get_profile()
        if stored:
            self.profileChanged.emit(stored)
        self.profileSaved.emit(ok, message)

    def start_boot(self) -> None:
        self._boot_token += 1
        token = self._boot_token
        try:
            plan = self.engine.start_boot()
        except Exception as exc:  # noqa: BLE001
            self.bootFinished.emit(False, f"Backend failed to start \u00b7 {exc}")
            return
        if not isinstance(plan, dict):
            self.bootFinished.emit(False, "Backend failed to start \u00b7 invalid boot plan")
            return
        if plan.get("started", True) is False:
            return
        self.bootStarted.emit()
        steps = plan.get("steps")
        if not isinstance(steps, (list, tuple)):
            steps = []
        max_delay = 0
        for step in steps:
            if not isinstance(step, dict):
                continue
            key = str(step.get("key") or "").strip()
            if not key:
                continue
            label = str(step.get("label") or key)
            state = str(step.get("state") or "warning")
            detail = str(step.get("detail") or "")
            delay = _delay_ms(step.get("delay_ms"))
            max_delay = max(max_delay, delay)
            self._schedule_boot_step(token, delay, key, label, state, detail)
        raw_finish_delay = plan.get("finish_delay_ms")
        finish_delay = max_delay + 130 if raw_finish_delay is None else _delay_ms(raw_finish_delay)
        ok = bool(plan.get("ok", False))
        summary = str(plan.get("summary") or ("Startup complete" if ok else "Started with warnings"))
        self._schedule_boot_finish(token, finish_delay, ok, summary)

    def _schedule_boot_step(
        self,
        token: int,
        delay: int,
        key: str,
        label: str,
        state: str,
        detail: str,
    ) -> None:
        def _emit() -> None:
            if token != self._boot_token:
                return
            self.bootStep.emit(key, label, state, detail)

        QTimer.singleShot(delay, self, _emit)

    def _schedule_boot_finish(self, token: int, delay: int, ok: bool, summary: str) -> None:
        def _emit() -> None:
            if token != self._boot_token:
                return
            if summary:
                self.statusChanged.emit(summary)
            self.bootFinished.emit(ok, summary)

        QTimer.singleShot(delay, self, _emit)

    def test_provider(self, provider_id: str, config: dict[str, Any]) -> None:
        self._test_serial += 1
        serial = self._test_serial
        try:
            result = self.engine.test_provider(provider_id, dict(config))
        except Exception as exc:  # noqa: BLE001
            ok, message = False, f"Backend test failed: {exc}"
        else:
            ok, message = _result_pair(result, "Backend returned no test result.")

        def _emit() -> None:
            if serial != self._test_serial:
                return
            self.providerTestFinished.emit(provider_id, ok, message)

        QTimer.singleShot(0, self, _emit)

    def submit_message(self, text: str) -> bool:
        try:
            accepted = bool(self.engine.submit_message(text))
        except Exception:  # noqa: BLE001
            return False
        self.messageReceived.emit(text)
        return accepted

    def submit_quick_action(self, key: str) -> None:
        try:
            self.engine.submit_quick_action(key)
        except Exception:  # noqa: BLE001
            return None

    def shutdown(self) -> None:
        self._boot_token += 1
        self._test_serial += 1
        try:
            self.engine.shutdown()
        except Exception:  # noqa: BLE001
            return None

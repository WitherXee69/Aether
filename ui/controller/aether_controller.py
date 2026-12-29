from __future__ import annotations

import inspect
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal

from core.engine import Engine
from core.notifier import notifier

_NOTIFICATION_LEVELS: dict[str, str] = {
    "error": "error",
    "err": "error",
    "critical": "error",
    "fatal": "error",
    "fail": "error",
    "failed": "error",
    "failure": "error",
    "warning": "warning",
    "warn": "warning",
    "success": "success",
    "ok": "success",
    "done": "success",
    "info": "info",
    "notice": "info",
    "notification": "info",
    "message": "info",
}


def _normalize_notification_level(value: Any) -> str:
    return _NOTIFICATION_LEVELS.get(str(value or "").strip().lower(), "info")


def _positional_arity(method: Any) -> tuple[int, bool]:
    try:
        signature = inspect.signature(method)
    except (TypeError, ValueError):
        return 2, True
    positional = 0
    variadic = False
    for param in signature.parameters.values():
        if param.kind == inspect.Parameter.VAR_POSITIONAL:
            variadic = True
        elif param.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD):
            positional += 1
    return positional, variadic


def _call_get_models(getter: Any, provider_id: str, config: dict[str, Any]) -> Any:
    positional, variadic = _positional_arity(getter)
    if variadic or positional >= 2:
        return getter(provider_id, dict(config))
    return getter(provider_id)


_PROVIDER_ALIASES: dict[str, str] = {
    "google": "genai",
    "gemini": "genai",
}


def _result_has_models(result: Any) -> bool:
    if isinstance(result, dict):
        raw = result.get("models")
        if raw is None:
            raw = result.get("items")
        return bool(raw)
    if isinstance(result, (list, tuple)):
        return bool(result)
    return result is not None


def _invoke_engine_models(getter: Any, provider_id: str, config: dict[str, Any]) -> Any:
    result = _call_get_models(getter, provider_id, config)
    alias = _PROVIDER_ALIASES.get(str(provider_id or "").strip().lower())
    if alias and not _result_has_models(result):
        try:
            retried = _call_get_models(getter, alias, config)
        except Exception:  # noqa: BLE001
            return result
        if _result_has_models(retried) or result is None:
            return retried
    return result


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


def _models_result(result: Any, provider_id: str) -> tuple[bool, list[str], str]:
    ok = False
    raw_models: Any = []
    message = ""
    if isinstance(result, dict):
        raw_models = result.get("models")
        if raw_models is None:
            raw_models = result.get("items") or []
        ok = bool(result.get("ok", bool(raw_models)))
        message = str(result.get("message") or "").strip()
    elif isinstance(result, (tuple, list)):
        if len(result) >= 3 and isinstance(result[0], bool) and isinstance(result[1], (list, tuple)):
            ok = bool(result[0])
            raw_models = result[1]
            message = str(result[2] or "").strip()
        elif len(result) == 2 and isinstance(result[0], bool) and isinstance(result[1], str):
            ok = bool(result[0])
            message = str(result[1] or "").strip()
        else:
            raw_models = result
            ok = bool(raw_models)
    models: list[str] = []
    if isinstance(raw_models, (list, tuple)):
        seen: set[str] = set()
        for item in raw_models:
            text = str(item or "").strip()
            if text and text not in seen:
                seen.add(text)
                models.append(text)
    if not message:
        if ok and models:
            message = f"{len(models)} models resolved."
        elif ok:
            message = "Model resolver returned no models."
        else:
            message = f"Could not resolve models for {provider_id or 'provider'}."
    return ok, models, message


class _ModelWorkerBus(QObject):
    finished = Signal(int, str, object)
    failed = Signal(int, str, str)


class _ModelWorker(QRunnable):
    def __init__(self, bus: _ModelWorkerBus, serial: int, provider_id: str, job) -> None:
        super().__init__()
        self._bus = bus
        self._serial = serial
        self._provider_id = provider_id
        self._job = job

    def run(self) -> None:
        try:
            result = self._job()
        except Exception as exc:  # noqa: BLE001
            message = str(exc).strip() or exc.__class__.__name__
            try:
                self._bus.failed.emit(self._serial, self._provider_id, message)
            except RuntimeError:
                return
        else:
            try:
                self._bus.finished.emit(self._serial, self._provider_id, result)
            except RuntimeError:
                return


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
    modelsResolved = Signal(str, bool, list, str)
    messageReceived = Signal(str)
    responseReady = Signal(str)
    statusChanged = Signal(str)
    coreStateChanged = Signal(str)
    notification = Signal(str, str)

    def __init__(self, engine: Engine | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.engine = engine if engine is not None else Engine()
        self._boot_token = 0
        self._test_serial = 0
        self._models_serial = 0
        self._model_pool = QThreadPool(self)
        self._model_pool.setMaxThreadCount(2)
        self._model_bus = _ModelWorkerBus(self)
        self._model_bus.finished.connect(self._on_models_job_finished)
        self._model_bus.failed.connect(self._on_models_job_failed)
        self._unsubscribe_notifier = notifier.subscribe(self._engine_notified)
        self._bind_engine_notifier()

    def _bind_engine_notifier(self) -> None:
        setter = getattr(self.engine, "set_notifier", None)
        if not callable(setter):
            return
        try:
            setter(self._engine_notified)
        except Exception:  # noqa: BLE001
            return

    def _engine_notified(self, level: Any = "info", message: Any = "") -> None:
        raw_level = str(level or "").strip()
        text = str(message or "").strip()
        if not text:
            if raw_level.lower() in _NOTIFICATION_LEVELS:
                return
            text = raw_level
            kind = "info"
        else:
            kind = _normalize_notification_level(raw_level)
        if not text:
            return
        try:
            self.notification.emit(kind, text)
        except RuntimeError:
            return

    def notify(self, level: str, message: str) -> None:
        """Push a translucent notice to every attached window."""
        kind = _normalize_notification_level(level)
        text = str(message or "").strip()
        if not text:
            return
        try:
            self.notification.emit(kind, text)
        except RuntimeError:
            return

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
            message = f"Backend failed to save profile: {exc}"
            self.notify("error", message)
            self.profileSaved.emit(False, message)
            return
        ok, message = _result_pair(result, "Backend did not confirm the save.")
        stored = self.get_profile()
        if stored:
            self.profileChanged.emit(stored)
        self.notify("success" if ok else "warning", message)
        self.profileSaved.emit(ok, message)

    def start_boot(self) -> None:
        self._boot_token += 1
        token = self._boot_token
        try:
            plan = self.engine.start_boot()
        except Exception as exc:  # noqa: BLE001
            message = f"Backend failed to start \u00b7 {exc}"
            self.notify("error", message)
            self.bootFinished.emit(False, message)
            return
        if not isinstance(plan, dict):
            message = "Backend failed to start \u00b7 invalid boot plan"
            self.notify("error", message)
            self.bootFinished.emit(False, message)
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
            self.notify("success" if ok else "error", message)
            self.providerTestFinished.emit(provider_id, ok, message)

        QTimer.singleShot(0, self, _emit)

    def resolve_models(self, provider_id: str, config: dict[str, Any] | None = None) -> None:
        self._models_serial += 1
        serial = self._models_serial
        pid = str(provider_id or "").strip()
        payload = dict(config) if isinstance(config, dict) else {}
        if not pid:
            QTimer.singleShot(
                0,
                self,
                lambda s=serial: self._relay_models(s, "", False, [], "No provider selected."),
            )
            return

        def _job() -> Any:
            getter = getattr(self.engine, "get_models", None)
            if not callable(getter):
                return {
                    "ok": False,
                    "models": [],
                    "message": "Model listing is unavailable: the engine does not implement get_models().",
                }
            if (
                getattr(type(self.engine), "get_models", None) is getattr(Engine, "get_models", None)
                and getattr(self.engine, "resolver", None) is None
            ):
                return {
                    "ok": False,
                    "models": [],
                    "message": "Model listing is unavailable: the engine was created without a resolver.",
                }
            return _invoke_engine_models(getter, pid, dict(payload))

        self._model_pool.start(_ModelWorker(self._model_bus, serial, pid, _job))

    def _on_models_job_finished(self, serial: int, provider_id: str, result: Any) -> None:
        if serial != self._models_serial:
            return
        ok, models, message = _models_result(result, provider_id)
        self._relay_models(serial, provider_id, ok, models, message)

    def _on_models_job_failed(self, serial: int, provider_id: str, message: str) -> None:
        if serial != self._models_serial:
            return
        detail = str(message or "").strip() or "unknown backend failure"
        self._relay_models(
            serial,
            provider_id,
            False,
            [],
            f"Could not resolve models for {provider_id or 'provider'}: {detail}",
        )

    def _relay_models(
        self,
        serial: int,
        provider_id: str,
        ok: bool,
        models: list[str],
        message: str,
    ) -> None:
        if serial != self._models_serial:
            return
        self.modelsResolved.emit(provider_id, bool(ok), list(models), message)

    def submit_message(self, text: str) -> bool:
        try:
            accepted = bool(self.engine.submit_message(text))
        except Exception as exc:  # noqa: BLE001
            self.notify("error", f"Backend failed to accept the message: {exc}")
            return False
        self.messageReceived.emit(text)
        return accepted

    def submit_quick_action(self, key: str) -> None:
        try:
            self.engine.submit_quick_action(key)
        except Exception:  # noqa: BLE001
            return None

    def shutdown(self) -> None:
        unsubscribe = getattr(self, "_unsubscribe_notifier", None)
        if callable(unsubscribe):
            self._unsubscribe_notifier = None
            unsubscribe()
        self._boot_token += 1
        self._test_serial += 1
        self._models_serial += 1
        self._model_pool.clear()
        self._model_pool.waitForDone(2000)
        try:
            self.engine.shutdown()
        except Exception:  # noqa: BLE001
            return None

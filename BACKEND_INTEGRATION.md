# Backend integration guide

Aether is split the same way as ForgeX: each layer has one job and the controller is the only seam between the UI and the backend engine.

```text
main.py (composition root)
  ├─ core/engine.py           Engine — backend engine
  ├─ ui/controller/           AetherController — controller seam
  └─ ui/                      SplashScreen, OnboardingWindow, MainWindow (controller-only)
```

- **Engine** (`core/engine.py`, `Engine`) owns everything real: profile/provider state, API clients, model calls, API-key storage, memory, history and personality modules. The shipped `Engine` is a preview engine: it keeps setup in memory for the session only, returns an offline boot sequence, fails connection tests honestly, and `submit_message()` returns `False`. It never fakes success.
- **Controller** (`ui/controller/aether_controller.py`, `AetherController`) is the single seam. It owns a reference to the engine (`controller.engine`), exposes the methods the UI calls, forwards engine signals to the UI, and catches engine exceptions so a failure becomes an honest status rather than a crash. UI widgets only ever receive the controller.
- **Composition root** (`main.py`) creates the `QApplication`, the engine, and the controller, then injects the controller into the splash, wizard and main window. No UI widget imports `core.engine`.

The controller stays thin on purpose. Put real backend work inside your `Engine` implementation (you can split it into handlers/engine modules under `core/` later); keep the controller focused on wiring the UI to that engine.

## 1. Wiring your engine

Subclass `Engine` so every required signal exists with the right signature, then inject your engine in `main.py`:

```python
from core.engine import Engine
from ui.controller import AetherController

engine = Engine()                             # your engine (or a subclass of Engine)
controller = AetherController(engine=engine, parent=app)
```

`AetherController` accepts any `QObject` that provides the socket surface in §2. Subclassing `Engine` is the safe default because it guarantees the signals and gives you honest preview fallbacks for anything you do not override.

```python
from core.engine import Engine


class MyEngine(Engine):
    ...

If no engine is passed, `AetherController` creates a preview `Engine` (useful for isolated UI tests). The real app always injects the engine in `main.py`. There is no environment-variable plugin loader; injection happens in the composition root like ForgeX.

## 2. Socket surface

The tables below describe the engine contract. `AetherController` forwards every engine signal with the same name/signature and exposes every method below to the UI.

### UI → controller → engine methods

| Method | When Aether calls it | Expected behaviour |
| --- | --- | --- |
| `is_connected() -> bool` | Splash footer, wizard summary, Settings status labels, info toast | Return `True` only when your engine is actually attached. Used for labels, never to fake data. |
| `get_profile() -> dict` | At startup before the splash, and when the Settings page builds its summary | Return the saved profile dict (§4.1). Empty `{}` or missing keys are treated as first-run defaults. Must be fast and non-blocking. |
| `get_providers() -> list[dict]` | When the wizard builds its provider step and when Settings builds the API-key connector cards | Return the provider catalog the UI may offer (§4.2). Must be fast and non-blocking. |
| `save_profile(profile: dict) -> None` | After the first-run wizard finishes, or when the user clicks **Save connector** in Settings | Persist the profile and provider config, including the API key on first run or from the Settings editor (§4.3). Emit `profileChanged` with the canonical stored profile (key removed/blank) and `profileSaved(ok, message)`. |
| `start_boot() -> None` | Splash becomes visible (~60 ms after show) | Begin startup checks and emit the boot signals in §2.2. Return quickly; do work asynchronously. |
| `test_provider(provider_id: str, config: dict) -> None` | User clicks **Test connection** in the wizard or in Settings → API key connector | Probe the provider through your own client, then emit `providerTestFinished(provider_id, ok, message)` exactly once. |
| `submit_message(text: str) -> bool` | User sends a chat message | Return `True` only if accepted (reply later via `responseReady`). Return `False` to let the UI show the honest "not connected" notice. |
| `submit_quick_action(key: str) -> None` | User clicks a welcome suggestion card | Optional hook to pre-warm a handler. The UI still inserts the starter prompt into the composer; the user presses Send. |
| `shutdown() -> None` | App is about to quit | Stop threads, close sockets/DB handles. Keep it fast and exception-safe. |

### Engine → controller → UI signals

| Signal | Payload | Consumed by | Meaning |
| --- | --- | --- | --- |
| `bootStarted()` | — | Splash | Boot checks began. |
| `bootStep(key, label, state, detail)` | `str, str, str, str` | Splash checklist | Update one startup check (§4.4). |
| `bootFinished(ok, summary)` | `bool, str` | Splash | Finish the boot sequence; `summary` becomes the status line. |
| `profileChanged(profile)` | `dict` | Main window, Settings | Stored profile changed (canonical names/provider). UI re-renders names, greeting, Settings profile/network rows and active provider badge. Do not include the API key. |
| `providersChanged(providers)` | `list[dict]` | Onboarding wizard, Settings | Provider catalog changed; UI rebuilds the provider selector and Settings connector cards. Same item shape as `get_providers()`. |
| `profileSaved(ok, message)` | `bool, str` | Main window top bar/toast, Settings editor | Acknowledge `save_profile`. `message` is shown as status; failures also surface as a toast. Keep it short. |
| `providerTestFinished(provider_id, ok, message)` | `str, bool, str` | Onboarding wizard, Settings editor | Result of a connection test. `provider_id` must match the tested provider. |
| `statusChanged(text)` | `str` | Main window top bar | Quiet status update; safe to emit anytime. |
| `responseReady(text)` | `str` | Main window transcript | Assistant reply for an accepted message. |
| `coreStateChanged(state)` | `str` | Main window core | Ask the UI to show `"idle"`, `"listening"`, `"thinking"`, or `"executing"`. Invalid values are ignored. |
| `messageReceived(text)` | `str` | Available to callers | Echo of the submitted message (the preview engine emits this). |

All signals are standard Qt `Signal` attributes on the engine `QObject`; `AetherController` re-emits each one so the UI connects only to the controller.

## 3. Startup lifecycle

1. `main.py` creates the `QApplication`, the engine, and `AetherController(engine=engine, parent=app)`.
2. It calls `controller.get_profile()` once and passes the profile dict to the splash, wizard and main window.
3. `SplashScreen(controller, profile)` is shown and calls `controller.start_boot()`.
4. Your engine reports the standard checks through `bootStep(...)`:

   | `key` | Default label | What it represents |
   | --- | --- | --- |
   | `memory` | `Memory modules` | Memory store / vector index / notes attached |
   | `history` | `Conversation history` | Restorable transcripts found |
   | `personality` | `Personality modules` | Tone/behaviour packs loaded |

   `label` overrides the visible row title. `state` must be one of `pending`, `checking`, `ready`, `warning`, `offline`, `error`. `detail` is the short right-aligned status text (for example `12 memories indexed` or `No history yet`). Emit `checking` before an asynchronous check and a terminal state afterwards.
5. Emit `bootFinished(ok, summary)` when all checks settle. `ok=True` is for a healthy boot; `ok=False` for preview/offline/partial boots. Aether keeps reported steps and marks any still-pending rows `Not reported by backend` instead of inventing success.
6. The splash has a 15-second watchdog. If `bootFinished` has not arrived it shows `Startup checks timed out · continuing in preview` and moves on.
7. If `profile["onboarding_complete"]` is `False`, `OnboardingWindow(controller, profile)` opens. The wizard calls `controller.get_providers()` to populate the provider step and `controller.test_provider()` for connection tests.
8. When the wizard finishes it emits the completed profile dict. `main.py` opens `MainWindow(controller=controller, profile=...)` and calls `controller.save_profile(result)`, which hands the API key typed in the wizard to your engine.
9. Returning users skip the wizard and go straight to `MainWindow(controller=controller, profile=...)`; `save_profile` is not called on launch.

```text
main.py
  ├─ engine = Engine()
  ├─ controller = AetherController(engine=engine, parent=app)
  ├─ controller.get_profile() ──────► profile dict
  ├─ SplashScreen(controller, profile).begin()
  │     └─ controller.start_boot() ──► engine.start_boot()
  │           ◄── bootStarted / bootStep... / bootFinished
  ├─ first run: OnboardingWindow(controller, profile)
  │     ├─ controller.get_providers() ──► engine.get_providers()
  │     ├─ controller.test_provider() ──► providerTestFinished
  │     └─ finished(profile)
  ├─ MainWindow(controller=controller, profile=...)
  │     └─ controller.save_profile(profile) ──► profileChanged / profileSaved
  └─ chat / quick actions ─────────► controller.submit_message / submit_quick_action
        ◄── responseReady / statusChanged / coreStateChanged
  aboutToQuit ──────────────────────► controller.shutdown() ──► engine.shutdown()
```

If the user closes the first-run wizard without finishing, the app exits.

## 4. Data shapes

### 4.1 Profile dict

Returned by `get_profile()`, emitted by `profileChanged`, and sent to `save_profile()`. Only these keys are read by the UI; any extra keys you return from `get_profile()` are preserved by the wizard and handed back to `save_profile()`.

```json
{
  "companion_name": "Aether",
  "user_name": "Wither",
  "onboarding_complete": true,
  "provider": {
    "id": "openai",
    "label": "OpenAI",
    "api_key": "sk-...",
    "base_url": "https://api.openai.com/v1",
    "model": "gpt-4o-mini"
  }
}
```

- `companion_name` — the companion's display name. UI default `Aether`, max 22 characters.
- `user_name` — what the companion calls the user. UI default `Wither`, max 22 characters.
- `onboarding_complete` — `false`/missing opens the first-run wizard; `true` opens the workspace directly.
- `provider` — `null` or omitted when the user skipped provider setup. Otherwise the provider config object below.

### 4.2 Provider catalog item

Returned by `get_providers()` and `providersChanged`. The wizard uses these fields to build the selector and fill defaults:

```json
{
  "id": "openai",
  "label": "OpenAI",
  "hint": "Official OpenAI API for GPT models.",
  "base_url": "https://api.openai.com/v1",
  "model": "gpt-4o-mini",
  "key_placeholder": "sk-...",
  "requires_key": true
}
```

| Key | Required | Meaning |
| --- | --- | --- |
| `id` | yes | Stable identifier sent back in provider configs. Items without an `id` are ignored; duplicate ids keep the first. |
| `label` | no | Visible name in the combo and summary. Falls back to `id`. |
| `hint` | no | One-line explanation under the selector. |
| `base_url` | no | Default base URL pre-filled when this provider is selected. |
| `model` | no | Default model pre-filled when selected. |
| `key_placeholder` | no | Placeholder for the API-key field. |
| `requires_key` | no | Defaults to `true`. When `false`, the key field is disabled and the wizard sends `api_key: ""` (useful for local runtimes like Ollama). |

The UI never hardcodes provider names or endpoints; everything comes from `get_providers()`. If the list is empty, the wizard shows a notice and lets the user skip provider setup (or configure one later). `providersChanged(list)` can be emitted at any time to refresh the selector.

### 4.3 Provider config object

Passed back to your backend in two places:

1. `test_provider(provider_id, config)` while the user tests a connection.
2. `save_profile(profile)` inside `profile["provider"]` when the wizard finishes.

```json
{
  "id": "openrouter",
  "label": "OpenRouter",
  "api_key": "sk-or-...",
  "base_url": "https://openrouter.ai/api/v1",
  "model": "anthropic/claude-3.5-sonnet"
}
```

`api_key` is held in memory by the UI only for the duration of the wizard and the `save_profile` call. The UI does not write it to disk, logs or any settings store. Your engine owns persistence (Windows Credential Manager, DPAPI, keyring, etc.). When returning the profile from `get_profile()` or `profileChanged`, omit `api_key` or set it to `""`; the UI never needs it again.

### 4.4 `bootStep(key, label, state, detail)`

- Keys: use `memory`, `history`, `personality` to update the standard rows. Additional unique keys are appended as extra rows and the splash grows to fit them; keep them to a small number so the window stays on screen.
- States: `"pending" | "checking" | "ready" | "warning" | "offline" | "error"`.
- Detail: short single-line text; long text is elided.
- Rows start as `pending` before your first signal.

### 4.5 `submit_message(text)`

Return `True` only if your engine accepted the message and will emit `responseReady(reply_text)` later. The UI shows the user bubble immediately, sets the core to `thinking`, and waits. You may emit `coreStateChanged("executing")` while running tools and `coreStateChanged("thinking")`/`"idle"` afterwards; `responseReady` appends the assistant bubble and returns the core to `idle`.

Return `False` (or raise, though raising is not recommended) when no conversation engine is attached. The UI then shows the preview notice once and returns the core to `idle` after a short beat. Never return `True` without eventually emitting `responseReady`, or the core stays in `thinking` until the user interacts again.

### 4.6 Quick action keys (`submit_quick_action(key)`)

| key | Inserts into composer |
| --- | --- |
| `daily_recap` | `Give me a recap of my day.` |
| `weekly_draft` | `Draft my weekly update from my notes.` |
| `quick_reminder` | `Remind me to call Sarah on Friday.` |
| `focus_time` | `Block 10 AM tomorrow for focus time.` |

### 4.7 Settings surface contract

`SettingsPage` (`ui/components/settings_page.py`) is the page opened from the main sidebar's Settings button. It has a left tab rail and needs **no additional engine methods or signals beyond §2**. Everything it displays or submits is derived from the profile dict (§4.1), provider catalog (§4.2), provider config (§4.3) and the existing controller sockets.

| Tab key | Visible tab | Contents | Data source | Engine interaction |
| --- | --- | --- | --- | --- |
| `preferences` | Preferences | Interface animations toggle; companion profile summary rows (companion, user, profile source) | `ui.motion.motion.enabled` (UI-only); `profile["companion_name"]`, `profile["user_name"]`; `is_connected()` for the profile-source label | None. Motion is an in-session UI preference and is never sent to the engine or stored in the profile. |
| `network` | Network | Read-only connection status rows: Engine, Routing, Active provider, Model, Base URL; policy note | `is_connected()`; `profile["provider"]` (`label`, `model`, `base_url`); Routing is the fixed label `Controller → backend engine` | None. Network transport, proxies and endpoints are owned by your engine. The UI never opens connections itself. |
| `api_keys` | API key connector | Provider catalog cards; **Edit** opens an inline editor (API key, Base URL, Model) with **Test connection** and **Save connector**; bottom status line | `get_providers()` / `providersChanged`; active card comes from `profile["provider"]["id"]` | `test_provider(provider_id, config)` and `save_profile(profile)`; results arrive through `providerTestFinished`, `profileChanged` and `profileSaved`. |

Behaviour details:

- **Provider cards** use the §4.2 catalog shape: `label`, `hint`, optional `model` / `base_url`, and an "API key required" / "No API key required" note from `requires_key`. The card whose `id` equals `profile["provider"]["id"]` is marked `ACTIVE`. Items without an `id` are ignored and duplicate ids keep the first. If the catalog is empty, the tab shows a "No providers offered" notice instead of cards.
- **Opening the editor** for a provider pre-fills `base_url` and `model` from the active profile provider when the ids match, otherwise from the catalog defaults. The API-key field is always cleared on open and never pre-filled. When `requires_key` is `false`, the key field is disabled and the submitted `api_key` is `""`.
- **Test connection** sends the provider id and a §4.3 config object to `controller.test_provider`:

  ```json
  {
    "id": "openai",
    "label": "OpenAI",
    "api_key": "sk-...",
    "base_url": "https://api.openai.com/v1",
    "model": "gpt-4o-mini"
  }
  ```

  `providerTestFinished(provider_id, ok, message)` updates the editor status. Results for a different `provider_id` are ignored, and the editor shows `No response from the backend engine.` after an 8-second watchdog. Testing does not save the profile.
- **Save connector** copies the current profile, replaces `profile["provider"]` with the same config object, clears the API-key field in the UI, and calls `controller.save_profile(profile)`. The engine should persist the API key securely, then emit `profileChanged` with the canonical profile (provider without `api_key`) and `profileSaved(ok, message)` with a short status. `profileChanged` refreshes the active card, Preferences summary and Network rows; `profileSaved` is shown in the editor status. MainWindow also surfaces `profileSaved` messages in the top bar and failures as a toast.
- **Live updates**: `providersChanged(providers)` rebuilds the cards and closes the editor if the provider being edited was removed. `profileChanged(profile)` re-renders the active provider badge and summary rows. `is_connected()` is read when the page or profile refreshes, so an engine can return `True` once it is genuinely attached.
- **No persistence in the UI**: the API key exists only in the editor field and the in-memory `save_profile` call. The Settings page never writes keys or profile data to disk. With the shipped preview `Engine`, saving a connector emits `profileSaved(False, "Preview mode · setup kept for this session only; no backend persisted it.")` and the change lasts for the current session only.

## 5. Threading and lifetime

- Construct the engine and controller on the main thread in `main.py`. Qt queues signals to the splash, wizard and main window on the main thread automatically.
- You may emit signals from worker threads as long as they are emitted through your engine `QObject`; `AetherController` forwards them and queued connections handle the hop to the UI thread. Never touch widgets from your threads.
- Keep every method non-blocking (`get_profile`, `get_providers`, `save_profile`, `start_boot`, `test_provider`, `submit_message`, `submit_quick_action`). Use `QTimer.singleShot`, `QThreadPool`, `QThread`, asyncio bridges or `qasync` as you prefer; the UI only reacts to methods' return values and signals.
- `test_provider` results must carry the provider id the requesting surface currently shows; stale results for another provider are ignored. Both the first-run wizard and Settings → API key connector time out a test after 8 seconds.
- `shutdown()` is called from `QApplication.aboutToQuit` through `controller.shutdown()`; stop threads and close resources there.
- `AetherController` catches failures from `get_profile`, `get_providers`, `save_profile`, `test_provider`, `start_boot`, `submit_message`, `submit_quick_action`, `is_connected` and `shutdown`, turning them into safe defaults or honest failure signals. Keeping overrides exception-safe is still expected.

## 6. UI-side notes

- UI widgets talk only to `AetherController`; they never import `core.engine` and never access `controller.engine` directly.
- Names, greeting text and time-of-day line are rendered locally by `ui/greeting.py`. The heading, sidebar wordmark, composer placeholder, window title and holo core caption follow `companion_name` / `user_name` from the profile dict.
- Interface motion is a UI-only, in-session preference (Settings → Preferences → Interface animations). It is not persisted or included in the profile dict.
- Settings → Network is a read-only view over `is_connected()` and the stored provider config; network/proxy configuration belongs in your engine. Settings → API key connector uses the same provider catalog and config shapes as the onboarding wizard (§4.7) and sends API keys in memory only.
- The composer's Connect, Attachments, Model selector and microphone buttons remain preview-only placeholders.
- The preview engine (`Engine`) returns an in-memory default profile, a built-in sample provider catalog, `offline` boot steps, failed provider tests, and `submit_message() -> False`. It is used whenever `AetherController` is created without an injected engine (for example `MainWindow()` in isolated UI tests).

## 7. Minimal example backend

`my_engine.py`:

```python
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, QTimer

from core.engine import Engine


class MyEngine(Engine):
    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._profile: dict[str, Any] = {
            "companion_name": "Aether",
            "user_name": "Wither",
            "onboarding_complete": False,
            "provider": None,
        }
        self._memory_ok = False
        self._history_ok = False
        self._pending_reply = ""

    def is_connected(self) -> bool:
        return True

    def get_profile(self) -> dict[str, Any]:
        return dict(self._profile)

    def get_providers(self) -> list[dict[str, Any]]:
        return [
            {
                "id": "openai",
                "label": "OpenAI",
                "hint": "Official OpenAI API for GPT models.",
                "base_url": "https://api.openai.com/v1",
                "model": "gpt-4o-mini",
                "key_placeholder": "sk-...",
                "requires_key": True,
            },
            {
                "id": "ollama",
                "label": "Ollama (local)",
                "hint": "Local Ollama runtime; no API key needed.",
                "base_url": "http://localhost:11434/v1",
                "model": "llama3.2",
                "key_placeholder": "No key needed for local Ollama",
                "requires_key": False,
            },
        ]

    def save_profile(self, profile: dict[str, Any]) -> None:
        provider = profile.get("provider")
        stored_provider = None
        if isinstance(provider, dict):
            # Store the API key securely here on first receipt (e.g. keyring).
            stored_provider = {
                "id": str(provider.get("id") or ""),
                "label": str(provider.get("label") or ""),
                "base_url": str(provider.get("base_url") or ""),
                "model": str(provider.get("model") or ""),
            }
        stored = {
            "companion_name": str(profile.get("companion_name") or "Aether"),
            "user_name": str(profile.get("user_name") or "Wither"),
            "onboarding_complete": True,
            "provider": stored_provider,
        }
        self._profile = stored
        self.profileChanged.emit(dict(stored))
        self.profileSaved.emit(True, "Setup saved")

    def start_boot(self) -> None:
        self.bootStarted.emit()
        self.bootStep.emit("memory", "Memory modules", "checking", "Opening local store…")
        QTimer.singleShot(120, self._memory_done)
        self.bootStep.emit("history", "Conversation history", "checking", "Scanning transcript store…")
        QTimer.singleShot(200, self._history_done)
        self.bootStep.emit("personality", "Personality modules", "checking", "Loading packs…")
        self.bootStep.emit("personality", "Personality modules", "ready", "Default companion tone")

    def _maybe_finish(self) -> None:
        if self._memory_ok and self._history_ok:
            self.bootFinished.emit(True, "Backend ready")
            self.statusChanged.emit("Backend ready")

    def _memory_done(self) -> None:
        self._memory_ok = True
        self.bootStep.emit("memory", "Memory modules", "ready", "0 memories indexed")
        self._maybe_finish()

    def _history_done(self) -> None:
        self._history_ok = True
        self.bootStep.emit("history", "Conversation history", "ready", "No saved threads yet")
        self._maybe_finish()

    def test_provider(self, provider_id: str, config: dict[str, Any]) -> None:
        # Replace with a real lightweight probe through your provider client.
        ok = bool(config.get("base_url"))
        message = "Endpoint reachable" if ok else "Base URL is required"
        QTimer.singleShot(150, lambda: self.providerTestFinished.emit(provider_id, ok, message))

    def submit_message(self, text: str) -> bool:
        self.messageReceived.emit(text)
        self.coreStateChanged.emit("thinking")
        self._pending_reply = f"Echo: {text}"
        QTimer.singleShot(600, self._reply)
        return True

    def _reply(self) -> None:
        self.responseReady.emit(self._pending_reply)

    def shutdown(self) -> None:
        self._profile = {}
```

Wire it in `main.py` by replacing the preview engine construction:

```python
from my_engine import MyEngine

engine = MyEngine()
controller = AetherController(engine=engine, parent=app)
```

## 8. Files involved

- `core/engine.py` — `Engine` contract and preview implementation (default profile, sample provider catalog, preview boot script).
- `ui/controller/aether_controller.py` — `AetherController`, the single UI↔engine seam (forwards signals, calls engine methods, guards failures).
- `main.py` — composition root: app → engine → controller → splash → first-run wizard → main window; `save_profile`; shutdown lifecycle.
- `ui/greeting.py` — UI-only name cleaning and time-of-day greeting text.
- `ui/splash.py` — boot checklist UI, watchdog and connection label (controller-only).
- `ui/onboarding.py` — four-step wizard, provider catalog consumption, connection test UI (controller-only).
- `ui/main_window.py` — controller signal wiring, profile rendering, chat/quick action dispatch (controller-only).
- `ui/components/pages.py` — Tools, Memory and Permissions placeholder pages.
- `ui/components/settings_page.py` — Settings sidebar tabs (Preferences, Network, API key connector), provider catalog cards and connector editor (§4.7).
- `ui/components/chat_workspace.py` — greeting hero, suggestion cards, transcript, composer.
- `ui/components/message_composer.py` — composer placeholder derived from companion name.

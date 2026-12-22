# Backend integration guide

Aether is split the same way as ForgeX: each layer has one job and the controller is the only seam between the UI and the backend engine.

```text
main.py (composition root)
  ├─ core/engine.py           Engine — backend engine
  ├─ ui/controller/           AetherController — controller seam
  └─ ui/                      SplashScreen, OnboardingWindow, MainWindow (controller-only)
```

- **Engine** (`core/engine.py`, `Engine`) owns everything real: profile/provider state, API clients, model calls, API-key storage, memory, history and personality modules. It is a plain Python object with no Qt imports, no `QObject` inheritance and no signals. Methods return plain data or `(ok, message)` results. The shipped `Engine` is a preview engine: it keeps setup in memory for the session only, returns an offline boot plan, fails connection tests honestly, and `submit_message()` returns `False`. It never fakes success.
- **Controller** (`ui/controller/aether_controller.py`, `AetherController`) is the single seam and the only Qt object in the backend link. It owns a reference to the engine (`controller.engine`), calls engine methods, turns their return values into Qt signals on the Qt event loop, and catches engine exceptions so a failure becomes an honest status rather than a crash. UI widgets only ever receive the controller.
- **Composition root** (`main.py`) creates the `QApplication`, the engine, and the controller, then injects the controller into the splash, wizard and main window. No UI widget imports `core.engine`.

The controller stays thin on purpose. Put real backend work inside your `Engine` implementation (you can split it into handlers/engine modules under `core/` later); keep the controller focused on calling that engine and emitting UI signals. The engine must never import Qt, connect to UI objects, or emit signals.

## 1. Wiring your engine

Subclass `Engine` with plain Python methods, then inject your engine in `main.py`:

```python
from core.engine import Engine
from ui.controller import AetherController

engine = Engine()                             # your engine (or a plain-Python subclass)
controller = AetherController(engine=engine, parent=app)
```

`AetherController` accepts any plain object that provides the method surface in §2. Subclassing `Engine` is the safe default because it gives you honest preview fallbacks for anything you do not override.

If no engine is passed, `AetherController` creates a preview `Engine` (useful for isolated UI tests). The real app always injects the engine in `main.py`. There is no environment-variable plugin loader; injection happens in the composition root like ForgeX.

## 2. Socket surface

The tables below describe the contract. The engine exposes the methods below and returns plain values; `AetherController` exposes the same methods to the UI and is the sole emitter of the Qt signals in §2.2.

### UI → controller → engine methods

| Method | When Aether calls it | Expected behaviour |
| --- | --- | --- |
| `is_connected() -> bool` | Splash footer, wizard summary, Settings status labels, info toast | Return `True` only when your engine is actually attached. Used for labels, never to fake data. |
| `get_profile() -> dict` | At startup before the splash, and when the Settings page builds its summary | Return the saved profile dict (§4.1). Empty `{}` or missing keys are treated as first-run defaults. Must be fast and non-blocking. |
| `get_providers() -> list[dict]` | When the wizard builds its provider step and when Settings builds the API-key connector cards | Return the provider catalog the UI may offer (§4.2). Must be fast and non-blocking. |
| `save_profile(profile: dict) -> tuple[bool, str]` | After the first-run wizard finishes, or when the user clicks **Save connector** in Settings | Persist or update the profile and provider config, including the API key on first run or from the Settings editor (§4.3). Return `(ok, message)`; `message` is a short status line. The controller then re-reads `get_profile()` and emits `profileChanged` (canonical profile, key removed/blank) and `profileSaved(ok, message)`. |
| `start_boot() -> dict` | Splash becomes visible (~60 ms after show) | Return a boot plan (§4.4) with `started`, `steps`, `ok`, `summary` and optional `finish_delay_ms`. The controller emits `bootStarted`, schedules each `bootStep` at its `delay_ms`, then emits `statusChanged(summary)` and `bootFinished(ok, summary)`. Return `{"started": False, ...}` to ignore a duplicate call. |
| `test_provider(provider_id: str, config: dict) -> tuple[bool, str]` | User clicks **Test connection** in the wizard or in Settings → API key connector | Probe the provider through your own client and return `(ok, message)`. The controller emits `providerTestFinished(provider_id, ok, message)` asynchronously; a newer test call supersedes an older pending result. |
| `submit_message(text: str) -> bool` | User sends a chat message | Return `True` only if accepted. The controller emits `messageReceived(text)` and returns the bool. Return `False` to let the UI show the honest "not connected" notice. |
| `submit_quick_action(key: str) -> None` | User clicks a welcome suggestion card | Optional hook to pre-warm a handler. The UI still inserts the starter prompt into the composer; the user presses Send. |
| `shutdown() -> None` | App is about to quit | Stop threads, close sockets/DB handles. Keep it fast and exception-safe. The controller cancels pending boot/test timers before calling it. |

### Controller → UI signals

These Qt `Signal` attributes live on `AetherController` only. The engine has no signals and never emits anything.

| Signal | Payload | Consumed by | Meaning |
| --- | --- | --- | --- |
| `bootStarted()` | — | Splash | Boot checks began (controller accepted a boot plan). |
| `bootStep(key, label, state, detail)` | `str, str, str, str` | Splash checklist | Update one startup check from the boot plan (§4.4). |
| `bootFinished(ok, summary)` | `bool, str` | Splash | Finish the boot sequence; `summary` becomes the status line. |
| `profileChanged(profile)` | `dict` | Main window, Settings | Stored profile changed (canonical names/provider). Emitted by the controller after `save_profile()`. UI re-renders names, greeting, Settings profile/network rows and active provider badge. Do not include the API key. |
| `providersChanged(providers)` | `list[dict]` | Onboarding wizard, Settings | Provider catalog changed; UI rebuilds the provider selector and Settings connector cards. Same item shape as `get_providers()`. Reserved for controller-driven refreshes; the preview catalog is static. |
| `profileSaved(ok, message)` | `bool, str` | Main window top bar/toast, Settings editor | Result of `save_profile()`. `message` is shown as status; failures also surface as a toast. Keep it short. |
| `providerTestFinished(provider_id, ok, message)` | `str, bool, str` | Onboarding wizard, Settings editor | Result of a connection test from `test_provider()`. `provider_id` matches the tested provider. |
| `statusChanged(text)` | `str` | Main window top bar | Quiet status update; emitted on boot completion and available for controller-side backend bridges. |
| `responseReady(text)` | `str` | Main window transcript | Assistant reply for an accepted message; available for a controller-side backend bridge. |
| `coreStateChanged(state)` | `str` | Main window core | Ask the UI to show `"idle"`, `"listening"`, `"thinking"`, or `"executing"`. Invalid values are ignored. |
| `messageReceived(text)` | `str` | Available to callers | Echo emitted by the controller when `submit_message(text)` is called successfully. |

When you add a live conversation backend later, keep the engine Qt-free and add the worker/event bridge on the controller side (like ForgeX): run the blocking engine call on a controller worker, then emit `responseReady`, `statusChanged` and `coreStateChanged` from the controller.

## 3. Startup lifecycle

1. `main.py` creates the `QApplication`, the engine, and `AetherController(engine=engine, parent=app)`.
2. It calls `controller.get_profile()` once and passes the profile dict to the splash, wizard and main window.
3. `SplashScreen(controller, profile)` is shown and calls `controller.start_boot()`.
4. `engine.start_boot()` returns a boot plan. The controller emits `bootStarted()`, then schedules each planned step through `bootStep(key, label, state, detail)` using its `delay_ms`:

   | `key` | Default label | What it represents |
   | --- | --- | --- |
   | `memory` | `Memory modules` | Memory store / vector index / notes attached |
   | `history` | `Conversation history` | Restorable transcripts found |
   | `personality` | `Personality modules` | Tone/behaviour packs loaded |

   `label` overrides the visible row title. `state` must be one of `pending`, `checking`, `ready`, `warning`, `offline`, `error`. `detail` is the short right-aligned status text (for example `12 memories indexed` or `No history yet`). Include a `checking` step before a terminal step when you want the splash to show progress.
5. After the plan's `finish_delay_ms` (or last step delay + 130 ms when omitted), the controller emits `statusChanged(summary)` and `bootFinished(ok, summary)`. `ok=True` is for a healthy boot; `ok=False` for preview/offline/partial boots. Aether keeps reported steps and marks any still-pending rows `Not reported by backend` instead of inventing success.
6. The splash has a 15-second watchdog. If `bootFinished` has not arrived it shows `Startup checks timed out · continuing in preview` and moves on.
7. If `profile["onboarding_complete"]` is `False`, `OnboardingWindow(controller, profile)` opens. The wizard calls `controller.get_providers()` to populate the provider step and `controller.test_provider()` for connection tests; the controller turns the engine's `(ok, message)` return into `providerTestFinished`.
8. When the wizard finishes it emits the completed profile dict. `main.py` opens `MainWindow(controller=controller, profile=...)` and calls `controller.save_profile(result)`, which hands the API key typed in the wizard to your engine. The controller re-reads `get_profile()` and emits `profileChanged` and `profileSaved`.
9. Returning users skip the wizard and go straight to `MainWindow(controller=controller, profile=...)`; `save_profile` is not called on launch.

```text
main.py
  ├─ engine = Engine()                         # plain Python object
  ├─ controller = AetherController(engine=engine, parent=app)  # QObject seam
  ├─ controller.get_profile() ──────► engine.get_profile() ──► profile dict
  ├─ SplashScreen(controller, profile).begin()
  │     └─ controller.start_boot() ──► engine.start_boot() ──► boot plan
  │           ◄── bootStarted / bootStep... / bootFinished (Qt signals from controller)
  ├─ first run: OnboardingWindow(controller, profile)
  │     ├─ controller.get_providers() ──► engine.get_providers()
  │     ├─ controller.test_provider() ──► engine.test_provider() ──► providerTestFinished
  │     └─ finished(profile)
  ├─ MainWindow(controller=controller, profile=...)
  │     └─ controller.save_profile(profile) ──► engine.save_profile()
  │           ◄── profileChanged / profileSaved
  └─ chat / quick actions ─────────► controller.submit_message / submit_quick_action
        ◄── messageReceived / responseReady / statusChanged / coreStateChanged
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

### 4.4 Boot plan and `bootStep(key, label, state, detail)`

`start_boot()` returns a plain dict:

```json
{
  "started": true,
  "steps": [
    {
      "delay_ms": 0,
      "key": "memory",
      "label": "Memory modules",
      "state": "checking",
      "detail": "Opening local store..."
    },
    {
      "delay_ms": 120,
      "key": "memory",
      "label": "Memory modules",
      "state": "ready",
      "detail": "0 memories indexed"
    }
  ],
  "ok": true,
  "summary": "Backend ready",
  "finish_delay_ms": 260
}
```

- Keys: use `memory`, `history`, `personality` to update the standard rows. Additional unique keys are appended as extra rows and the splash grows to fit them; keep them to a small number so the window stays on screen.
- States: `"pending" | "checking" | "ready" | "warning" | "offline" | "error"`.
- Detail: short single-line text; long text is elided.
- Rows start as `pending` before the first `bootStep`. `delay_ms` is measured from `start_boot()`; missing delays default to `0`. The controller emits each step in plan order at its delay.

### 4.5 `submit_message(text)`

Return `True` only if your engine accepted the message. The UI shows the user bubble immediately, sets the core to `thinking`, and waits. Because the engine cannot emit Qt signals, a live conversation backend needs a controller-side worker/event bridge that runs the engine call and emits `responseReady(reply_text)`, `coreStateChanged("thinking" | "executing" | "idle")` and `statusChanged(text)` back on the UI thread.

Return `False` (or raise, though raising is not recommended) when no conversation engine is attached. The UI then shows the preview notice once and returns the core to `idle` after a short beat. Never return `True` without a controller bridge that eventually emits `responseReady`, or the core stays in `thinking` until the user interacts again.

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
- **Save connector** copies the current profile, replaces `profile["provider"]` with the same config object, clears the API-key field in the UI, and calls `controller.save_profile(profile)`. The engine should persist the API key securely and return `(ok, message)` with a short status. The controller re-reads `get_profile()` and emits `profileChanged` with the canonical profile (provider without `api_key`) and `profileSaved(ok, message)`. `profileChanged` refreshes the active card, Preferences summary and Network rows; `profileSaved` is shown in the editor status. MainWindow also surfaces `profileSaved` messages in the top bar and failures as a toast.
- **Live updates**: `providersChanged(providers)` rebuilds the cards and closes the editor if the provider being edited was removed. `profileChanged(profile)` re-renders the active provider badge and summary rows. `is_connected()` is read when the page or profile refreshes, so an engine can return `True` once it is genuinely attached.
- **No persistence in the UI**: the API key exists only in the editor field and the in-memory `save_profile` call. The Settings page never writes keys or profile data to disk. With the shipped preview `Engine`, saving a connector emits `profileSaved(False, "Preview mode · setup kept for this session only; no backend persisted it.")` and the change lasts for the current session only.

## 5. Threading and lifetime

- Construct the engine and controller on the main thread in `main.py`. The controller lives on the UI thread and emits all signals there; Qt timers schedule boot steps and deferred test results on the same event loop.
- The engine has no Qt imports and never emits signals. Keep blocking backend work out of `get_profile()` and `get_providers()` because the controller calls them directly. When you add slow network/model work, add a controller-side worker pool (as in ForgeX) that calls the engine off-thread and returns plain results to the controller; never touch widgets from workers.
- The shipped preview methods are fast (`save_profile`, `start_boot`, `test_provider`, `submit_message`, `submit_quick_action`). Boot pacing comes from the boot plan's `delay_ms` fields; the controller turns them into `QTimer` emissions.
- `test_provider` results must carry the provider id the requesting surface currently shows; the controller drops superseded results, and the UI ignores results for another provider. Both the first-run wizard and Settings → API key connector time out a test after 8 seconds.
- `shutdown()` is called from `QApplication.aboutToQuit` through `controller.shutdown()`; the controller invalidates pending boot/test callbacks and calls `engine.shutdown()`. Stop threads and close resources in `engine.shutdown()`.
- `AetherController` catches failures from `get_profile`, `get_providers`, `save_profile`, `test_provider`, `start_boot`, `submit_message`, `submit_quick_action`, `is_connected` and `shutdown`, turning them into safe defaults or honest failure signals. Keeping overrides exception-safe is still expected.

## 6. UI-side notes

- UI widgets talk only to `AetherController`; they never import `core.engine` and never access `controller.engine` directly.
- Names, greeting text and time-of-day line are rendered locally by `ui/greeting.py`. The heading, sidebar wordmark, composer placeholder, window title and holo core caption follow `companion_name` / `user_name` from the profile dict.
- Interface motion is a UI-only, in-session preference (Settings → Preferences → Interface animations). It is not persisted or included in the profile dict.
- Settings → Network is a read-only view over `is_connected()` and the stored provider config; network/proxy configuration belongs in your engine. Settings → API key connector uses the same provider catalog and config shapes as the onboarding wizard (§4.7) and sends API keys in memory only.
- The composer's Connect, Attachments, Model selector and microphone buttons remain preview-only placeholders.
- The preview engine (`Engine`) is a plain Python object that returns an in-memory default profile, a built-in sample provider catalog, an offline boot plan, failed provider-test results, and `submit_message() -> False`. It is used whenever `AetherController` is created without an injected engine (for example `MainWindow()` in isolated UI tests).

## 7. Minimal example backend

`my_engine.py`:

```python
from __future__ import annotations

from typing import Any

from core.engine import Engine


class MyEngine(Engine):
    def __init__(self) -> None:
        super().__init__()
        self._boot_started = False
        self._profile: dict[str, Any] = {
            "companion_name": "Aether",
            "user_name": "Wither",
            "onboarding_complete": False,
            "provider": None,
        }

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

    def save_profile(self, profile: dict[str, Any]) -> tuple[bool, str]:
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
        self._profile = {
            "companion_name": str(profile.get("companion_name") or "Aether"),
            "user_name": str(profile.get("user_name") or "Wither"),
            "onboarding_complete": True,
            "provider": stored_provider,
        }
        return True, "Setup saved"

    def start_boot(self) -> dict[str, Any]:
        if self._boot_started:
            return {"started": False, "steps": [], "ok": True, "summary": "Already booted"}
        self._boot_started = True
        return {
            "started": True,
            "steps": [
                {"delay_ms": 0, "key": "memory", "label": "Memory modules", "state": "checking", "detail": "Opening local store…"},
                {"delay_ms": 120, "key": "memory", "label": "Memory modules", "state": "ready", "detail": "0 memories indexed"},
                {"delay_ms": 130, "key": "history", "label": "Conversation history", "state": "checking", "detail": "Scanning transcript store…"},
                {"delay_ms": 250, "key": "history", "label": "Conversation history", "state": "ready", "detail": "No saved threads yet"},
                {"delay_ms": 260, "key": "personality", "label": "Personality modules", "state": "checking", "detail": "Loading packs…"},
                {"delay_ms": 320, "key": "personality", "label": "Personality modules", "state": "ready", "detail": "Default companion tone"},
            ],
            "ok": True,
            "summary": "Backend ready",
            "finish_delay_ms": 400,
        }

    def test_provider(self, provider_id: str, config: dict[str, Any]) -> tuple[bool, str]:
        # Replace with a real lightweight probe through your provider client.
        ok = bool(config.get("base_url"))
        message = "Endpoint reachable" if ok else "Base URL is required"
        return ok, message

    def submit_message(self, text: str) -> bool:
        # The preview returns False. For live replies, make this return True and
        # add a controller-side worker/event bridge that emits responseReady.
        return False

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

- `core/engine.py` — `Engine`, plain-Python backend contract and preview implementation (default profile, sample provider catalog, preview boot plan).
- `ui/controller/aether_controller.py` — `AetherController`, the single Qt UI↔engine seam (calls engine methods, owns signals/timers, guards failures).
- `main.py` — composition root: app → engine → controller → splash → first-run wizard → main window; `save_profile`; shutdown lifecycle.
- `ui/greeting.py` — UI-only name cleaning and time-of-day greeting text.
- `ui/splash.py` — boot checklist UI, watchdog and connection label (controller-only).
- `ui/onboarding.py` — four-step wizard, provider catalog consumption, connection test UI (controller-only).
- `ui/main_window.py` — controller signal wiring, profile rendering, chat/quick action dispatch (controller-only).
- `ui/components/pages.py` — Tools, Memory and Permissions placeholder pages.
- `ui/components/settings_page.py` — Settings sidebar tabs (Preferences, Network, API key connector), provider catalog cards and connector editor (§4.7).
- `ui/components/chat_workspace.py` — greeting hero, suggestion cards, transcript, composer.
- `ui/components/message_composer.py` — composer placeholder derived from companion name.

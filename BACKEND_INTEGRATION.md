# Backend integration guide

Aether is split the same way as ForgeX: each layer has one job and the controller is the only seam between the UI and the backend engine.

```text
aether.py (composition root)
  ├─ core/engine.py           Engine — backend engine
  ├─ core/API/resolver.py     Resolver — model catalog lookup injected into Engine
  ├─ ui/controller/           AetherController — controller seam (imports only core.engine)
  └─ ui/                      SplashScreen, OnboardingWindow, MainWindow (controller-only)
```

- **Engine** (`core/engine.py`, `Engine`) owns everything real: profile/provider state, API clients, model calls, API-key storage, memory, history and personality modules. It is a plain Python object with no Qt imports, no `QObject` inheritance and no signals. Methods return plain data or `(ok, message)` results. The shipped `Engine` is a preview engine: it keeps setup in memory for the session only, returns an offline boot plan, fails connection tests honestly, and `submit_message()` returns `False`. It never fakes success. `Engine.get_models(provider_id)` delegates to the `Resolver` instance injected via `Engine(resolver=...)`; the composition root attaches it in `aether.py` (see §4.8).
- **Controller** (`ui/controller/aether_controller.py`, `AetherController`) is the single seam and the only Qt object in the backend link. It imports only `core.engine.Engine` — never the resolver, context or provider SDKs. It owns a reference to the engine (`controller.engine`), calls engine methods, turns their return values into Qt signals on the Qt event loop, and catches engine exceptions so a failure becomes an honest status rather than a crash. It also relays backend errors/notices to every window through `notification(level, message)` (§4.9). UI widgets only ever receive the controller. Model resolution runs on a controller-owned worker pool so a slow provider listing never freezes the interface.
- **Composition root** (`aether.py`) creates the `QApplication`, the engine (with `Resolver(Context())` injected), and the controller, then injects the controller into the splash, wizard and main window. No UI widget imports `core.*`; only the controller and the composition root touch `core`.

The controller stays thin on purpose. Put real backend work inside your `Engine` implementation (you can split it into handlers/engine modules under `core/` later); keep the controller focused on calling that engine and emitting UI signals. The engine must never import Qt, connect to UI objects, or emit signals.

## 1. Wiring your engine

Subclass `Engine` with plain Python methods, then inject your engine in `aether.py`:

```python
from core.engine import Engine
from ui.controller import AetherController

engine = Engine()                             # your engine (or a plain-Python subclass)
controller = AetherController(engine=engine, parent=app)
```

`AetherController` accepts any plain object that provides the method surface in §2. Subclassing `Engine` is the safe default because it gives you honest preview fallbacks for anything you do not override.

If no engine is passed, `AetherController` creates a preview `Engine` (useful for isolated UI tests). The real app always injects the engine in `aether.py`. There is no environment-variable plugin loader; injection happens in the composition root like ForgeX.

## 2. Socket surface

The tables below describe the contract. The engine exposes the methods below and returns plain values; `AetherController` exposes the same methods to the UI and is the sole emitter of the Qt signals in §2.2.

### UI → controller → engine methods

| Method | When Aether calls it | Expected behaviour |
| --- | --- | --- |
| `is_connected() -> bool` | Splash footer, wizard summary, Settings status labels, info notice | Return `True` only when your engine is actually attached. Used for labels, never to fake data. |
| `get_profile() -> dict` | At startup before the splash, and when the Settings page builds its summary | Return the saved profile dict (§4.1). Empty `{}` or missing keys are treated as first-run defaults. Must be fast and non-blocking. |
| `get_providers() -> list[dict]` | When the wizard builds its provider step and when Settings builds the API-key connector cards | Return the provider catalog the UI may offer (§4.2). Must be fast and non-blocking. |
| `get_models(provider_id: str, config: dict \| None) -> dict \| list[str]` | When the user opens the provider step, changes provider or finishes editing the API key / base URL in the wizard, or opens the Settings connector editor / edits those fields | Resolve the provider's model ids for the model dropdown (§4.8). The controller accepts either `{"ok": bool, "models": list[str], "message": str}` or a plain `list[str]` of model ids, and calls with `(provider_id, config)` when the method accepts a second argument or with `(provider_id)` when it takes only the id. Runs on a worker thread; failures keep the current/default model and are shown honestly. The controller never imports the resolver: a preview `Engine` with no injected `resolver` reports an honest `ok=False` message instead of fabricating models. |
| `set_notifier(callback) -> None` | Once when the controller attaches to the engine | Optional push bridge for backend notices (§4.9). Store `callback` and call `callback(level, message)` whenever your backend has an error or notification to show; safe to call from worker threads. Do not import Qt in the engine. |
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
| `profileSaved(ok, message)` | `bool, str` | Main window top bar / notice stack, Settings editor | Result of `save_profile()`. `message` is shown as status and as a bottom-left notice (success or warning; error on exception). Keep it short. |
| `providerTestFinished(provider_id, ok, message)` | `str, bool, str` | Onboarding wizard, Settings editor | Result of a connection test from `test_provider()`. `provider_id` matches the tested provider. |
| `modelsResolved(provider_id, ok, models, message)` | `str, bool, list[str], str` | Onboarding wizard, Settings editor | Result of `resolve_models()` / `get_models()` for the model dropdown. `provider_id` matches the provider the list belongs to; newer requests supersede older pending results. |
| `statusChanged(text)` | `str` | Main window top bar | Quiet status update; emitted on boot completion and available for controller-side backend bridges. |
| `responseReady(text)` | `str` | Main window transcript | Assistant reply for an accepted message; available for a controller-side backend bridge. |
| `coreStateChanged(state)` | `str` | Main window core | Ask the UI to show `"idle"`, `"listening"`, `"thinking"`, or `"executing"`. Invalid values are ignored. |
| `messageReceived(text)` | `str` | Available to callers | Echo emitted by the controller when `submit_message(text)` is called successfully. |
| `notification(level, message)` | `str, str` | Splash, Onboarding, Main window notice stack | Show a small translucent popup in the window's bottom-left corner (§4.9). `level` is `"error"`, `"warning"`, `"success"` or `"info"` (common aliases are normalized). |

When you add a live conversation backend later, keep the engine Qt-free and add the worker/event bridge on the controller side (like ForgeX): run the blocking engine call on a controller worker, then emit `responseReady`, `statusChanged` and `coreStateChanged` from the controller.

## 3. Startup lifecycle

1. `aether.py` creates the `QApplication`, the engine, and `AetherController(engine=engine, parent=app)`.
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
7. If `profile["onboarding_complete"]` is `False`, `OnboardingWindow(controller, profile)` opens. The wizard calls `controller.get_providers()` to populate the provider step, `controller.resolve_models()` to fill the model dropdown, and `controller.test_provider()` for connection tests; the controller turns the engine's results into `modelsResolved` and `providerTestFinished`.
8. When the wizard finishes it emits the completed profile dict. `aether.py` opens `MainWindow(controller=controller, profile=...)` and calls `controller.save_profile(result)`, which hands the API key typed in the wizard to your engine. The controller re-reads `get_profile()` and emits `profileChanged` and `profileSaved`.
9. Returning users skip the wizard and go straight to `MainWindow(controller=controller, profile=...)`; `save_profile` is not called on launch.

```text
aether.py
  ├─ engine = Engine()                         # plain Python object
  ├─ controller = AetherController(engine=engine, parent=app)  # QObject seam
  ├─ controller.get_profile() ──────► engine.get_profile() ──► profile dict
  ├─ SplashScreen(controller, profile).begin()
  │     └─ controller.start_boot() ──► engine.start_boot() ──► boot plan
  │           ◄── bootStarted / bootStep... / bootFinished (Qt signals from controller)
  ├─ first run: OnboardingWindow(controller, profile)
  │     ├─ controller.get_providers() ──► engine.get_providers()
  │     ├─ controller.resolve_models() ──► engine.get_models() ──► modelsResolved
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
| `api_keys` | API key connector | Provider catalog cards; **Edit** opens an inline editor (API key, Base URL, Model dropdown) with **Test connection** and **Save connector**; bottom status line | `get_providers()` / `providersChanged`; active card comes from `profile["provider"]["id"]`; model options from `get_models()` / `modelsResolved` | `resolve_models(provider_id, config)`, `test_provider(provider_id, config)` and `save_profile(profile)`; results arrive through `modelsResolved`, `providerTestFinished`, `profileChanged` and `profileSaved`. |

Behaviour details:

- **Provider cards** use the §4.2 catalog shape: `label`, `hint`, optional `model` / `base_url`, and an "API key required" / "No API key required" note from `requires_key`. The card whose `id` equals `profile["provider"]["id"]` is marked `ACTIVE`. Items without an `id` are ignored and duplicate ids keep the first. If the catalog is empty, the tab shows a "No providers offered" notice instead of cards.
- **Opening the editor** for a provider pre-fills `base_url` and selects the `model` from the active profile provider when the ids match, otherwise from the catalog defaults. The model field is a dropdown whose options come from `get_models()`; the current/default model stays selected until the engine returns a list, and failures are shown in the editor's model hint without discarding the selection. The API-key field is always cleared on open and never pre-filled. When `requires_key` is `false`, the key field is disabled and the submitted `api_key` is `""`. Models are re-requested when the API key or Base URL field loses focus, and opening the editor requests models with the stored provider config (the UI never pre-fills the key; your engine can use its own credential store when `api_key` is blank).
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
- **Save connector** copies the current profile, replaces `profile["provider"]` with the same config object, clears the API-key field in the UI, and calls `controller.save_profile(profile)`. The engine should persist the API key securely and return `(ok, message)` with a short status. The controller re-reads `get_profile()` and emits `profileChanged` with the canonical profile (provider without `api_key`) and `profileSaved(ok, message)`. `profileChanged` refreshes the active card, Preferences summary and Network rows; `profileSaved` is shown in the editor status. MainWindow also surfaces `profileSaved` messages in the top bar, and the controller mirrors them to the bottom-left notice stack.
- **Live updates**: `providersChanged(providers)` rebuilds the cards and closes the editor if the provider being edited was removed. `profileChanged(profile)` re-renders the active provider badge and summary rows. `is_connected()` is read when the page or profile refreshes, so an engine can return `True` once it is genuinely attached.
- **No persistence in the UI**: the API key exists only in the editor field and the in-memory `save_profile` call. The Settings page never writes keys or profile data to disk. With the shipped preview `Engine`, saving a connector emits `profileSaved(False, "Preview mode · setup kept for this session only; no backend persisted it.")` and the change lasts for the current session only.

### 4.8 Model resolution (`get_models` / `resolve_models`)

The wizard and Settings model field are non-editable dropdowns populated through the controller seam:

```python
controller.resolve_models(provider_id, config)  # UI → controller
# controller → engine (on worker thread):
engine.get_models(provider_id) -> ["gpt-4o-mini", "gpt-4o"]   # bundled Engine shape
# or engine.get_models(provider_id, config) -> {
#     "ok": True,
#     "models": ["gpt-4o-mini", "gpt-4o"],
#     "message": "2 models resolved for openai.",
# }
# controller → UI:
modelsResolved(provider_id, ok, models, message)
```

- `config` is the §4.3 provider config object (`id`, `label`, `api_key`, `base_url`, `model`). `api_key` is only present when the user has just typed it in the current form; it is never persisted by the UI.
- On success (`ok=True`, non-empty `models`), duplicate and blank ids are removed and the current selection is preserved if it is in the list (otherwise the first resolved model is selected). On failure or an empty list, the dropdown keeps the current/default model and shows the returned `message` in the hint below the field.
- The controller drops superseded results using a monotonic serial, and the UI also ignores results for a different provider id or a closed editor.
- **Engine path (only path):** the controller imports only `core.engine.Engine` and calls `engine.get_models()`. It inspects the method signature, so both `get_models(provider_id, config)` and `get_models(provider_id)` work, and it accepts either a `{"ok", "models", "message"}` dict or a plain list of model ids (including `Resolver.resolve_models(provider_id)`'s return value). If a one-argument engine returns `None` or an empty list for `google`/`gemini`, the controller retries once with `genai` so the bundled resolver's bucket name works.
- **Preview wiring:** `aether.py` builds `resolver = Resolver(Context())`, calls `resolver.resolve_API()`, and passes it via `Engine(resolver=resolver)`. The controller never sees the resolver or context. If `Engine` is created without a resolver (for example `MainWindow()` in isolated UI tests), the controller reports `ok=False` with an honest message; it does not import `core.API.resolver` or `core.context` as a fallback.
- **Current limitations:** `Resolver.resolve_models(provider_id)` returns `None` when a provider lookup fails and prints the SDK error; the controller turns that into an honest `ok=False` hint. `base_url` in the form config is not forwarded to `Resolver` by the one-argument `Engine.get_models(provider_id)` call. Only `openai`, `google`/`gemini`/`genai` and `anthropic` are understood by the bundled `Resolver`; other providers report an honest `ok=False`.

### 4.9 Notifications / error popups (`notification`)

Every Aether window (`SplashScreen`, `OnboardingWindow`, `MainWindow`) mounts a shared bottom-left notice stack (`ui/components/notifications.py::NotificationCenter`). Each notice is a small translucent card with a level-coloured accent, icon, title and message; it fades in, auto-dismisses (info 4.4 s, success 3.8 s, warning 5.6 s, error 7.2 s), can be clicked to dismiss, and up to four cards are visible at once. Repeating the same visible level + message refreshes the existing card instead of stacking duplicates. Cards reposition automatically when the window moves between normal and maximized size.

**Levels:** canonical values are `"error"`, `"warning"`, `"success"` and `"info"`. Aliases are normalized: `err`/`critical`/`fatal`/`fail`/`failed`/`failure` → `error`, `warn` → `warning`, `ok`/`done` → `success`, `notice`/`notification`/`message` → `info`; anything unknown becomes `info`. Empty messages are ignored.

**How the backend can push a notice (plain Python, no Qt):**

```python
class MyEngine(Engine):
    def __init__(self) -> None:
        super().__init__()
        self._notify = None

    def set_notifier(self, callback) -> None:
        # AetherController calls this once with callback(level, message).
        self._notify = callback

    def report(self, level: str, message: str) -> None:
        # Call this from anywhere in your backend, including worker threads.
        if self._notify is not None:
            self._notify(level, message)
```

Then call `self.report("error", "Provider rejected the API key.")`, `self.report("warning", "Memory index is read-only.")`, `self.report("success", "Index rebuilt.")` or `self.report("info", "…")`. The callback is thread-safe: `AetherController` turns it into the Qt `notification(level, message)` signal, which is queued to the UI thread when emitted from a worker. Do not touch widgets or import Qt in the engine.

**Other sources of notices:**

- `controller.notify(level, message)` is public for controller/UI code and emits the same `notification` signal.
- The controller automatically emits notices for backend results it already relays: `save_profile()` (success when `ok=True`, warning when `ok=False`, error on exception), `test_provider()` (success/error when the final current result is delivered), `start_boot()` invalid plan or exception (error), and `submit_message()` exception (error). Model-dropdown failures stay inline in the wizard/Settings model hint, and preview placeholder messages keep using the existing composer toast.
- If the engine defines `set_notifier`, the controller binds it during construction; a new engine attached later should be passed to `AetherController(engine=...)` at startup. `set_notifier` errors are ignored so backends without it still work.

## 5. Threading and lifetime

- Construct the engine and controller on the main thread in `aether.py`. The controller lives on the UI thread and emits all signals there; Qt timers schedule boot steps and deferred test results on the same event loop.
- The engine has no Qt imports and never emits signals. Keep blocking backend work out of `get_profile()` and `get_providers()` because the controller calls them directly. `engine.get_models()` is called on a controller-owned `QThreadPool` worker (2 threads); results travel back through a QObject bus so `modelsResolved` is delivered on the UI thread. The `set_notifier` callback may be called from any backend thread; it emits `notification` from the controller and Qt queues it to the UI thread. Never touch widgets from workers.
- The shipped preview methods are fast (`save_profile`, `start_boot`, `test_provider`, `submit_message`, `submit_quick_action`). Boot pacing comes from the boot plan's `delay_ms` fields; the controller turns them into `QTimer` emissions. Model resolution is always off-thread because provider SDK calls may hit the network.
- `test_provider` results must carry the provider id the requesting surface currently shows; the controller drops superseded results, and the UI ignores results for another provider. Both the first-run wizard and Settings → API key connector time out a test after 8 seconds.
- `shutdown()` is called from `QApplication.aboutToQuit` through `controller.shutdown()`; the controller invalidates pending boot/test/model callbacks, clears the worker pool and waits up to 2 seconds for an in-flight job before calling `engine.shutdown()`. Stop threads and close resources in `engine.shutdown()`.
- `AetherController` catches failures from `get_profile`, `get_providers`, `get_models`, `save_profile`, `test_provider`, `start_boot`, `submit_message`, `submit_quick_action`, `is_connected` and `shutdown`, turning them into safe defaults or honest failure signals. Keeping overrides exception-safe is still expected.

## 6. UI-side notes

- UI widgets talk only to `AetherController`; they never import `core.engine` and never access `controller.engine` directly.
- Names, greeting text and time-of-day line are rendered locally by `ui/greeting.py`. The heading, sidebar wordmark, composer placeholder, window title and holo core caption follow `companion_name` / `user_name` from the profile dict.
- Interface motion is a UI-only, in-session preference (Settings → Preferences → Interface animations). It is not persisted or included in the profile dict.
- Settings → Network is a read-only view over `is_connected()` and the stored provider config; network/proxy configuration belongs in your engine. Settings → API key connector uses the same provider catalog and config shapes as the onboarding wizard (§4.7) and sends API keys in memory only.
- The provider setup wizard and Settings connector editor use model dropdowns populated through `resolve_models()` / `modelsResolved`; there is no free-text model field in the UI. The composer's Connect, Attachments, Model selector and microphone buttons remain preview-only placeholders.
- Backend errors/notices appear in the bottom-left translucent notice stack (`ui/components/notifications.py`) on the splash, onboarding and main windows. Windows connect only to `controller.notification`; backend code pushes through `set_notifier` (§4.9).
- The preview engine (`Engine`) is a plain Python object that returns an in-memory default profile, a built-in sample provider catalog, an offline boot plan, failed provider-test results, and `submit_message() -> False`. In the real app `aether.py` injects `Resolver(Context())` so model lists come from `Engine.get_models()`; when `AetherController` is created without an injected engine (for example `MainWindow()` in isolated UI tests), model resolution reports an honest "engine was created without a resolver" failure instead of fabricating a list.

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
        self._notifier = None
        self._profile: dict[str, Any] = {
            "companion_name": "Aether",
            "user_name": "Wither",
            "onboarding_complete": False,
            "provider": None,
        }

    def set_notifier(self, callback) -> None:
        self._notifier = callback

    def report(self, level: str, message: str) -> None:
        # Push a bottom-left notice: self.report("error", "…") or warning/success/info.
        if self._notifier is not None:
            self._notifier(level, message)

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

Wire it in `aether.py` by replacing the preview engine construction:

```python
from my_engine import MyEngine

engine = MyEngine()
controller = AetherController(engine=engine, parent=app)
```

## 8. Files involved

- `core/engine.py` — `Engine`, plain-Python backend contract and preview implementation (default profile, sample provider catalog, preview boot plan). `get_models(provider_id)` delegates to an injected `Resolver`; without one it reports an honest failure through the controller.
- `core/API/resolver.py` — `Resolver`, provider SDK model-list lookup (currently OpenAI, Google Gemini/`genai` and Anthropic) injected into `Engine` by `aether.py`.
- `ui/controller/aether_controller.py` — `AetherController`, the single Qt UI↔engine seam (imports only `core.engine.Engine`; calls engine methods, owns signals/timers/worker pool, guards failures, binds `set_notifier` and relays `notification`).
- `ui/components/notifications.py` — `NotificationCenter` / `NoticeCard`, the shared bottom-left translucent notice stack used by every window.
- `aether.py` — composition root: app → engine → controller → splash → first-run wizard → main window; `save_profile`; shutdown lifecycle.
- `ui/greeting.py` — UI-only name cleaning and time-of-day greeting text.
- `ui/splash.py` — boot checklist UI, watchdog and connection label (controller-only).
- `ui/onboarding.py` — four-step wizard, provider catalog consumption, connection test UI (controller-only).
- `ui/main_window.py` — controller signal wiring, profile rendering, chat/quick action dispatch (controller-only).
- `ui/components/pages.py` — Tools, Memory and Permissions placeholder pages.
- `ui/components/settings_page.py` — Settings sidebar tabs (Preferences, Network, API key connector), provider catalog cards and connector editor (§4.7).
- `ui/components/chat_workspace.py` — greeting hero, suggestion cards, transcript, composer.
- `ui/components/message_composer.py` — composer placeholder derived from companion name.

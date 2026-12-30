from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.components.common import FormCombo, make_label, populate_model_combo
from ui.components.notifications import NotificationCenter
from ui.controller import AetherController
from ui.components.window_shell import WindowShell
from ui.greeting import (
    DEFAULT_COMPANION_NAME,
    DEFAULT_USER_NAME,
    MAX_NAME_LENGTH,
    clean_name,
    companion_beat,
    names_from_profile,
)
from ui.icons import IconWidget, paint_icon
from ui.motion import dur, motion
from ui.painting import clamp, clear_translucent, draw_aether_mark, qc
from ui.styles import colors
from ui.styles.theme import display_font, font
from .components.top_bar import WindowButton
from .components.onboarding_widgets import (
    RAIL_WIDTH,
    STEPS,
    TOTAL_STEPS,
    _CardIcon,
    _FeatureCard,
    _PreviewHeading,
    _PreviewSigil,
    _StepRail,
    _SummaryRow,
    _form_hint,
    _form_label,
    _line_edit,
)


WINDOW_MARGIN = 12
SHELL_RADIUS = 24.0


def _normalize_provider(raw: object) -> dict | None:
    if not isinstance(raw, dict):
        return None
    provider_id = str(raw.get("id") or "").strip()
    if not provider_id:
        return None
    requires_key = raw.get("requires_key")
    return {
        "id": provider_id,
        "label": str(raw.get("label") or provider_id).strip() or provider_id,
        "hint": str(raw.get("hint") or "").strip(),
        "base_url": str(raw.get("base_url") or "").strip(),
        "model": str(raw.get("model") or "").strip(),
        "key_placeholder": str(raw.get("key_placeholder") or "Paste your API key").strip(),
        "requires_key": True if requires_key is None else bool(requires_key),
    }


def _normalize_provider_list(raw: object) -> list[dict]:
    providers: list[dict] = []
    seen: set[str] = set()
    if not isinstance(raw, (list, tuple)):
        return providers
    for item in raw:
        spec = _normalize_provider(item)
        if spec is None or spec["id"] in seen:
            continue
        seen.add(spec["id"])
        providers.append(spec)
    return providers


class OnboardingWindow(QWidget):
    finished = Signal(object)
    cancelled = Signal()

    WIDTH = 1000
    HEIGHT = 680
    TEST_TIMEOUT_MS = 8000

    def __init__(
        self,
        controller: AetherController,
        profile: dict | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.profile = dict(profile) if isinstance(profile, dict) else {}
        self._companion_name, self._user_name = names_from_profile(self.profile)
        self._placed = False
        self._finished = False
        self._cancel_emitted = False
        self._skip_provider = False
        self._test_token = 0
        self._api_checked = False
        self._checking_api = False
        self._loading_provider = False
        self.result_profile: dict | None = None
        self.providers: list[dict] = _normalize_provider_list(self._fetch_providers())

        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.setWindowTitle(f"{self._companion_name} \u2014 setup")

        root = QVBoxLayout(self)
        root.setContentsMargins(WINDOW_MARGIN, WINDOW_MARGIN, WINDOW_MARGIN, WINDOW_MARGIN)
        root.setSpacing(0)
        self.shell = WindowShell(self, radius=SHELL_RADIUS)
        root.addWidget(self.shell)

        shell_layout = QHBoxLayout(self.shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)

        self.rail = _StepRail(self._companion_name)
        shell_layout.addWidget(self.rail)

        right = QWidget()
        right.setObjectName("setupPane")
        right.setStyleSheet("QWidget#setupPane { background: transparent; }")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(40, 24, 36, 22)
        right_layout.setSpacing(0)
        shell_layout.addWidget(right, 1)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        self.eyebrow = make_label("STEP 1 OF 4", font(10.0, 700, spacing=2.0), colors.SAKURA_SOFT)
        header.addWidget(self.eyebrow)
        header.addStretch(1)
        self.close_button = WindowButton("close")
        self.close_button.setToolTip("Close setup")
        self.close_button.clicked.connect(self._on_cancel)
        header.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignVCenter)
        right_layout.addLayout(header)
        right_layout.addSpacing(6)

        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")
        right_layout.addWidget(self.stack, 1)

        self._build_pages()
        right_layout.addSpacing(10)

        nav = QHBoxLayout()
        nav.setContentsMargins(0, 0, 0, 0)
        nav.setSpacing(10)
        self.back_button = QPushButton("Back")
        self.back_button.setObjectName("ghostButton")
        self.back_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_button.setFixedHeight(38)
        self.back_button.clicked.connect(self.previous_step)
        nav.addWidget(self.back_button)

        self.skip_button = QPushButton("Skip for now")
        self.skip_button.setObjectName("linkButton")
        self.skip_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.skip_button.setFixedHeight(38)
        self.skip_button.clicked.connect(self._on_skip_provider)
        nav.addWidget(self.skip_button)
        nav.addStretch(1)

        self.nav_hint = make_label("", font(11.4, 400), qc(colors.TEXT_MUTED, 0.9))
        nav.addWidget(self.nav_hint)
        nav.addSpacing(4)

        self.next_button = QPushButton("Get started")
        self.next_button.setObjectName("primaryButton")
        self.next_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_button.setFixedHeight(38)
        self.next_button.setMinimumWidth(132)
        self.next_button.clicked.connect(self.next_step)
        nav.addWidget(self.next_button)
        right_layout.addLayout(nav)

        self.notifications = NotificationCenter(self.shell)
        self.controller.providerTestFinished.connect(self._on_provider_test_finished)
        self.controller.providersChanged.connect(self._on_providers_changed)
        self.controller.modelsResolved.connect(self._on_models_resolved)
        self.controller.notification.connect(self.notifications.notify)
        self._update_preview()
        self.go_to(0)

    def _fetch_providers(self) -> object:
        try:
            return self.controller.get_providers()
        except Exception:  # noqa: BLE001
            return []

    # ------------------------------------------------------------------ pages

    def _page(self) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        page.setObjectName("setupPage")
        page.setStyleSheet("QWidget#setupPage { background: transparent; }")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.stack.addWidget(page)
        return page, layout

    def _page_header(self, layout: QVBoxLayout, title: str, description: str) -> None:
        layout.addSpacing(8)
        layout.addWidget(make_label(title, display_font(31.0, 600, spacing=-0.3), colors.TEXT_PRIMARY))
        layout.addSpacing(8)
        desc = make_label(description, font(13.2, 400), colors.TEXT_SECONDARY, wrap=True)
        desc.setMaximumWidth(620)
        desc.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        layout.addWidget(desc)

    def _build_pages(self) -> None:
        self._build_welcome_page()
        self._build_identity_page()
        self._build_provider_page()
        self._build_ready_page()

    def _build_welcome_page(self) -> None:
        page, layout = self._page()
        self.welcome_page = page
        self._page_header(
            layout,
            f"Meet {self._companion_name}",
            "A local-first companion shell for memory, conversation and focus. Let's set up how your companion "
            "introduces itself and which AI provider your backend should use.",
        )
        layout.addSpacing(22)
        cards = QHBoxLayout()
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setSpacing(12)
        cards.addWidget(
            _FeatureCard(
                "memory",
                "Memory modules",
                "Facts, notes and preferences your backend loads at launch.",
                colors.VIOLET,
            )
        )
        cards.addWidget(
            _FeatureCard(
                "clock",
                "Conversation history",
                "Past threads your backend restores before the first greeting.",
                colors.SAKURA,
            )
        )
        cards.addWidget(
            _FeatureCard(
                "zap",
                "Personality modules",
                "Tone and behaviour packs the engine attaches to your companion.",
                colors.CYBER,
            )
        )
        layout.addLayout(cards)
        layout.addSpacing(18)
        layout.addWidget(
            make_label(
                "Everything in this preview runs locally in the interface only. Nothing reaches a model, "
                "memory store or history service until you plug in your backend.",
                font(11.8, 400),
                colors.TEXT_MUTED,
                wrap=True,
            )
        )
        layout.addStretch(1)

    def _build_identity_page(self) -> None:
        page, layout = self._page()
        self.identity_page = page
        self._page_header(
            layout,
            "Give it a name",
            "Your companion's name appears in the rail, greetings and core caption. Tell it what to call you "
            "for the time-of-day greeting.",
        )
        layout.addSpacing(20)

        layout.addWidget(_form_label("Companion name"))
        layout.addSpacing(6)
        self.companion_input = _line_edit("e.g. Aether")
        self.companion_input.setMaxLength(MAX_NAME_LENGTH)
        self.companion_input.setText(self._companion_name)
        self.companion_input.textChanged.connect(self._update_preview)
        layout.addWidget(self.companion_input)
        layout.addSpacing(4)
        layout.addWidget(_form_hint("Used on the welcome heading, sidebar wordmark and core caption."))

        layout.addSpacing(16)
        layout.addWidget(_form_label("What should it call you?"))
        layout.addSpacing(6)
        self.user_input = _line_edit("e.g. Wither")
        self.user_input.setMaxLength(MAX_NAME_LENGTH)
        self.user_input.setText(self._user_name)
        self.user_input.textChanged.connect(self._update_preview)
        layout.addWidget(self.user_input)
        layout.addSpacing(4)
        layout.addWidget(_form_hint("Used in greetings and the time-of-day check-in. You can change both later."))

        layout.addSpacing(18)
        preview = QFrame()
        preview.setObjectName("setupPreview")
        preview_layout = QHBoxLayout(preview)
        preview_layout.setContentsMargins(18, 16, 18, 16)
        preview_layout.setSpacing(14)
        preview_layout.addWidget(_PreviewSigil(), 0, Qt.AlignmentFlag.AlignVCenter)
        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)
        text_col.addWidget(make_label("LIVE PREVIEW", font(9.2, 700, spacing=1.8), colors.CYBER_SOFT))
        self.greeting_preview = _PreviewHeading()
        text_col.addWidget(self.greeting_preview)
        self.beat_preview = make_label("", font(11.8, 500), colors.TEXT_SECONDARY)
        text_col.addWidget(self.beat_preview)
        preview_layout.addLayout(text_col, 1)
        layout.addWidget(preview)
        layout.addStretch(1)

    def _build_provider_page(self) -> None:
        page, layout = self._page()
        self.provider_page = page
        self._page_header(
            layout,
            "Connect your AI",
            "Pick the LLM provider your backend should call. The interface only hands these details over "
            "through the backend socket \u2014 it never contacts providers and never stores your API key.",
        )
        layout.addSpacing(16)

        layout.addWidget(_form_label("Provider"))
        layout.addSpacing(6)
        self.provider_combo = FormCombo()
        self.provider_combo.setMinimumHeight(40)
        self.provider_combo.setPlaceholderText("Select provider")
        for spec in self.providers:
            self.provider_combo.addItem(spec["label"], spec["id"])
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        layout.addWidget(self.provider_combo)
        layout.addSpacing(5)
        self.provider_hint = _form_hint("")
        self.provider_hint.setMinimumHeight(30)
        layout.addWidget(self.provider_hint)

        layout.addSpacing(8)
        layout.addWidget(_form_label("API key"))
        layout.addSpacing(6)
        self.key_input = _line_edit("Paste your API key", password=True)
        self.key_input.textEdited.connect(self._on_provider_field_edited)
        self.key_input.textChanged.connect(self._on_key_input_changed)
        self.test_button = QPushButton("Check API")
        self.test_button.setObjectName("ghostButton")
        self.test_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.test_button.setFixedHeight(40)
        self.test_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.test_button.clicked.connect(self._on_test_connection)
        key_row = QHBoxLayout()
        key_row.setContentsMargins(0, 0, 0, 0)
        key_row.setSpacing(8)
        key_row.addWidget(self.key_input, 1)
        key_row.addWidget(self.test_button, 0)
        layout.addLayout(key_row)
        layout.addSpacing(4)
        self.key_hint = _form_hint("Passed to your backend at the end of setup; never written to disk by the UI.")
        layout.addWidget(self.key_hint)

        layout.addSpacing(10)
        fields = QHBoxLayout()
        fields.setContentsMargins(0, 0, 0, 0)
        fields.setSpacing(12)
        base_col = QVBoxLayout()
        base_col.setContentsMargins(0, 0, 0, 0)
        base_col.setSpacing(6)
        base_col.addWidget(_form_label("Base URL"))
        self.base_url_input = _line_edit("https://api.example.com/v1")
        self.base_url_input.textEdited.connect(self._on_provider_field_edited)
        self.base_url_input.textChanged.connect(self._on_base_url_changed)
        base_col.addWidget(self.base_url_input)
        fields.addLayout(base_col, 3)

        model_col = QVBoxLayout()
        model_col.setContentsMargins(0, 0, 0, 0)
        model_col.setSpacing(6)
        model_col.addWidget(_form_label("Model"))
        self.model_combo = FormCombo()
        self.model_combo.setMinimumHeight(40)
        self.model_combo.setPlaceholderText("Select model")
        self.model_combo.setEnabled(False)
        self.model_combo.currentIndexChanged.connect(self._on_provider_field_edited)
        model_col.addWidget(self.model_combo)
        fields.addLayout(model_col, 2)
        layout.addLayout(fields)

        self.model_hint = _form_hint("")
        self.model_hint.setMinimumHeight(16)
        layout.addSpacing(4)
        layout.addWidget(self.model_hint)

        self.test_result = make_label("", font(11.6, 500), colors.TEXT_SECONDARY, wrap=True)
        layout.addWidget(self.test_result)
        layout.addStretch(1)

        initial_id = self._initial_provider_id()
        self._load_provider(initial_id, from_profile=isinstance(self.profile.get("provider"), dict))

    def _build_ready_page(self) -> None:
        page, layout = self._page()
        self.ready_page = page
        self._page_header(
            layout,
            "You're all set",
            "Your companion is ready to wake. When the workspace opens, your backend socket receives the "
            "setup payload and can start loading memory, history and personality modules.",
        )
        layout.addSpacing(18)

        summary = QFrame()
        summary.setObjectName("setupSummary")
        summary_layout = QVBoxLayout(summary)
        summary_layout.setContentsMargins(20, 18, 20, 18)
        summary_layout.setSpacing(12)

        hero = QHBoxLayout()
        hero.setContentsMargins(0, 0, 0, 0)
        hero.setSpacing(14)
        sigil = _PreviewSigil()
        sigil.setFixedSize(58, 58)
        hero.addWidget(sigil, 0, Qt.AlignmentFlag.AlignVCenter)
        hero_text = QVBoxLayout()
        hero_text.setContentsMargins(0, 0, 0, 0)
        hero_text.setSpacing(2)
        hero_text.addWidget(make_label("READY TO WAKE", font(9.2, 700, spacing=1.8), colors.CYBER_SOFT))
        self.summary_heading = make_label("", display_font(23.0, 600, spacing=-0.2), colors.TEXT_PRIMARY)
        hero_text.addWidget(self.summary_heading)
        hero.addLayout(hero_text, 1)
        summary_layout.addLayout(hero)

        hairline = QFrame()
        hairline.setFixedHeight(1)
        hairline.setStyleSheet("background: rgba(255, 170, 214, 30); border: none;")
        summary_layout.addWidget(hairline)

        self.summary_rows: dict[str, _SummaryRow] = {}
        for key, label in (
            ("companion", "Companion"),
            ("user", "Calls you"),
            ("provider", "AI provider"),
            ("backend", "Backend"),
        ):
            row = _SummaryRow()
            row.key_label.setText(label)
            self.summary_rows[key] = row
            summary_layout.addWidget(row)
        layout.addWidget(summary)
        layout.addSpacing(12)
        layout.addWidget(
            make_label(
                "Preview build \u00b7 no memory, history, personality or model engine is attached until your "
                "backend plugin is loaded.",
                font(11.4, 400),
                qc(colors.TEXT_MUTED, 0.94),
                wrap=True,
            )
        )
        layout.addStretch(1)

    # --------------------------------------------------------------- provider

    def _provider_spec(self, provider_id: object) -> dict | None:
        wanted = str(provider_id or "").strip()
        for spec in self.providers:
            if spec["id"] == wanted:
                return spec
        return None

    def _provider_label(self, provider_id: object, fallback: str = "") -> str:
        spec = self._provider_spec(provider_id)
        if spec is not None:
            return spec["label"]
        return str(fallback or provider_id or "Provider")

    def _initial_provider_id(self) -> str:
        existing = self.profile.get("provider")
        if isinstance(existing, dict):
            provider_id = str(existing.get("id") or "").strip()
            if self._provider_spec(provider_id) is not None:
                return provider_id
        return self.providers[0]["id"] if self.providers else ""

    def _load_provider(self, provider_id: str, *, from_profile: bool) -> None:
        spec = self._provider_spec(provider_id)
        if spec is None and self.providers:
            spec = self.providers[0]
        self._loading_provider = True
        try:
            index = self.provider_combo.findData(spec["id"]) if spec is not None else -1
            self.provider_combo.blockSignals(True)
            self.provider_combo.setCurrentIndex(index)
            self.provider_combo.blockSignals(False)

            existing = self.profile.get("provider") if from_profile else None
            existing = existing if isinstance(existing, dict) else {}
            matching = spec is not None and str(existing.get("id") or "") == spec["id"]
            base_url = str(existing.get("base_url") or "") if matching else (spec["base_url"] if spec else "")
            model = str(existing.get("model") or "") if matching else (spec["model"] if spec else "")
            self.base_url_input.setText(base_url)
            populate_model_combo(self.model_combo, [], model)
            self.key_input.clear()
        finally:
            self._loading_provider = False
        self._api_checked = False
        self._checking_api = False
        self._apply_provider_spec(spec)
        self.test_result.setText("")
        self._test_token += 1

    def _locked_model_hint(self, spec: dict | None) -> str:
        if spec is None:
            return ""
        if spec["requires_key"] and not self.key_input.text().strip():
            return "Enter your API key and press Check API to load models."
        return "Press Check API to verify the API and load models."

    def _can_check_api(self, spec: dict | None = None) -> bool:
        if spec is None:
            spec = self._provider_spec(self.provider_combo.currentData())
        if spec is None or self._checking_api:
            return False
        if spec["requires_key"] and not self.key_input.text().strip():
            return False
        return True

    def _apply_provider_spec(self, spec: dict | None) -> None:
        self._api_checked = False
        self.model_combo.setEnabled(False)
        if spec is None:
            self.provider_hint.setText("Your backend did not expose any providers. You can skip this step and configure one later.")
            self.key_input.setEnabled(False)
            self.key_input.setPlaceholderText("No provider selected")
            self.base_url_input.setEnabled(False)
            self.key_hint.setText("Provider list is supplied by the backend.")
            self.model_hint.setText("")
            self.test_button.setEnabled(False)
            return
        self.base_url_input.setEnabled(True)
        self.provider_hint.setText(spec["hint"])
        if not spec["requires_key"]:
            self.key_input.setEnabled(False)
            self.key_input.setPlaceholderText(spec["key_placeholder"])
            self.key_hint.setText("Local runtime \u00b7 no API key required.")
        else:
            self.key_input.setEnabled(True)
            self.key_input.setPlaceholderText(spec["key_placeholder"])
            self.key_hint.setText("Passed to your backend at the end of setup; never written to disk by the UI.")
        self.model_hint.setText(self._locked_model_hint(spec))
        self.test_button.setEnabled(self._can_check_api(spec))

    def _on_provider_changed(self, _index: int) -> None:
        spec = self._provider_spec(self.provider_combo.currentData())
        self._loading_provider = True
        try:
            self.base_url_input.setText(spec["base_url"] if spec else "")
            populate_model_combo(self.model_combo, [], spec["model"] if spec else "")
            self.key_input.clear()
        finally:
            self._loading_provider = False
        self._apply_provider_spec(spec)
        self.test_result.setText("")
        self._skip_provider = False
        self._checking_api = False
        self._test_token += 1

    def _on_providers_changed(self, providers: object) -> None:
        current_id = str(self.provider_combo.currentData() or "")
        self.providers = _normalize_provider_list(providers)
        self.provider_combo.blockSignals(True)
        self.provider_combo.clear()
        for spec in self.providers:
            self.provider_combo.addItem(spec["label"], spec["id"])
        self.provider_combo.blockSignals(False)
        target_id = current_id if self._provider_spec(current_id) is not None else self._initial_provider_id()
        self._load_provider(target_id, from_profile=isinstance(self.profile.get("provider"), dict))

    def _on_provider_field_edited(self, *_args) -> None:
        self._skip_provider = False

    def _invalidate_api_check(self, *, reset_models: bool = False) -> None:
        was_checked = self._api_checked
        self._api_checked = False
        self._checking_api = False
        self._test_token += 1
        self.model_combo.setEnabled(False)
        spec = self._provider_spec(self.provider_combo.currentData())
        if reset_models and was_checked and spec is not None:
            populate_model_combo(self.model_combo, [], spec["model"])
        self.model_hint.setText(self._locked_model_hint(spec))
        if was_checked:
            self.test_result.setText("")
        self.test_button.setEnabled(self._can_check_api(spec))

    def _on_key_input_changed(self, _text: str) -> None:
        if self._loading_provider:
            return
        self._invalidate_api_check(reset_models=True)

    def _on_base_url_changed(self, _text: str) -> None:
        if self._loading_provider:
            return
        self._invalidate_api_check(reset_models=True)

    def _request_models(self) -> None:
        spec = self._provider_spec(self.provider_combo.currentData())
        if spec is None:
            self.model_hint.setText("Provider list is supplied by the backend.")
            return
        if not self._api_checked:
            self.model_hint.setText(self._locked_model_hint(spec))
            return
        self.model_hint.setText("Resolving models through your backend\u2026")
        try:
            self.controller.resolve_models(spec["id"])
        except Exception as exc:  # noqa: BLE001
            self.model_hint.setText(f"Could not request models: {exc}")

    def _on_models_resolved(self, provider_id: str, ok: bool, models: object, message: str) -> None:
        if str(self.provider_combo.currentData() or "") != str(provider_id or ""):
            return
        spec = self._provider_spec(provider_id)
        if spec is None or not self._api_checked:
            return
        current = str(self.model_combo.currentData() or self.model_combo.currentText() or "").strip()
        if ok and isinstance(models, (list, tuple)) and models:
            options = populate_model_combo(self.model_combo, models, current or spec["model"])
            self.model_hint.setText(message or f"{len(options)} models resolved by the backend.")
        elif ok:
            self.model_hint.setText(message or "No models were resolved; keeping the current model.")
        else:
            self.model_hint.setText(message or "Model list unavailable; keeping the current model.")

    def _provider_payload(self) -> dict[str, str]:
        provider_id = str(self.provider_combo.currentData() or "")
        spec = self._provider_spec(provider_id)
        if spec is None:
            return {"id": "", "label": "", "api_key": "", "base_url": "", "model": ""}
        api_key = self.key_input.text().strip() if spec["requires_key"] else ""
        return {
            "id": spec["id"],
            "label": spec["label"],
            "api_key": api_key,
            "base_url": self.base_url_input.text().strip(),
            "model": str(self.model_combo.currentData() or self.model_combo.currentText() or "").strip(),
        }

    def _on_test_connection(self) -> None:
        spec = self._provider_spec(self.provider_combo.currentData())
        payload = self._provider_payload()
        provider_id = payload["id"]
        if not provider_id:
            self.test_result.setStyleSheet("color: #FFD27A; background: transparent;")
            self.test_result.setText("No provider selected by the backend.")
            return
        if spec is not None and spec["requires_key"] and not payload["api_key"]:
            self.test_result.setStyleSheet("color: #FFD27A; background: transparent;")
            self.test_result.setText("Enter an API key before checking.")
            return
        self._test_token += 1
        token = self._test_token
        self._checking_api = True
        self._api_checked = False
        self.model_combo.setEnabled(False)
        self.model_hint.setText("Waiting for API check before loading models.")
        self.test_result.setStyleSheet("color: #FFD27A; background: transparent;")
        self.test_result.setText("Checking API through your backend\u2026")
        self.test_button.setEnabled(False)
        QTimer.singleShot(self.TEST_TIMEOUT_MS, lambda t=token: self._on_test_timeout(t))
        try:
            self.controller.test_provider(provider_id, payload)
        except Exception as exc:  # noqa: BLE001
            self._checking_api = False
            self.test_button.setEnabled(self._can_check_api(spec))
            self.test_result.setStyleSheet("color: #FF9AB1; background: transparent;")
            self.test_result.setText(f"Backend test failed: {exc}")

    def _on_test_timeout(self, token: int) -> None:
        if token != self._test_token or not self._checking_api:
            return
        self._checking_api = False
        spec = self._provider_spec(self.provider_combo.currentData())
        self.test_button.setEnabled(self._can_check_api(spec))
        self.test_result.setStyleSheet("color: #FFD27A; background: transparent;")
        self.test_result.setText("No response from the backend test socket.")

    def _on_provider_test_finished(self, provider_id: str, ok: bool, message: str) -> None:
        current_id = str(self.provider_combo.currentData() or "")
        if provider_id != current_id or not self._checking_api:
            return
        self._test_token += 1
        self._checking_api = False
        spec = self._provider_spec(current_id)
        self.test_button.setEnabled(self._can_check_api(spec))
        color = "#8FF7F1" if ok else "#FFD27A"
        self.test_result.setStyleSheet(f"color: {color}; background: transparent;")
        self.test_result.setText(message or ("Connection OK" if ok else "Connection failed"))
        if ok:
            self._api_checked = True
            self.model_combo.setEnabled(True)
            self._request_models()
        else:
            self._api_checked = False
            self.model_combo.setEnabled(False)
            self.model_hint.setText("API check failed \u00b7 model selection stays locked.")

    # ------------------------------------------------------------- navigation

    def current_step(self) -> int:
        return self.stack.currentIndex()

    def _update_preview(self, *_args) -> None:
        companion = self.companion_input.text().strip() or DEFAULT_COMPANION_NAME
        user = self.user_input.text().strip() or DEFAULT_USER_NAME
        self.greeting_preview.set_text(f"Hey {user}, I\u2019m {companion}")
        self.beat_preview.setText(companion_beat(companion, user))
        if self.rail.companion_name != companion:
            self.rail.companion_name = companion
            self.rail.update()
        if self.current_step() == 1:
            self._update_nav()

    def _valid_identity(self) -> bool:
        return bool(self.companion_input.text().strip() and self.user_input.text().strip())

    def _refresh_summary(self) -> None:
        profile = self.build_profile()
        companion_name, user_name = names_from_profile(profile)
        self.summary_heading.setText(f"Hey {user_name}, I\u2019m {companion_name}")
        self.summary_rows["companion"].set("Companion", companion_name)
        self.summary_rows["user"].set("Calls you", user_name)
        provider = profile.get("provider")
        if not isinstance(provider, dict):
            self.summary_rows["provider"].set(
                "AI provider",
                "Not configured \u2014 skipped for now",
                colors.AMBER,
            )
        else:
            label = self._provider_label(provider.get("id"), str(provider.get("label") or ""))
            model = str(provider.get("model") or "").strip() or "default model"
            self.summary_rows["provider"].set("AI provider", f"{label} \u00b7 {model}")
        try:
            connected = bool(self.controller.is_connected())
        except Exception:  # noqa: BLE001
            connected = False
        if connected:
            self.summary_rows["backend"].set("Backend", "Attached \u00b7 ready to receive setup", "#8FF7F1")
        else:
            self.summary_rows["backend"].set(
                "Backend",
                "Preview mode \u00b7 configuration will be handed to the backend socket",
                colors.TEXT_SECONDARY,
            )

    def go_to(self, index: int) -> None:
        index = max(0, min(TOTAL_STEPS - 1, int(index)))
        self.stack.setCurrentIndex(index)
        self.rail.companion_name = self.companion_input.text().strip() or DEFAULT_COMPANION_NAME
        self.rail.set_current(index)
        self.rail.update()
        self.eyebrow.setText(f"STEP {index + 1} OF {TOTAL_STEPS}")
        if index == 3:
            self._refresh_summary()
        self._update_nav()
        if index == 1:
            self.companion_input.setFocus(Qt.FocusReason.OtherFocusReason)
            self.companion_input.selectAll()
        elif index == 2:
            self.provider_combo.setFocus(Qt.FocusReason.OtherFocusReason)

    def _update_nav(self) -> None:
        index = self.current_step()
        self.back_button.setVisible(index > 0)
        self.skip_button.setVisible(index == 2)
        companion = self.companion_input.text().strip() or DEFAULT_COMPANION_NAME
        labels = ("Get started", "Continue", "Continue", f"Enter {companion}")
        self.next_button.setText(labels[index])
        enabled = True
        hint = ""
        if index == 1:
            enabled = self._valid_identity()
            if not enabled:
                hint = "Add both names to continue"
        elif index == 2:
            if self._skip_provider:
                hint = "Provider skipped"
            elif not self.providers:
                hint = "No providers supplied by the backend"
            else:
                hint = "Check the API to unlock models, or continue without checking"
        elif index == 3:
            hint = "Setup is handed to your backend when the workspace opens"
        self.next_button.setEnabled(enabled)
        self.nav_hint.setText(hint)

    def next_step(self) -> None:
        index = self.current_step()
        if index == 1 and not self._valid_identity():
            return
        if index == 2:
            self._skip_provider = False
        if index >= TOTAL_STEPS - 1:
            self.finish()
            return
        self.go_to(index + 1)

    def previous_step(self) -> None:
        index = self.current_step()
        if index > 0:
            self._test_token += 1
            self._checking_api = False
            self.test_button.setEnabled(self._can_check_api())
            self.go_to(index - 1)

    def _on_skip_provider(self) -> None:
        self._skip_provider = True
        self._test_token += 1
        self._checking_api = False
        self.test_button.setEnabled(self._can_check_api())
        self.go_to(3)

    # ------------------------------------------------------------------ finish

    def build_profile(self) -> dict:
        companion = clean_name(self.companion_input.text(), DEFAULT_COMPANION_NAME)
        user = clean_name(self.user_input.text(), DEFAULT_USER_NAME)
        provider = None
        if not self._skip_provider:
            payload = self._provider_payload()
            if payload["id"]:
                provider = {
                    "id": payload["id"],
                    "label": self._provider_label(payload["id"], payload["label"]),
                    "api_key": payload["api_key"],
                    "base_url": payload["base_url"],
                    "model": payload["model"],
                }
        result = dict(self.profile)
        result.update(
            {
                "companion_name": companion,
                "user_name": user,
                "onboarding_complete": True,
                "provider": provider,
            }
        )
        return result

    def finish(self) -> None:
        if self._finished:
            return
        self._finished = True
        self.result_profile = self.build_profile()
        self.finished.emit(self.result_profile)

    def _on_cancel(self) -> None:
        if self._cancel_emitted:
            return
        self._cancel_emitted = True
        self.cancelled.emit()

    def closeEvent(self, event) -> None:  # noqa: N802
        if not self._finished and not self._cancel_emitted:
            self._cancel_emitted = True
            self.cancelled.emit()
        super().closeEvent(event)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._placed:
            self._placed = True
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                geo = screen.availableGeometry()
                self.move(geo.center() - self.rect().center())

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        clear_translucent(p, QRectF(self.rect()))
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        margin = WINDOW_MARGIN
        rect = QRectF(margin, margin, self.width() - 2 * margin, self.height() - 2 * margin)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for spread, alpha in ((18.0, 6), (11.0, 11), (5.0, 20)):
            p.setPen(QPen(QColor(255, 111, 174, alpha), spread))
            p.drawRoundedRect(rect, SHELL_RADIUS, SHELL_RADIUS)
        p.end()

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.controller import AetherController
from ui.greeting import names_from_profile
from ui.motion import dur, motion
from ui.painting import clamp, qc
from ui.styles import colors
from ui.styles.theme import display_font, font
from version import __version__
from .common import FormCombo, make_label, populate_model_combo

SETTINGS_TABS: tuple[tuple[str, str, str], ...] = (
    ("preferences", "Preferences", "Interface behaviour and companion identity for this preview build."),
    ("network", "Network", "Connectivity status and routing reported by the backend engine."),
    ("api_keys", "API key connector", "Providers offered by the backend engine and your active connection."),
)


def _clean_profile(profile: object) -> dict:
    if not isinstance(profile, dict):
        return {}
    data = dict(profile)
    provider = data.get("provider")
    if isinstance(provider, dict) and "api_key" in provider:
        provider = dict(provider)
        provider.pop("api_key", None)
        data["provider"] = provider
    return data


def _normalize_provider_list(raw: object) -> list[dict]:
    if not isinstance(raw, (list, tuple)):
        return []
    result: list[dict] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        provider_id = str(item.get("id") or "").strip()
        if not provider_id or provider_id in seen:
            continue
        seen.add(provider_id)
        requires_key = item.get("requires_key", True)
        result.append(
            {
                "id": provider_id,
                "label": str(item.get("label") or provider_id).strip() or provider_id,
                "hint": str(item.get("hint") or "").strip(),
                "base_url": str(item.get("base_url") or "").strip(),
                "model": str(item.get("model") or "").strip(),
                "key_placeholder": str(item.get("key_placeholder") or "Paste your API key").strip(),
                "requires_key": bool(requires_key) if isinstance(requires_key, bool) else True,
            }
        )
    return result


def _lerp_color(a: QColor, b: QColor, t: float) -> QColor:
    t = clamp(t)
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


class ToggleSwitch(QAbstractButton):
    """iOS-style animated toggle."""

    def __init__(self, checked: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self._pos = 1.0 if checked else 0.0
        self.setFixedSize(48, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._hovered = False
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self.toggled.connect(self._on_toggled)

    def _on_anim(self, value) -> None:
        self._pos = float(value)
        self.update()

    def _on_toggled(self, checked: bool) -> None:
        self._anim.stop()
        ms = dur(180)
        self._anim.setDuration(ms)
        if ms == 0:
            self._pos = 1.0 if checked else 0.0
            self.update()
            return
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def sync(self, checked: bool) -> None:
        """Reflect an external state change without re-emitting ``toggled``."""
        self.blockSignals(True)
        self.setChecked(checked)
        self.blockSignals(False)
        self._on_toggled(checked)

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = True
        self.update()

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = False
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(1, (h - 22) / 2, w - 2, 22)
        pos = clamp(self._pos)

        off_fill = QColor("#2A1538")
        on_a = QColor("#FF6FAE")
        on_b = QColor("#D6478F")
        track_top = QColor(
            int(off_fill.red() + (on_a.red() - off_fill.red()) * pos),
            int(off_fill.green() + (on_a.green() - off_fill.green()) * pos),
            int(off_fill.blue() + (on_a.blue() - off_fill.blue()) * pos),
        )
        track_bottom = QColor(
            int(off_fill.red() + (on_b.red() - off_fill.red()) * pos),
            int((off_fill.green() + 8) + (on_b.green() - off_fill.green() - 8) * pos),
            int((off_fill.blue() + 4) + (on_b.blue() - off_fill.blue() - 4) * pos),
        )
        if pos > 0.02:
            p.setPen(QPen(qc("#FF7FBC", 0.20 * pos * (1.3 if self._hovered else 1.0)), 5.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 11, 11)

        grad = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
        grad.setColorAt(0.0, track_top)
        grad.setColorAt(1.0, track_bottom)
        p.setBrush(grad)
        border = _lerp_color(QColor(84, 46, 100), QColor(255, 200, 228), pos)
        p.setPen(QPen(border, 1.0))
        p.drawRoundedRect(rect, 11, 11)

        knob_r = 8.0
        x = rect.left() + 11.0 + (rect.width() - 22.0) * pos
        c = QPointF(x, rect.center().y())
        if pos > 0.05:
            glow = QRadialGradient(c, 14)
            glow.setColorAt(0.0, QColor(255, 196, 224, int(120 * pos)))
            glow.setColorAt(1.0, QColor(255, 196, 224, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(c, 14, 14)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFF4FA") if pos > 0.5 else QColor("#C9AEC6"))
        p.drawEllipse(c, knob_r, knob_r)
        p.end()


class SettingRow(QWidget):
    """Label + description + toggle switch."""

    toggled = Signal(bool)

    def __init__(self, title: str, description: str, checked: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        texts = QVBoxLayout()
        texts.setContentsMargins(0, 0, 0, 0)
        texts.setSpacing(3)
        texts.addWidget(make_label(title, font(14.5, 600), colors.TEXT_PRIMARY))
        texts.addWidget(make_label(description, font(12.5, 400), colors.TEXT_SECONDARY, wrap=True))
        layout.addLayout(texts, 1)

        self.switch = ToggleSwitch(checked)
        self.switch.toggled.connect(self.toggled)
        layout.addWidget(self.switch, 0, Qt.AlignmentFlag.AlignVCenter)


class _InfoRow(QWidget):
    """Read-only label/value row used by settings summary cards."""

    def __init__(
        self,
        title: str,
        value: str = "",
        *,
        value_color: str = colors.TEXT_PRIMARY,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 3, 0, 3)
        layout.setSpacing(16)
        label = make_label(title, font(12.5, 500), colors.TEXT_SECONDARY)
        label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        layout.addWidget(label, 0, Qt.AlignmentFlag.AlignTop)
        self.value_label = make_label(value, font(12.5, 600), value_color, wrap=True)
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.value_label, 1)

    def set(self, value: str, color: str | None = None) -> None:
        self.value_label.setText(value or "\u2014")
        if color is not None:
            c = QColor(color)
            self.value_label.setStyleSheet(
                f"color: rgba({c.red()}, {c.green()}, {c.blue()}, {c.alpha()}); background: transparent;"
            )


class _ProviderCard(QFrame):
    """Catalog card for one backend provider."""

    editClicked = Signal(str)

    def __init__(self, spec: dict, active: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.spec = spec
        self.provider_id = spec["id"]
        self.setObjectName("providerCardActive" if active else "providerCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumHeight(162)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(7)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        name = make_label(spec["label"], font(15, 600), colors.TEXT_PRIMARY)
        name.setWordWrap(True)
        top.addWidget(name, 1)
        tag = QLabel("ACTIVE" if active else "AVAILABLE")
        tag.setObjectName("providerActiveBadge" if active else "providerTag")
        tag.setFont(font(9.2, 700, spacing=0.8))
        tag.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        top.addWidget(tag, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(top)

        hint = spec["hint"] or "Provider supplied by the backend engine."
        hint_label = make_label(hint, font(11.5, 400), colors.TEXT_SECONDARY, wrap=True)
        layout.addWidget(hint_label)

        meta_parts = []
        if spec["model"]:
            meta_parts.append(f"Model: {spec['model']}")
        if spec["base_url"]:
            meta_parts.append(spec["base_url"])
        if meta_parts:
            meta = make_label("  \u00b7  ".join(meta_parts), font(10.8, 500), colors.TEXT_MUTED, wrap=True)
            layout.addWidget(meta)

        layout.addStretch(1)
        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(8)
        key_text = "API key required" if spec["requires_key"] else "No API key required"
        key_color = colors.AMBER if spec["requires_key"] else colors.GREEN
        bottom.addWidget(make_label(key_text, font(10.8, 600), key_color), 0, Qt.AlignmentFlag.AlignVCenter)
        bottom.addStretch(1)
        self.edit_button = QPushButton("Edit")
        self.edit_button.setObjectName("smallGhostButton")
        self.edit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_button.setFixedHeight(30)
        self.edit_button.clicked.connect(lambda _checked=False: self.editClicked.emit(self.provider_id))
        bottom.addWidget(self.edit_button)
        layout.addLayout(bottom)


class SettingsPage(QWidget):
    """Settings surface: left tab rail plus preferences, network and connector views."""

    def __init__(
        self,
        controller: AetherController | None = None,
        profile: dict | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.controller = controller or AetherController(parent=self)
        self._profile = _clean_profile(self.controller.get_profile())
        if isinstance(profile, dict):
            self._profile.update(_clean_profile(profile))
        self._providers = _normalize_provider_list(self.controller.get_providers())
        self._tab_keys = [key for key, _label, _description in SETTINGS_TABS]
        self._current_tab = "preferences"
        self._editing_id = ""
        self._test_token = 0
        self._saving = False

        self.tabs: dict[str, QPushButton] = {}
        self.pages: dict[str, QWidget] = {}
        self.provider_cards: dict[str, _ProviderCard] = {}

        outer = QHBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 24)
        outer.setSpacing(18)

        self.sidebar = self._build_sidebar()
        outer.addWidget(self.sidebar, 0)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        self.stack = QStackedWidget()
        self.stack.setObjectName("settingsStack")
        self.stack.setStyleSheet("QStackedWidget#settingsStack { background: transparent; }")
        for key, label, description in SETTINGS_TABS:
            page = self._build_page(key, label, description)
            self.pages[key] = page
            self.stack.addWidget(self._scroll_wrap(page))
        right.addWidget(self.stack, 1)
        outer.addLayout(right, 1)

        self.controller.providersChanged.connect(self._on_providers_changed)
        self.controller.providerTestFinished.connect(self._on_provider_test_finished)
        self.controller.modelsResolved.connect(self._on_models_resolved)
        self.controller.profileChanged.connect(self._on_profile_changed)
        self.controller.profileSaved.connect(self._on_profile_saved)
        motion.enabledChanged.connect(self._on_motion_changed)

        self.set_tab("preferences")

    # -------------------------------------------------------------------- build

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("settingsSidebar")
        sidebar.setFixedWidth(236)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 20, 16, 14)
        layout.setSpacing(6)

        layout.addWidget(make_label("AETHER", font(10, 700, spacing=2.2), colors.SAKURA_SOFT))
        layout.addSpacing(2)
        layout.addWidget(make_label("Settings", display_font(24, 600, spacing=-0.2), colors.TEXT_PRIMARY))
        subtitle = make_label("Preferences, network and connectors", font(11.5, 400), colors.TEXT_MUTED, wrap=True)
        layout.addWidget(subtitle)
        layout.addSpacing(18)

        for key, label, _description in SETTINGS_TABS:
            button = QPushButton(label)
            button.setObjectName("settingsTab")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFixedHeight(42)
            button.setAccessibleName(f"Settings tab: {label}")
            button.clicked.connect(lambda _checked=False, k=key: self.set_tab(k))
            self.tabs[key] = button
            layout.addWidget(button)

        layout.addStretch(1)
        self.engine_status_label = make_label("Preview engine", font(11, 600), colors.AMBER)
        layout.addWidget(self.engine_status_label)
        layout.addWidget(
            make_label(f"Version {__version__} \u00b7 preview build", font(10, 500, spacing=0.3), qc(colors.TEXT_MUTED, 0.86))
        )
        return sidebar

    def _scroll_wrap(self, widget: QWidget) -> QScrollArea:
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(widget)
        area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        return area

    def _build_page(self, key: str, label: str, description: str) -> QWidget:
        if key == "preferences":
            return self._build_preferences_page(label, description)
        if key == "network":
            return self._build_network_page(label, description)
        return self._build_connector_page(label, description)

    def _page_layout(self, label: str, description: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        page.setObjectName("settingsTabPage")
        page.setStyleSheet("QWidget#settingsTabPage { background: transparent; }")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(6, 4, 12, 12)
        layout.setSpacing(14)
        title = make_label(label, display_font(28, 600, spacing=-0.2), colors.TEXT_PRIMARY)
        title.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        title.setMinimumHeight(42)
        layout.addWidget(title)
        desc = make_label(description, font(12.5, 400), colors.TEXT_SECONDARY, wrap=True)
        layout.addWidget(desc)
        return page, layout

    def _make_card(self, title: str | None = None) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("settingsCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        if title:
            layout.addWidget(make_label(title.upper(), font(10, 700, spacing=1.8), colors.CYBER_SOFT))
        return card, layout

    def _build_preferences_page(self, label: str, description: str) -> QWidget:
        page, layout = self._page_layout(label, description)

        interface_card, interface_layout = self._make_card("Interface")
        self.animation_row = SettingRow(
            "Interface animations",
            "Enable or disable motion across the interface \u2014 hovering, card transitions and the Aether Core.",
            checked=motion.enabled,
        )
        self.animation_row.toggled.connect(self._apply_motion)
        interface_layout.addWidget(self.animation_row)
        interface_layout.addWidget(
            make_label(
                "Motion is an in-session interface preference and is not stored in your profile.",
                font(11.5, 400),
                colors.TEXT_MUTED,
                wrap=True,
            )
        )
        layout.addWidget(interface_card)

        profile_card, profile_layout = self._make_card("Companion profile")
        self.pref_companion_row = _InfoRow("Companion", "")
        self.pref_user_row = _InfoRow("Calls you", "")
        self.pref_storage_row = _InfoRow("Profile source", "")
        profile_layout.addWidget(self.pref_companion_row)
        profile_layout.addWidget(self.pref_user_row)
        profile_layout.addWidget(self.pref_storage_row)
        layout.addWidget(profile_card)

        note = make_label(
            "More preferences will appear here as the engine exposes additional capabilities.",
            font(11.5, 400),
            qc(colors.TEXT_MUTED, 0.9),
            wrap=True,
        )
        layout.addWidget(note)
        layout.addStretch(1)
        return page

    def _build_network_page(self, label: str, description: str) -> QWidget:
        page, layout = self._page_layout(label, description)

        status_card, status_layout = self._make_card("Connection status")
        self.network_engine_row = _InfoRow("Engine", "")
        self.network_mode_row = _InfoRow("Routing", "Controller \u2192 backend engine")
        self.network_provider_row = _InfoRow("Active provider", "")
        self.network_model_row = _InfoRow("Model", "")
        self.network_url_row = _InfoRow("Base URL", "")
        for row in (
            self.network_engine_row,
            self.network_mode_row,
            self.network_provider_row,
            self.network_model_row,
            self.network_url_row,
        ):
            status_layout.addWidget(row)
        layout.addWidget(status_card)

        policy_card, policy_layout = self._make_card("Network policy")
        policy_layout.addWidget(
            make_label(
                "The interface never opens network connections itself. Chat requests, provider tests "
                "and all model calls are routed through the controller to the backend engine.",
                font(12.5, 400),
                colors.TEXT_SECONDARY,
                wrap=True,
            )
        )
        policy_layout.addWidget(
            make_label(
                "Network status is read-only in this preview; configure transport and proxies inside your engine.",
                font(11.5, 400),
                colors.TEXT_MUTED,
                wrap=True,
            )
        )
        layout.addWidget(policy_card)
        layout.addStretch(1)
        return page

    def _build_connector_page(self, label: str, description: str) -> QWidget:
        page, layout = self._page_layout(label, description)

        self.connector_status_label = make_label("", font(12, 500), colors.TEXT_SECONDARY, wrap=True)
        layout.addWidget(self.connector_status_label)

        self.provider_grid_host = QWidget()
        self.provider_grid_host.setObjectName("providerGridHost")
        self.provider_grid_host.setStyleSheet("QWidget#providerGridHost { background: transparent; }")
        self.provider_grid = QGridLayout(self.provider_grid_host)
        self.provider_grid.setContentsMargins(0, 0, 0, 0)
        self.provider_grid.setHorizontalSpacing(12)
        self.provider_grid.setVerticalSpacing(12)
        for column in range(3):
            self.provider_grid.setColumnStretch(column, 1)
        layout.addWidget(self.provider_grid_host)

        self.empty_notice = QFrame()
        self.empty_notice.setObjectName("settingsCard")
        empty_layout = QVBoxLayout(self.empty_notice)
        empty_layout.setContentsMargins(20, 18, 20, 18)
        empty_layout.addWidget(make_label("No providers offered", font(14.5, 600), colors.TEXT_PRIMARY))
        empty_layout.addWidget(
            make_label(
                "Your backend engine did not expose any providers. Add a provider to get_providers() "
                "or configure one inside the engine, then reload.",
                font(12, 400),
                colors.TEXT_SECONDARY,
                wrap=True,
            )
        )
        layout.addWidget(self.empty_notice)

        self.editor = self._build_editor()
        layout.addWidget(self.editor)
        layout.addStretch(1)
        return page

    def _build_editor(self) -> QFrame:
        editor = QFrame()
        editor.setObjectName("settingsCard")
        layout = QVBoxLayout(editor)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        self.editor_title = make_label("", font(17, 600), colors.TEXT_PRIMARY)
        top.addWidget(self.editor_title, 1)
        self.editor_close = QPushButton("Close")
        self.editor_close.setObjectName("smallGhostButton")
        self.editor_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.editor_close.setFixedHeight(30)
        self.editor_close.clicked.connect(self._close_editor)
        top.addWidget(self.editor_close)
        layout.addLayout(top)

        self.editor_note = make_label(
            "Enter connection details for this provider. The API key is held in memory for test/save "
            "and is never written to disk by the interface.",
            font(11.5, 400),
            colors.TEXT_SECONDARY,
            wrap=True,
        )
        layout.addWidget(self.editor_note)

        fields = QGridLayout()
        fields.setContentsMargins(0, 2, 0, 0)
        fields.setHorizontalSpacing(12)
        fields.setVerticalSpacing(6)
        self.key_input = self._line_edit("Paste your API key", password=True)
        self.base_url_input = self._line_edit("https://api.example.com/v1")
        self.model_combo = FormCombo()
        self.model_combo.setPlaceholderText("Select model")
        self.model_combo.setFixedHeight(38)
        self.key_input.editingFinished.connect(self._request_models)
        self.base_url_input.editingFinished.connect(self._request_models)
        fields.addWidget(self._field_label("API key"), 0, 0)
        fields.addWidget(self._field_label("Base URL"), 0, 1)
        fields.addWidget(self._field_label("Model"), 0, 2)
        fields.addWidget(self.key_input, 1, 0)
        fields.addWidget(self.base_url_input, 1, 1)
        fields.addWidget(self.model_combo, 1, 2)
        for column in range(3):
            fields.setColumnStretch(column, 1)
        layout.addLayout(fields)

        self.editor_model_hint = make_label("", font(11, 400), colors.TEXT_MUTED, wrap=True)
        layout.addWidget(self.editor_model_hint)
        self.editor_key_hint = make_label("", font(11, 400), colors.TEXT_MUTED, wrap=True)
        layout.addWidget(self.editor_key_hint)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 4, 0, 0)
        actions.setSpacing(10)
        self.editor_status = make_label("", font(11.5, 500), colors.TEXT_SECONDARY, wrap=True)
        actions.addWidget(self.editor_status, 1)
        self.test_button = QPushButton("Test connection")
        self.test_button.setObjectName("ghostButton")
        self.test_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.test_button.setFixedHeight(36)
        self.test_button.clicked.connect(self._test_connection)
        actions.addWidget(self.test_button)
        self.save_button = QPushButton("Save connector")
        self.save_button.setObjectName("primaryButton")
        self.save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_button.setFixedHeight(36)
        self.save_button.clicked.connect(self._save_connector)
        actions.addWidget(self.save_button)
        layout.addLayout(actions)

        editor.setVisible(False)
        return editor

    def _field_label(self, text: str) -> QLabel:
        return make_label(text, font(11.5, 600), colors.TEXT_SECONDARY)

    def _line_edit(self, placeholder: str, *, password: bool = False) -> QLineEdit:
        field = QLineEdit()
        field.setObjectName("formInput")
        field.setPlaceholderText(placeholder)
        field.setFixedHeight(38)
        if password:
            field.setEchoMode(QLineEdit.EchoMode.Password)
        return field

    # ------------------------------------------------------------------ profile

    def set_profile(self, profile: dict | None) -> None:
        incoming = _clean_profile(profile)
        if incoming:
            merged = dict(self._profile)
            merged.update(incoming)
            self._profile = merged
        elif profile is None:
            self._profile = _clean_profile(self.controller.get_profile())
        self._refresh_all()

    def _companion_provider(self) -> dict | None:
        provider = self._profile.get("provider")
        if isinstance(provider, dict) and str(provider.get("id") or "").strip():
            return provider
        return None

    def _current_provider_id(self) -> str:
        provider = self._companion_provider()
        return str(provider.get("id") or "") if provider is not None else ""

    def _provider_spec(self, provider_id: str) -> dict | None:
        for spec in self._providers:
            if spec["id"] == provider_id:
                return spec
        return None

    def _provider_label(self, provider_id: str, fallback: str = "") -> str:
        spec = self._provider_spec(provider_id)
        if spec is not None:
            return spec["label"]
        return str(fallback or provider_id or "Provider")

    def _refresh_all(self) -> None:
        companion_name, user_name = names_from_profile(self._profile)
        self.pref_companion_row.set(companion_name)
        self.pref_user_row.set(user_name)
        connected = self.controller.is_connected()
        if connected:
            self.pref_storage_row.set("Backend engine attached", colors.GREEN)
            self.engine_status_label.setText("Engine attached")
            self.engine_status_label.setStyleSheet(f"color: {colors.GREEN}; background: transparent;")
        else:
            self.pref_storage_row.set("Preview session \u00b7 in-memory only", colors.AMBER)
            self.engine_status_label.setText("Preview engine")
            self.engine_status_label.setStyleSheet(f"color: {colors.AMBER}; background: transparent;")

        self.network_engine_row.set(
            "Attached \u00b7 ready" if connected else "Not attached \u00b7 preview",
            colors.GREEN if connected else colors.AMBER,
        )
        provider = self._companion_provider()
        if provider is not None:
            label = self._provider_label(str(provider.get("id") or ""), str(provider.get("label") or ""))
            model = str(provider.get("model") or "").strip() or "Default model"
            base_url = str(provider.get("base_url") or "").strip() or "\u2014"
            self.network_provider_row.set(label)
            self.network_model_row.set(model)
            self.network_url_row.set(base_url)
        else:
            self.network_provider_row.set("Not configured", colors.AMBER)
            self.network_model_row.set("\u2014")
            self.network_url_row.set("\u2014")

        provider_count = len(self._providers)
        active_text = "No active provider"
        if provider is not None:
            active_text = f"Active: {self._provider_label(str(provider.get('id') or ''), str(provider.get('label') or ''))}"
        engine_text = "Engine attached" if connected else "Preview engine \u00b7 not attached"
        suffix = "provider" if provider_count == 1 else "providers"
        self.connector_status_label.setText(
            f"{engine_text} \u00b7 {provider_count} {suffix} available \u00b7 {active_text}"
        )
        self._rebuild_provider_cards()

    def _rebuild_provider_cards(self) -> None:
        while self.provider_grid.count():
            item = self.provider_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.provider_cards = {}
        active_id = self._current_provider_id()
        for index, spec in enumerate(self._providers):
            card = _ProviderCard(spec, spec["id"] == active_id)
            card.editClicked.connect(self._open_editor)
            self.provider_cards[spec["id"]] = card
            self.provider_grid.addWidget(card, index // 3, index % 3)
        self.empty_notice.setVisible(not self._providers)

    # ------------------------------------------------------------------ events

    def set_tab(self, key: str) -> None:
        if key not in self.tabs:
            key = "preferences"
        self._current_tab = key
        for name, button in self.tabs.items():
            button.setChecked(name == key)
        self.stack.setCurrentIndex(self._tab_keys.index(key))
        self._refresh_all()

    def current_tab(self) -> str:
        return self._current_tab

    def _apply_motion(self, enabled: bool) -> None:
        if motion.enabled != enabled:
            motion.enabled = enabled

    def _on_motion_changed(self, enabled: bool) -> None:
        if self.animation_row.switch.isChecked() != enabled:
            self.animation_row.switch.sync(enabled)

    def _on_profile_changed(self, profile: dict) -> None:
        if isinstance(profile, dict):
            self.set_profile(profile)

    def _on_providers_changed(self, providers: object) -> None:
        self._providers = _normalize_provider_list(providers)
        if self._editing_id and self._provider_spec(self._editing_id) is None:
            self._close_editor()
        self._refresh_all()

    def _on_profile_saved(self, ok: bool, message: str) -> None:
        if not self._saving and self.editor.isHidden():
            return
        self._saving = False
        if message and not self.editor.isHidden():
            color = colors.GREEN if ok else colors.AMBER
            self.editor_status.setStyleSheet(f"color: {color}; background: transparent;")
            self.editor_status.setText(message)

    # ------------------------------------------------------------------ editor

    def _open_editor(self, provider_id: str) -> None:
        spec = self._provider_spec(provider_id)
        if spec is None:
            return
        self._editing_id = spec["id"]
        self._test_token += 1
        self.editor_title.setText(f"Connect {spec['label']}")

        existing = self._companion_provider()
        matching = existing is not None and str(existing.get("id") or "") == spec["id"]
        base_url = str(existing.get("base_url") or "") if matching else spec["base_url"]
        model = str(existing.get("model") or "") if matching else spec["model"]
        self.base_url_input.setText(base_url)
        populate_model_combo(self.model_combo, [], model)
        self.editor_model_hint.setText("")
        self.key_input.clear()
        if spec["requires_key"]:
            self.key_input.setEnabled(True)
            self.key_input.setPlaceholderText(spec["key_placeholder"])
            self.editor_key_hint.setText(
                "Passed to the backend engine on test/save; the interface never stores your API key."
            )
        else:
            self.key_input.setEnabled(False)
            self.key_input.setPlaceholderText(spec["key_placeholder"] or "No API key required")
            self.editor_key_hint.setText("Local/runtime provider \u00b7 no API key required.")
        self.editor_status.setStyleSheet(f"color: {colors.TEXT_SECONDARY}; background: transparent;")
        self.editor_status.setText("Ready \u00b7 test the connection or save to hand it to the backend engine.")
        self.test_button.setEnabled(True)
        self.save_button.setEnabled(True)
        self.editor.setVisible(True)
        self._request_models()

    def _close_editor(self) -> None:
        self._editing_id = ""
        self._test_token += 1
        self.key_input.clear()
        self.editor_model_hint.setText("")
        self.editor.setVisible(False)

    def _editor_payload(self) -> dict | None:
        spec = self._provider_spec(self._editing_id)
        if spec is None:
            return None
        api_key = self.key_input.text().strip() if spec["requires_key"] else ""
        return {
            "id": spec["id"],
            "label": spec["label"],
            "api_key": api_key,
            "base_url": self.base_url_input.text().strip(),
            "model": str(self.model_combo.currentData() or self.model_combo.currentText() or "").strip(),
        }

    def _request_models(self) -> None:
        if self.editor.isHidden() or not self._editing_id:
            return
        payload = self._editor_payload()
        if payload is None:
            return
        self.editor_model_hint.setText("Resolving models through the backend engine\u2026")
        try:
            self.controller.resolve_models(payload["id"], payload)
        except Exception as exc:  # noqa: BLE001
            self.editor_model_hint.setText(f"Could not request models: {exc}")

    def _on_models_resolved(self, provider_id: str, ok: bool, models: object, message: str) -> None:
        if self.editor.isHidden() or str(provider_id or "") != self._editing_id:
            return
        spec = self._provider_spec(self._editing_id)
        current = str(self.model_combo.currentData() or self.model_combo.currentText() or "").strip()
        if ok and isinstance(models, (list, tuple)) and models:
            preferred = current or (spec["model"] if spec else "")
            options = populate_model_combo(self.model_combo, models, preferred)
            self.editor_model_hint.setText(message or f"{len(options)} models resolved by the backend engine.")
        elif ok:
            self.editor_model_hint.setText(message or "No models were resolved; keeping the current model.")
        else:
            self.editor_model_hint.setText(message or "Model list unavailable; keeping the current model.")

    def _test_connection(self) -> None:
        payload = self._editor_payload()
        if payload is None:
            return
        provider_id = payload["id"]
        self._test_token += 1
        token = self._test_token
        self.test_button.setEnabled(False)
        self.editor_status.setStyleSheet(f"color: {colors.AMBER}; background: transparent;")
        self.editor_status.setText("Testing connection through the backend engine\u2026")
        QTimer.singleShot(8000, lambda t=token: self._on_test_timeout(t))
        self.controller.test_provider(provider_id, payload)

    def _on_test_timeout(self, token: int) -> None:
        if token != self._test_token or self.editor.isHidden() or self.test_button.isEnabled():
            return
        self.test_button.setEnabled(True)
        self.editor_status.setStyleSheet(f"color: {colors.AMBER}; background: transparent;")
        self.editor_status.setText("No response from the backend engine.")

    def _on_provider_test_finished(self, provider_id: str, ok: bool, message: str) -> None:
        if self.editor.isHidden() or provider_id != self._editing_id:
            return
        self._test_token += 1
        self.test_button.setEnabled(True)
        color = colors.GREEN if ok else colors.AMBER
        self.editor_status.setStyleSheet(f"color: {color}; background: transparent;")
        self.editor_status.setText(message or ("Connection OK" if ok else "Connection failed"))

    def _save_connector(self) -> None:
        payload = self._editor_payload()
        if payload is None:
            return
        profile = dict(self._profile)
        profile["provider"] = payload
        profile.setdefault("onboarding_complete", True)
        self._saving = True
        self.key_input.clear()
        self.editor_status.setStyleSheet(f"color: {colors.TEXT_SECONDARY}; background: transparent;")
        self.editor_status.setText("Handing connector to the backend engine\u2026")
        self.controller.save_profile(profile)


def build_settings_page(controller: AetherController | None = None, profile: dict | None = None) -> SettingsPage:
    return SettingsPage(controller=controller, profile=profile)

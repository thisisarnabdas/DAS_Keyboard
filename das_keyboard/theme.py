# SPDX-License-Identifier: AGPL-3.0-or-later
"""Material Design 3 tokens, typography, icons and surface helpers."""

from __future__ import annotations

import math
from dataclasses import dataclass, fields
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

from .paths import ansi2unicode_fonts_dir, asset_path

# Material 3 shape scale
SHAPE_EXTRA_SMALL = 4.0
SHAPE_SMALL = 8.0
SHAPE_MEDIUM = 12.0
SHAPE_LARGE = 16.0
SHAPE_EXTRA_LARGE = 28.0


def qc(hex_color: str, alpha: int = 255) -> QColor:
    color = QColor(hex_color)
    color.setAlpha(alpha)
    return color


def blend(base: QColor, overlay: QColor, weight: float) -> QColor:
    """Mix two opaque colors into an opaque result (no alpha compositing)."""

    t = max(0.0, min(1.0, float(weight)))
    return QColor(
        round(base.red() + (overlay.red() - base.red()) * t),
        round(base.green() + (overlay.green() - base.green()) * t),
        round(base.blue() + (overlay.blue() - base.blue()) * t),
    )


def mix_theme(first: "Theme", second: "Theme", progress: float) -> "Theme":
    """Interpolate two themes into an opaque intermediate Theme."""

    t = max(0.0, min(1.0, float(progress)))
    if t <= 0.0:
        return first
    if t >= 1.0:
        return second
    values: dict[str, object] = {}
    for field in fields(Theme):
        a = getattr(first, field.name)
        b = getattr(second, field.name)
        if isinstance(a, QColor) and isinstance(b, QColor):
            values[field.name] = blend(a, b, t)
        elif field.name == "key":
            values[field.name] = f"{first.key}~{second.key}~{t:.3f}"
        elif field.name == "is_dark":
            values[field.name] = first.is_dark if t < 0.5 else second.is_dark
        else:
            values[field.name] = a
    return Theme(**values)


@dataclass(frozen=True)
class Theme:
    key: str
    label: str
    is_dark: bool

    # Primary
    primary: QColor
    on_primary: QColor
    primary_container: QColor
    on_primary_container: QColor

    # Secondary
    secondary: QColor
    on_secondary: QColor
    secondary_container: QColor
    on_secondary_container: QColor

    # Tertiary
    tertiary: QColor
    on_tertiary: QColor
    tertiary_container: QColor
    on_tertiary_container: QColor

    # Error
    error: QColor
    on_error: QColor
    error_container: QColor
    on_error_container: QColor

    # Neutral
    surface: QColor
    on_surface: QColor
    surface_variant: QColor
    on_surface_variant: QColor
    surface_dim: QColor
    surface_bright: QColor
    surface_container_lowest: QColor
    surface_container_low: QColor
    surface_container: QColor
    surface_container_high: QColor
    surface_container_highest: QColor
    outline: QColor
    outline_variant: QColor
    shadow: QColor
    scrim: QColor

    # Inverse
    inverse_surface: QColor
    inverse_on_surface: QColor
    inverse_primary: QColor

    # Custom mode container roles
    classic_container: QColor
    on_classic_container: QColor
    unicode_container: QColor
    on_unicode_container: QColor
    english_container: QColor
    on_english_container: QColor
    phonetic_container: QColor
    on_phonetic_container: QColor

    def mode_colors(self, mode: str) -> tuple[QColor, QColor]:
        """Return (container, on_container) for a typing mode."""

        if mode == "classic":
            return self.classic_container, self.on_classic_container
        if mode == "unicode":
            return self.unicode_container, self.on_unicode_container
        if mode == "phonetic":
            return self.phonetic_container, self.on_phonetic_container
        return self.english_container, self.on_english_container


LIGHT = Theme(
    key="light",
    label="Material Light",
    is_dark=False,
    primary=qc("#6750A4"),
    on_primary=qc("#FFFFFF"),
    primary_container=qc("#EADDFF"),
    on_primary_container=qc("#21005D"),
    secondary=qc("#625B71"),
    on_secondary=qc("#FFFFFF"),
    secondary_container=qc("#E8DEF8"),
    on_secondary_container=qc("#1D192B"),
    tertiary=qc("#7D5260"),
    on_tertiary=qc("#FFFFFF"),
    tertiary_container=qc("#FFD8E4"),
    on_tertiary_container=qc("#31111D"),
    error=qc("#B3261E"),
    on_error=qc("#FFFFFF"),
    error_container=qc("#F9DEDC"),
    on_error_container=qc("#410E0B"),
    surface=qc("#FEF7FF"),
    on_surface=qc("#1D1B20"),
    surface_variant=qc("#E7E0EC"),
    on_surface_variant=qc("#49454F"),
    surface_dim=qc("#DED8E1"),
    surface_bright=qc("#FEF7FF"),
    surface_container_lowest=qc("#FFFFFF"),
    surface_container_low=qc("#F7F2FA"),
    surface_container=qc("#F3EDF7"),
    surface_container_high=qc("#ECE6F0"),
    surface_container_highest=qc("#E6E0E9"),
    outline=qc("#79747E"),
    outline_variant=qc("#CAC4D0"),
    shadow=qc("#000000"),
    scrim=qc("#000000"),
    inverse_surface=qc("#322F35"),
    inverse_on_surface=qc("#F5EFF7"),
    inverse_primary=qc("#D0BCFF"),
    classic_container=qc("#A6F4C5"),
    on_classic_container=qc("#00210E"),
    unicode_container=qc("#CDE5FF"),
    on_unicode_container=qc("#001D33"),
    english_container=qc("#FFDDB3"),
    on_english_container=qc("#2B1700"),
    phonetic_container=qc("#FFD8E4"),
    on_phonetic_container=qc("#31111D"),
)


DARK = Theme(
    key="dark",
    label="Material Dark",
    is_dark=True,
    primary=qc("#D0BCFF"),
    on_primary=qc("#381E72"),
    primary_container=qc("#4F378B"),
    on_primary_container=qc("#EADDFF"),
    secondary=qc("#CCC2DC"),
    on_secondary=qc("#332D41"),
    secondary_container=qc("#4A4458"),
    on_secondary_container=qc("#E8DEF8"),
    tertiary=qc("#EFB8C8"),
    on_tertiary=qc("#492532"),
    tertiary_container=qc("#633B48"),
    on_tertiary_container=qc("#FFD8E4"),
    error=qc("#F2B8B5"),
    on_error=qc("#601410"),
    error_container=qc("#8C1D18"),
    on_error_container=qc("#F9DEDC"),
    surface=qc("#141218"),
    on_surface=qc("#E6E0E9"),
    surface_variant=qc("#49454F"),
    on_surface_variant=qc("#CAC4D0"),
    surface_dim=qc("#141218"),
    surface_bright=qc("#3B383E"),
    surface_container_lowest=qc("#0F0D13"),
    surface_container_low=qc("#1D1B20"),
    surface_container=qc("#211F26"),
    surface_container_high=qc("#2B2930"),
    surface_container_highest=qc("#36343B"),
    outline=qc("#938F99"),
    outline_variant=qc("#49454F"),
    shadow=qc("#000000"),
    scrim=qc("#000000"),
    inverse_surface=qc("#E6E0E9"),
    inverse_on_surface=qc("#322F35"),
    inverse_primary=qc("#6750A4"),
    classic_container=qc("#00522C"),
    on_classic_container=qc("#A6F4C5"),
    unicode_container=qc("#004A77"),
    on_unicode_container=qc("#CDE5FF"),
    english_container=qc("#5C3A00"),
    on_english_container=qc("#FFDDB3"),
    phonetic_container=qc("#633B48"),
    on_phonetic_container=qc("#FFD8E4"),
)

THEMES = {"dark": DARK, "light": LIGHT}


def get_theme(key: str | None = None) -> Theme:
    """Return the selected Material 3 color scheme."""

    return THEMES.get(str(key or "dark"), DARK)


# ---------------------------------------------------------------------------
# Typography
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def ui_family() -> str:
    available = {name.casefold(): name for name in QFontDatabase.families()}
    for candidate in ("Roboto", "Segoe UI Variable", "Segoe UI", "Tahoma", "Arial"):
        actual = available.get(candidate.casefold())
        if actual:
            return actual
    return "Segoe UI"


@lru_cache(maxsize=1)
def bn_family() -> str:
    register_bundled_fonts()
    if _UNICODE_FONT_FAMILY:
        return _UNICODE_FONT_FAMILY
    available = {name.casefold(): name for name in QFontDatabase.families()}
    for candidate in (
        "Noto Sans Bengali",
        "Kalpurush",
        "Nirmala UI",
        "Vrinda",
        "SolaimanLipi",
    ):
        actual = available.get(candidate.casefold())
        if actual:
            return actual
    return ui_family()


_BUNDLED_FONTS_REGISTERED = False
_CLASSIC_FAMILY = "Sthiti"
_UNICODE_FONT_FAMILY = ""


def register_bundled_fonts() -> None:
    """Register the bundled Classic and Unicode Bengali font families with Qt."""

    global _BUNDLED_FONTS_REGISTERED, _CLASSIC_FAMILY, _UNICODE_FONT_FAMILY
    if _BUNDLED_FONTS_REGISTERED:
        return
    _BUNDLED_FONTS_REGISTERED = True
    for name in (
        "Sthiti.ttf",
        "Sthiti Bold.ttf",
        "Sthiti Italic.ttf",
        "Sthiti Bold Italic.ttf",
    ):
        path = asset_path("fonts/" + name)
        if not path.is_file():
            continue
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id >= 0:
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                _CLASSIC_FAMILY = families[0]
    unicode_dir = ansi2unicode_fonts_dir()
    for name in (
        "NotoSerifBengaliW94-Regular.ttf",
        "NotoSerifBengaliW94-Bold.ttf",
        "NotoSerifBengaliW94Digits-Regular.ttf",
        "NotoSerifBengaliW94Digits-Bold.ttf",
    ):
        path = unicode_dir / name
        if not path.is_file():
            continue
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id >= 0 and "Digits" not in name:
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                _UNICODE_FONT_FAMILY = families[0]


_WEIGHTS = {
    400: QFont.Weight.Normal,
    500: QFont.Weight.Medium,
    600: QFont.Weight.DemiBold,
    700: QFont.Weight.Bold,
    800: QFont.Weight.ExtraBold,
}

TYPE_SCALE = {
    "display_small": (36, 400),
    "headline_small": (24, 400),
    "title_large": (22, 400),
    "title_medium": (16, 500),
    "body_large": (16, 400),
    "body_medium": (14, 400),
    "body_small": (12, 400),
    "label_large": (14, 500),
    "label_medium": (12, 500),
    "label_small": (11, 500),
}


@lru_cache(maxsize=256)
def make_font(family: str, pixel_size: int, weight: int = 400) -> QFont:
    font = QFont(family)
    font.setPixelSize(int(pixel_size))
    font.setWeight(_WEIGHTS.get(weight, QFont.Weight.Normal))
    return font


def ui_font(pixel_size: int, weight: int = 400) -> QFont:
    return make_font(ui_family(), pixel_size, weight)


def bn_font(pixel_size: int, weight: int = 400) -> QFont:
    return make_font(bn_family(), pixel_size, weight)


def classic_font(pixel_size: int, weight: int = 400) -> QFont:
    register_bundled_fonts()
    return make_font(_CLASSIC_FAMILY, pixel_size, weight)


def m3_font(role: str, bengali: bool = False) -> QFont:
    size, weight = TYPE_SCALE.get(role, (14, 400))
    return bn_font(size, weight) if bengali else ui_font(size, weight)


# ---------------------------------------------------------------------------
# Magnetic bird logo and outlined icons
# ---------------------------------------------------------------------------


@lru_cache(maxsize=4)
def _bird_pixmap(path: str) -> QPixmap | None:
    pixmap = QPixmap(path)
    return None if pixmap.isNull() else pixmap


def has_bird_asset() -> bool:
    return _bird_pixmap(str(asset_path("das_bird.png"))) is not None


def draw_bird_logo(painter: QPainter, rect: QRectF) -> None:
    """Draw the supplied colourful dove mark."""

    pixmap = _bird_pixmap(str(asset_path("das_bird.png")))
    if pixmap is not None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        side = min(rect.width(), rect.height())
        target = QRectF(
            rect.center().x() - side / 2.0,
            rect.center().y() - side / 2.0,
            side,
            side,
        )
        painter.drawPixmap(target, pixmap, QRectF(pixmap.rect()))
        painter.restore()
        return

    # Simple fallback mark if the asset is missing.
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.translate(rect.topLeft())
    scale = min(rect.width(), rect.height()) / 32.0
    painter.scale(scale, scale)
    painter.setPen(Qt.PenStyle.NoPen)
    gradient = QLinearGradient(3, 26, 29, 4)
    gradient.setColorAt(0.0, qc("#DC2626"))
    gradient.setColorAt(1.0, qc("#10B981"))
    wing = QPainterPath()
    wing.moveTo(15.2, 22.0)
    wing.cubicTo(14.2, 15.5, 17.0, 8.4, 26.8, 3.6)
    wing.cubicTo(25.4, 9.2, 25.6, 14.0, 28.4, 17.8)
    wing.cubicTo(23.6, 17.0, 20.2, 19.0, 17.8, 23.4)
    wing.closeSubpath()
    body = QPainterPath()
    body.moveTo(3.2, 22.6)
    body.cubicTo(6.6, 18.0, 12.4, 17.0, 17.6, 20.0)
    body.cubicTo(21.0, 22.0, 23.4, 25.0, 27.4, 28.0)
    body.cubicTo(21.2, 27.8, 16.2, 26.2, 12.4, 23.2)
    body.cubicTo(9.4, 24.8, 6.2, 24.8, 3.2, 22.6)
    body.closeSubpath()
    painter.setBrush(gradient)
    painter.drawPath(wing)
    painter.setBrush(qc("#EA580C"))
    painter.drawPath(body)
    painter.restore()


def draw_icon(
    painter: QPainter,
    name: str,
    rect: QRectF,
    color: QColor,
    width: float = 2.0,
) -> None:
    """Draw a Material-style outlined 24x24 icon scaled into rect."""

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    sx = rect.width() / 24.0
    sy = rect.height() / 24.0
    painter.translate(rect.left(), rect.top())
    painter.scale(sx, sy)
    pen = QPen(
        color,
        width,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    def line(x1, y1, x2, y2):
        painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    def arrow_right(y, x1=4, x2=20):
        line(x1, y, x2, y)
        line(x2 - 4.2, y - 4.2, x2, y)
        line(x2 - 4.2, y + 4.2, x2, y)

    def arrow_left(y, x1=20, x2=4):
        line(x1, y, x2, y)
        line(x2 + 4.2, y - 4.2, x2, y)
        line(x2 + 4.2, y + 4.2, x2, y)

    if name == "swap":
        arrow_right(8.0)
        arrow_left(16.0)
    elif name == "keyboard":
        painter.drawRoundedRect(QRectF(2.5, 5.5, 19, 13), 2.5, 2.5)
        for row_y, xs in ((9.2, (6.5, 10.2, 13.8, 17.5)), (12.2, (6.5, 10.2, 13.8, 17.5))):
            for x in xs:
                painter.setBrush(color)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(QPointF(x, row_y), 0.85, 0.85)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        line(8.0, 15.2, 16.0, 15.2)
    elif name == "settings":
        gear = QPainterPath()
        teeth = 8
        root_r = 7.1
        tip_r = 10.1
        root_half = 0.27
        tip_half = 0.16
        for index in range(teeth):
            center = index * (2.0 * math.pi / teeth) - math.pi / 2.0
            points = (
                (center - root_half, root_r),
                (center - tip_half, tip_r),
                (center + tip_half, tip_r),
                (center + root_half, root_r),
            )
            for point_index, (angle, radius) in enumerate(points):
                x = 12.0 + math.cos(angle) * radius
                y = 12.0 + math.sin(angle) * radius
                if index == 0 and point_index == 0:
                    gear.moveTo(x, y)
                else:
                    gear.lineTo(x, y)
        gear.closeSubpath()
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(gear)
        painter.drawEllipse(QPointF(12, 12), 3.0, 3.0)
    elif name == "minimize":
        line(5.5, 12.0, 18.5, 12.0)
    elif name == "close":
        line(6.2, 6.2, 17.8, 17.8)
        line(17.8, 6.2, 6.2, 17.8)
    elif name == "chevron_down":
        line(6.5, 9.2, 12.0, 14.7)
        line(17.5, 9.2, 12.0, 14.7)
    elif name == "chevron_up":
        line(6.5, 14.8, 12.0, 9.3)
        line(17.5, 14.8, 12.0, 9.3)
    elif name == "check":
        line(5.0, 12.4, 9.8, 17.0)
        line(9.8, 17.0, 19.0, 7.2)
    elif name == "power":
        painter.drawArc(QRectF(4.5, 5.0, 15.0, 15.0), 130 * 16, 280 * 16)
        line(12, 3.4, 12, 11.6)
    elif name == "palette":
        palette = QPainterPath()
        palette.moveTo(12.0, 3.2)
        palette.cubicTo(7.0, 3.2, 3.2, 7.0, 3.2, 11.8)
        palette.cubicTo(3.2, 16.5, 7.0, 20.5, 11.6, 20.5)
        palette.cubicTo(13.2, 20.5, 14.2, 19.6, 14.2, 18.4)
        palette.cubicTo(14.2, 17.7, 13.8, 17.2, 13.8, 16.5)
        palette.cubicTo(13.8, 15.5, 14.6, 14.8, 15.6, 14.8)
        palette.lineTo(17.2, 14.8)
        palette.cubicTo(19.4, 14.8, 20.8, 13.4, 20.8, 11.4)
        palette.cubicTo(20.8, 6.8, 17.0, 3.2, 12.0, 3.2)
        palette.closeSubpath()
        painter.drawPath(palette)
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        for x, y in ((7.6, 11.2), (9.8, 8.0), (13.2, 6.8), (16.2, 8.5)):
            painter.drawEllipse(QPointF(x, y), 1.15, 1.15)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
    elif name == "info":
        painter.drawEllipse(QPointF(12, 12), 8.6, 8.6)
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(12, 8.0), 1.15, 1.15)
        painter.setPen(pen)
        line(12, 11.0, 12, 17.0)
    elif name == "copy":
        painter.drawRoundedRect(QRectF(8.2, 8.2, 11.2, 11.2), 2.2, 2.2)
        path = QPainterPath()
        path.moveTo(5.6, 15.8)
        path.lineTo(5.6, 6.2)
        path.cubicTo(5.6, 5.0, 6.4, 4.4, 7.4, 4.4)
        path.lineTo(16.0, 4.4)
        painter.drawPath(path)
    elif name == "trash":
        line(5.2, 7.4, 18.8, 7.4)
        line(9.4, 4.8, 14.6, 4.8)
        painter.drawRoundedRect(QRectF(7.0, 7.4, 10.0, 12.0), 1.6, 1.6)
        line(10.2, 10.4, 10.2, 16.4)
        line(13.8, 10.4, 13.8, 16.4)
    elif name == "file":
        path = QPainterPath()
        path.moveTo(6.0, 3.5)
        path.lineTo(13.5, 3.5)
        path.lineTo(18.5, 8.5)
        path.lineTo(18.5, 20.5)
        path.lineTo(6.0, 20.5)
        path.closeSubpath()
        painter.drawPath(path)
        line(13.5, 3.5, 13.5, 8.5)
        line(13.5, 8.5, 18.5, 8.5)
    elif name == "folder":
        path = QPainterPath()
        path.moveTo(3.5, 6.5)
        path.lineTo(9.5, 6.5)
        path.lineTo(11.2, 8.5)
        path.lineTo(20.5, 8.5)
        path.lineTo(20.5, 18.5)
        path.lineTo(3.5, 18.5)
        path.closeSubpath()
        painter.drawPath(path)
    elif name == "mic":
        painter.drawRoundedRect(QRectF(9.0, 3.2, 6.0, 10.4), 3.0, 3.0)
        path = QPainterPath()
        path.moveTo(6.0, 11.4)
        path.cubicTo(6.0, 17.0, 8.8, 19.2, 12.0, 19.2)
        path.cubicTo(15.2, 19.2, 18.0, 17.0, 18.0, 11.4)
        painter.drawPath(path)
        line(12.0, 19.2, 12.0, 21.4)
        line(8.4, 21.4, 15.6, 21.4)
    elif name == "stop":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(6.5, 6.5, 11.0, 11.0), 2.2, 2.2)
    elif name == "hourglass":
        path = QPainterPath()
        path.moveTo(6.4, 3.8)
        path.lineTo(17.6, 3.8)
        path.lineTo(17.6, 7.0)
        path.cubicTo(17.6, 9.4, 14.6, 10.6, 13.0, 12.0)
        path.cubicTo(14.6, 13.4, 17.6, 14.6, 17.6, 17.0)
        path.lineTo(17.6, 20.2)
        path.lineTo(6.4, 20.2)
        path.lineTo(6.4, 17.0)
        path.cubicTo(6.4, 14.6, 9.4, 13.4, 11.0, 12.0)
        path.cubicTo(9.4, 10.6, 6.4, 9.4, 6.4, 7.0)
        path.closeSubpath()
        painter.drawPath(path)
    else:
        painter.drawEllipse(QPointF(12, 12), 6.0, 6.0)
    painter.restore()


# ---------------------------------------------------------------------------
# Surfaces, elevation and tray icons
# ---------------------------------------------------------------------------
def paint_elevation(
    painter: QPainter,
    rect: QRectF,
    radius: float,
    theme: Theme,
    level: int = 2,
) -> None:
    """Paint a soft Material 3-like elevation shadow behind a surface."""

    # Dark surfaces rely more on tonal contrast; light surfaces get a clearer shadow.
    layer_scale = 0.55 if theme.is_dark else 1.0
    layers = {
        1: ((5.0, 14), (2.0, 10)),
        2: ((8.0, 18), (4.0, 14), (1.0, 10)),
        3: ((12.0, 20), (7.0, 16), (3.0, 12), (1.0, 9)),
    }.get(level, ())
    for spread, alpha in layers:
        c = QColor(theme.shadow)
        c.setAlpha(int(alpha * layer_scale))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(c)
        painter.drawRoundedRect(
            rect.adjusted(-spread * 0.55, -spread * 0.25 + 3.0, spread * 0.55, spread + 4.0),
            radius + spread * 0.4,
            radius + spread * 0.4,
        )


def paint_surface(
    painter: QPainter,
    rect: QRectF,
    color: QColor,
    radius: float,
    *,
    outline: QColor | None = None,
    outline_width: float = 1.0,
) -> None:
    painter.setPen(QPen(outline, outline_width) if outline is not None else Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRoundedRect(rect, radius, radius)


def paint_focus_ring(
    painter: QPainter,
    rect: QRectF,
    radius: float,
    theme: Theme,
    width: float = 3.0,
) -> None:
    """Paint the standard M3 focus indicator: 3 dp secondary outline."""

    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(theme.secondary, width))
    painter.drawRoundedRect(rect, radius, radius)
    painter.restore()


@lru_cache(maxsize=1)
def make_bird_icon() -> QIcon:
    """Build the supplied bird logo as a multi-size QIcon for tray and window use."""

    ico_path = asset_path("das_keyboard.ico")
    if ico_path.is_file():
        bundled = QIcon(str(ico_path))
        if not bundled.isNull() and len(bundled.availableSizes()) >= 8:
            return bundled
    icon = QIcon()
    source = _bird_pixmap(str(asset_path("das_bird.png")))
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        if source is not None:
            pixmap = source.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        else:
            pixmap = QPixmap(size, size)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            draw_bird_logo(painter, QRectF(1, 1, size - 2, size - 2))
            painter.end()
        icon.addPixmap(pixmap)
    return icon


def make_tray_icon(mode: str, theme: Theme) -> QIcon:
    """Return the supplied bird logo for the tray and window icon.

    The mode and theme arguments are kept for API compatibility; the logo is
    identical across modes and color schemes.
    """

    return make_bird_icon()

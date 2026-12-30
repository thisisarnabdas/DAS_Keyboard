# SPDX-License-Identifier: AGPL-3.0-or-later
"""Material 3 motion tokens and reduced-motion helpers."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import QEasingCurve, QPointF

# Material 3 easing and duration tokens (baseline/legacy motion system).
DURATION_SHORT2 = 100
DURATION_SHORT3 = 150
DURATION_SHORT4 = 200
DURATION_MEDIUM1 = 250

HOVER_DURATION = DURATION_SHORT3
MENU_OPEN_DURATION = DURATION_SHORT3
MENU_CLOSE_DURATION = DURATION_SHORT2
SELECTION_DURATION = DURATION_SHORT4
DIALOG_ENTER_DURATION = DURATION_SHORT4
DIALOG_EXIT_DURATION = DURATION_SHORT3
THEME_DURATION = DURATION_MEDIUM1
REDUCED_FADE_DURATION = DURATION_SHORT2

# cubic-bezier control points from the M3 easing token tables.
CURVE_STANDARD = (0.2, 0.0, 0.0, 1.0)
CURVE_STANDARD_DECELERATE = (0.0, 0.0, 0.0, 1.0)
CURVE_STANDARD_ACCELERATE = (0.3, 0.0, 1.0, 1.0)


def _bezier_curve(
    controls: tuple[float, float, float, float],
) -> QEasingCurve:
    x1, y1, x2, y2 = controls
    curve = QEasingCurve()
    curve.setType(QEasingCurve.Type.BezierSpline)
    curve.addCubicBezierSegment(
        QPointF(x1, y1),
        QPointF(x2, y2),
        QPointF(1.0, 1.0),
    )
    return curve


EASE_STANDARD = _bezier_curve(CURVE_STANDARD)
EASE_STANDARD_DECELERATE = _bezier_curve(CURVE_STANDARD_DECELERATE)
EASE_STANDARD_ACCELERATE = _bezier_curve(CURVE_STANDARD_ACCELERATE)

_SPI_GETCLIENTAREAANIMATION = 0x1042


def animations_enabled() -> bool:
    """Return whether Windows client-area animations are enabled.

    When Windows animations are turned off, spatial motion is skipped and
    transitions fall back to a short opacity fade.
    """

    if sys.platform != "win32":
        return True
    try:
        enabled = ctypes.c_int(1)
        result = ctypes.windll.user32.SystemParametersInfoW(
            _SPI_GETCLIENTAREAANIMATION,
            0,
            ctypes.byref(enabled),
            0,
        )
        if result:
            return bool(enabled.value)
    except Exception:
        pass
    return True


def configure_animation(
    animation,
    duration_ms: int,
    curve: QEasingCurve,
    *,
    reduced_fade: bool = False,
) -> None:
    """Apply M3 duration and easing, falling back to a fade under reduced motion.

    ``reduced_fade=True`` keeps a short opacity fade for transitions that are
    already fades. Spatial animations should pass ``False`` and be skipped or
    replaced with an explicit fade by the caller.
    """

    if animations_enabled():
        animation.setDuration(duration_ms)
        animation.setEasingCurve(curve)
        return
    animation.setDuration(REDUCED_FADE_DURATION if reduced_fade else 0)
    animation.setEasingCurve(EASE_STANDARD)

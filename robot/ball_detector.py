"""
Per-frame tennis ball detection. Optic-yellow is a very distinct color
against any common court surface, so a simple HSV threshold + contour
circularity filter is enough - no neural network needed. Tune
BALL_HSV_LOWER/UPPER in shared/protocol.py against actual lighting rather
than reaching for a heavier detector first.

Returns a bearing/size signal (pixel position + apparent radius), consumed
directly by controller.py as a visual-servo target - no coordinate system
involved.
"""
from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

from shared.protocol import BALL_HSV_LOWER, BALL_HSV_UPPER, MIN_CIRCULARITY, MIN_CONTOUR_AREA_PX


@dataclass
class BallDetection:
    pixel_xy: tuple
    radius_px: float


def _circularity(contour) -> float:
    area = cv2.contourArea(contour)
    if area < MIN_CONTOUR_AREA_PX:
        return 0.0
    (_, radius) = cv2.minEnclosingCircle(contour)
    circle_area = np.pi * radius * radius
    if circle_area == 0:
        return 0.0
    return area / circle_area


def detect_ball(frame_bgr: np.ndarray) -> Optional[BallDetection]:
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array(BALL_HSV_LOWER), np.array(BALL_HSV_UPPER))
    mask = cv2.erode(mask, None, iterations=2)
    mask = cv2.dilate(mask, None, iterations=2)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None

    best = None
    best_circularity = 0.0
    for c in contours:
        circularity = _circularity(c)
        if circularity < MIN_CIRCULARITY or circularity < best_circularity:
            continue
        best_circularity = circularity
        best = c

    if best is None:
        return None

    (x, y), radius = cv2.minEnclosingCircle(best)
    return BallDetection(pixel_xy=(x, y), radius_px=radius)

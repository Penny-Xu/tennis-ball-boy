"""
Per-frame net-post detection, used for the return-home leg. The net's top
band is white by regulation (see docs/DESIGN.md §2), so this reuses the
same HSV-threshold technique as ball detection, just tuned for white
instead of optic-yellow.

Heuristic (first pass - expect to tune against real courts, this is a
harder detection problem than the ball's very reliable, unique color):
find the net's top band as the widest, most horizontally-elongated white
contour in frame, then target whichever end of that band (left or right)
is nearer the frame's horizontal center - that's the direction of the
nearest post. Apparent band thickness (bounding-box height) stands in for
"how close," the same role ball radius plays in ball_detector.py.
"""
from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

from shared.protocol import FRAME_WIDTH_PX, MIN_CONTOUR_AREA_PX, WHITE_HSV_LOWER, WHITE_HSV_UPPER

MIN_BAND_ASPECT_RATIO = 3.0  # width / height - filters out lines/blobs that aren't the net band


@dataclass
class PostDetection:
    pixel_xy: tuple
    size_px: float  # band bounding-box height at the targeted end, as a closeness proxy


def detect_post(frame_bgr: np.ndarray) -> Optional[PostDetection]:
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array(WHITE_HSV_LOWER), np.array(WHITE_HSV_UPPER))
    mask = cv2.erode(mask, None, iterations=1)
    mask = cv2.dilate(mask, None, iterations=1)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None

    band = None
    band_rect = None
    best_area = 0.0
    for c in contours:
        area = cv2.contourArea(c)
        if area < MIN_CONTOUR_AREA_PX:
            continue
        x, y, w, h = cv2.boundingRect(c)
        if h == 0 or w / h < MIN_BAND_ASPECT_RATIO:
            continue
        if area > best_area:
            best_area = area
            band = c
            band_rect = (x, y, w, h)

    if band is None:
        return None

    x, y, w, h = band_rect
    frame_center_x = FRAME_WIDTH_PX / 2.0
    left_end_x, right_end_x = x, x + w
    target_x = left_end_x if abs(left_end_x - frame_center_x) < abs(right_end_x - frame_center_x) else right_end_x

    return PostDetection(pixel_xy=(float(target_x), float(y + h / 2.0)), size_px=float(h))

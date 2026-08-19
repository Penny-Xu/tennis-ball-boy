"""
Reports area/circularity for every HSV-passing blob in an image, with no
size/shape filtering - so we can see the real distribution of values (real
ball vs. noise) and pick thresholds based on data instead of guessing.

Usage: python3 inspect_candidates.py training_images/img_000.jpg
"""
import sys

import cv2
import numpy as np

sys.path.insert(0, ".")
from shared.protocol import BALL_HSV_LOWER, BALL_HSV_UPPER

image_path = sys.argv[1] if len(sys.argv) > 1 else "training_images/img_000.jpg"
frame = cv2.imread(image_path)

hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
mask = cv2.inRange(hsv, np.array(BALL_HSV_LOWER), np.array(BALL_HSV_UPPER))
mask = cv2.erode(mask, None, iterations=2)
mask = cv2.dilate(mask, None, iterations=2)

contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

candidates = []
for c in contours:
    area = cv2.contourArea(c)
    if area < 2:  # skip pure single-pixel noise, keep everything else
        continue
    (x, y), radius = cv2.minEnclosingCircle(c)
    circle_area = np.pi * radius * radius
    circularity = area / circle_area if circle_area > 0 else 0.0
    candidates.append((area, circularity, x, y, radius))

candidates.sort(key=lambda c: -c[0])  # largest first

print(f"{len(candidates)} candidate blobs (sorted by area, largest first):\n")
print(f"{'area':>8} {'circularity':>12} {'x':>8} {'y':>8} {'radius':>8}")
for area, circ, x, y, radius in candidates:
    print(f"{area:8.1f} {circ:12.3f} {x:8.1f} {y:8.1f} {radius:8.2f}")

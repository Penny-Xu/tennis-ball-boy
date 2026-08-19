"""
Pre-labels captured training images using an HSV ball detector, generating
YOLO-format bounding box labels (class 0 = tennis ball) to save on manual
annotation work. Unlike robot/ball_detector.py's detect_ball() (which only
returns the single best match), this finds ALL HSV-passing candidates per
image, so multi-ball photos get multiple boxes.

Deliberately uses STRICTER thresholds than the deployed detector in
shared/protocol.py, not the same ones. The deployed detector has to stay
permissive to have any chance at the hard far-corner case; for *labeling*
the priority is the opposite - a missed ball just means "label this one by
hand" (safe), but a false-positive box actively corrupts training data
(actively harmful - first attempt at this produced ~49 boxes/image, almost
all noise on tree foliage/fence, from reusing the deployed detector's loose
far-range thresholds here). Tune these constants directly if needed.

Images where nothing was found get an empty label file (correct for a
genuine no-ball negative example) and are also printed at the end so you
can check whether it's really ball-free or the detector just missed a real
ball that needs manual labeling.

Run from the project root:
    python3 prelabel_training_data.py
"""
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shared.protocol import BALL_HSV_LOWER, BALL_HSV_UPPER

# Stricter than shared/protocol.py's deployed values - see module docstring.
LABELING_MIN_AREA_PX = 45
LABELING_MIN_CIRCULARITY = 0.75

IMAGE_DIR = "training_images"


def find_all_balls(frame_bgr):
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array(BALL_HSV_LOWER), np.array(BALL_HSV_UPPER))
    mask = cv2.erode(mask, None, iterations=2)
    mask = cv2.dilate(mask, None, iterations=2)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    results = []
    for c in contours:
        area = cv2.contourArea(c)
        if area < LABELING_MIN_AREA_PX:
            continue
        (x, y), radius = cv2.minEnclosingCircle(c)
        circle_area = np.pi * radius * radius
        circularity = area / circle_area if circle_area > 0 else 0.0
        if circularity < LABELING_MIN_CIRCULARITY:
            continue
        results.append((x, y, radius))
    return results


def main():
    image_paths = sorted(glob.glob(os.path.join(IMAGE_DIR, "*.jpg")))
    if not image_paths:
        raise SystemExit(f"No images found in {IMAGE_DIR}/")

    no_detection = []
    total_boxes = 0

    for path in image_paths:
        frame = cv2.imread(path)
        h, w = frame.shape[:2]
        balls = find_all_balls(frame)

        label_path = path.rsplit(".", 1)[0] + ".txt"
        with open(label_path, "w") as f:
            for (x, y, r) in balls:
                x_center, y_center = x / w, y / h
                box_w, box_h = (2 * r) / w, (2 * r) / h
                f.write(f"0 {x_center:.6f} {y_center:.6f} {box_w:.6f} {box_h:.6f}\n")

        if balls:
            print(f"{path}: {len(balls)} ball(s) auto-labeled")
            total_boxes += len(balls)
        else:
            no_detection.append(path)

    print(f"\nDone. {len(image_paths) - len(no_detection)}/{len(image_paths)} images auto-labeled, {total_boxes} boxes total.")
    if no_detection:
        print(f"\n{len(no_detection)} images need a manual check (no detection found - "
              f"could be a genuine no-ball negative, or a miss that needs manual labeling):")
        for p in no_detection:
            print(" ", p)


if __name__ == "__main__":
    main()

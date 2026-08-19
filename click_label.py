"""
Interactive click-to-label tool. Click on each ball in the image (supports
multiple clicks for multi-ball photos); the box size is measured from the
actual local HSV blob at your click point, not guessed or fixed - since you
already solved "where is the ball," this only needs to answer "how big does
it look right here," a much easier, well-posed question than searching the
whole image blind.

Controls:
  Left-click  - mark a ball (repeat for multiple balls in one image)
  n / Space   - save this image's labels and move to the next image
  u           - undo the last click on the current image
  q           - quit (progress on already-completed images is saved)

Run from the project root:
    python3 click_label.py
"""
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, ".")
from shared.protocol import BALL_HSV_LOWER, BALL_HSV_UPPER

IMAGE_DIR = "training_images"
LOCAL_CROP_RADIUS = 60   # search window around each click, in pixels
FALLBACK_BOX_RADIUS = 15  # used only if no matching blob is found near the click


def measure_local_ball(frame_bgr, click_x, click_y):
    """Find the HSV blob at/near the click point and return its (radius) in
    full-image pixels, or None if nothing matched nearby."""
    h, w = frame_bgr.shape[:2]
    x0, y0 = max(0, click_x - LOCAL_CROP_RADIUS), max(0, click_y - LOCAL_CROP_RADIUS)
    x1, y1 = min(w, click_x + LOCAL_CROP_RADIUS), min(h, click_y + LOCAL_CROP_RADIUS)
    crop = frame_bgr[y0:y1, x0:x1]

    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array(BALL_HSV_LOWER), np.array(BALL_HSV_UPPER))
    mask = cv2.dilate(mask, None, iterations=1)  # bridge small gaps within the ball's own texture

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    local_click = (click_x - x0, click_y - y0)

    best = None
    best_dist = float("inf")
    for c in contours:
        (cx, cy), radius = cv2.minEnclosingCircle(c)
        dist = np.hypot(cx - local_click[0], cy - local_click[1])
        # Prefer a contour that actually contains the click point; fall back
        # to the closest one if none strictly contain it.
        contains = cv2.pointPolygonTest(c, local_click, False) >= 0
        score = dist if not contains else dist - 10000  # bias strongly toward containment
        if score < best_dist:
            best_dist = score
            best = radius

    return best


def main():
    image_paths = sorted(glob.glob(os.path.join(IMAGE_DIR, "*.jpg")))
    if not image_paths:
        raise SystemExit(f"No images found in {IMAGE_DIR}/")

    for path in image_paths:
        frame = cv2.imread(path)
        h, w = frame.shape[:2]
        clicks = []  # list of (x, y, radius)

        window = f"{path} - click balls, 'n' next, 'u' undo, 'q' quit"

        def on_click(event, x, y, flags, param):
            if event == cv2.EVENT_LBUTTONDOWN:
                radius = measure_local_ball(frame, x, y)
                if radius is None:
                    radius = FALLBACK_BOX_RADIUS
                    print(f"  no local blob found at ({x},{y}) - using fallback box size, double-check this one")
                clicks.append((x, y, radius))
                print(f"  marked ball at ({x},{y}), radius {radius:.1f}")

        cv2.namedWindow(window)
        cv2.setMouseCallback(window, on_click)

        quit_all = False
        while True:
            display = frame.copy()
            for (x, y, r) in clicks:
                cv2.circle(display, (int(x), int(y)), int(r), (0, 255, 0), 2)
            cv2.putText(display, f"{len(clicks)} marked - n/space=next, u=undo, q=quit",
                        (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            cv2.imshow(window, display)
            key = cv2.waitKey(20) & 0xFF
            if key in (ord("n"), ord(" ")):
                break
            elif key == ord("u") and clicks:
                clicks.pop()
                print("  undid last click")
            elif key == ord("q"):
                quit_all = True
                break

        label_path = path.rsplit(".", 1)[0] + ".txt"
        with open(label_path, "w") as f:
            for (x, y, r) in clicks:
                x_center, y_center = x / w, y / h
                box_w, box_h = (2 * r) / w, (2 * r) / h
                f.write(f"0 {x_center:.6f} {y_center:.6f} {box_w:.6f} {box_h:.6f}\n")
        print(f"saved {len(clicks)} label(s) to {label_path}\n")

        cv2.destroyWindow(window)
        if quit_all:
            print("Stopped early - already-labeled images were saved.")
            break

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()

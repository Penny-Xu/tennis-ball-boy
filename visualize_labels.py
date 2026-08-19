"""
Draws every auto-generated bounding box from a YOLO label file onto its
image, so you can see exactly what the pre-labeling script is (mis)detecting.

Usage: python3 visualize_labels.py training_images/img_000.jpg
"""
import sys

import cv2

image_path = sys.argv[1] if len(sys.argv) > 1 else "training_images/img_000.jpg"
label_path = image_path.rsplit(".", 1)[0] + ".txt"

frame = cv2.imread(image_path)
h, w = frame.shape[:2]

with open(label_path) as f:
    lines = f.readlines()

print(f"{len(lines)} boxes in {label_path}")

for line in lines:
    _, xc, yc, bw, bh = line.split()
    xc, yc, bw, bh = float(xc) * w, float(yc) * h, float(bw) * w, float(bh) * h
    x1, y1 = int(xc - bw / 2), int(yc - bh / 2)
    x2, y2 = int(xc + bw / 2), int(yc + bh / 2)
    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 1)

out_path = "label_visualization.jpg"
cv2.imwrite(out_path, frame)
print("saved", out_path)

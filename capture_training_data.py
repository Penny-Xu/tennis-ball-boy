import cv2, os

os.makedirs("training_images", exist_ok=True)
cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)

if not cap.isOpened():
    raise SystemExit("Could not open camera at index 0 - try index 1 or 2 if this is a laptop with a built-in camera too.")

count = 0
print("Press Enter to capture a photo, Ctrl+C to stop.")
while True:
    input(f"[{count}] ready - move the ball, then press Enter...")
    ok, frame = cap.read()
    if not ok:
        print("capture failed, retrying")
        continue
    path = f"training_images/img_{count:03d}.jpg"
    cv2.imwrite(path, frame)
    print("saved", path, frame.shape)
    count += 1

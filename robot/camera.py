"""
Onboard camera capture - a USB webcam wired directly into the Jetson.
"""
import cv2

from shared.protocol import FRAME_HEIGHT_PX, FRAME_WIDTH_PX


def open_camera(index: int = 0) -> cv2.VideoCapture:
    cap = cv2.VideoCapture(index)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open camera at index {index}")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH_PX)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT_PX)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cap

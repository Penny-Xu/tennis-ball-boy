"""
Manual "point over" trigger: a physical push-button wired to a Jetson GPIO
pin. Deliberately the only way a fetch starts in phase 1 - no networking,
no auto-detection of rally state.
"""
import time

import Jetson.GPIO as GPIO

from shared.protocol import BUTTON_DEBOUNCE_S, BUTTON_PIN


class Button:
    def __init__(self):
        GPIO.setmode(GPIO.BOARD)
        GPIO.setup(BUTTON_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)
        self._last_state = GPIO.input(BUTTON_PIN)
        self._last_change = time.time()

    def was_pressed(self) -> bool:
        """Edge-triggered, debounced: True once per physical press."""
        state = GPIO.input(BUTTON_PIN)
        now = time.time()
        if state != self._last_state and (now - self._last_change) > BUTTON_DEBOUNCE_S:
            self._last_state = state
            self._last_change = now
            # Pulled up: a press pulls the pin LOW.
            return state == GPIO.LOW
        return False

    def close(self) -> None:
        GPIO.cleanup([BUTTON_PIN])

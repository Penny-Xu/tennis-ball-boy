"""
Ball scooper: MELIFE TT motor gearbox + rubber/foam rollers, driven by a
small PWM+direction motor driver board wired to the Jetson's GPIO header
(this motor is not part of the Rover's own drivetrain, so it needs its own
driver - see docs/DESIGN.md §3).
"""
import Jetson.GPIO as GPIO

from shared.protocol import SCOOPER_COLLECT, SCOOPER_MOTOR_DIR_PIN, SCOOPER_MOTOR_PWM_PIN, SCOOPER_OFF, SCOOPER_RELEASE

COLLECT_DUTY_CYCLE = 80   # 0-100, spins the rollers inward to sweep the ball in
RELEASE_DUTY_CYCLE = 60   # slower reverse spin is enough to eject


class Scooper:
    def __init__(self):
        GPIO.setmode(GPIO.BOARD)
        GPIO.setup(SCOOPER_MOTOR_DIR_PIN, GPIO.OUT)
        GPIO.setup(SCOOPER_MOTOR_PWM_PIN, GPIO.OUT)
        self._pwm = GPIO.PWM(SCOOPER_MOTOR_PWM_PIN, 1000)  # 1kHz
        self._pwm.start(0)

    def set_mode(self, mode: str) -> None:
        if mode == SCOOPER_COLLECT:
            GPIO.output(SCOOPER_MOTOR_DIR_PIN, GPIO.HIGH)
            self._pwm.ChangeDutyCycle(COLLECT_DUTY_CYCLE)
        elif mode == SCOOPER_RELEASE:
            GPIO.output(SCOOPER_MOTOR_DIR_PIN, GPIO.LOW)
            self._pwm.ChangeDutyCycle(RELEASE_DUTY_CYCLE)
        elif mode == SCOOPER_OFF:
            self._pwm.ChangeDutyCycle(0)
        else:
            raise ValueError(f"Unknown scooper mode: {mode}")

    def stop(self) -> None:
        self._pwm.ChangeDutyCycle(0)
        self._pwm.stop()
        GPIO.cleanup([SCOOPER_MOTOR_DIR_PIN, SCOOPER_MOTOR_PWM_PIN])

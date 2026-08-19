"""
Drive commands to the Waveshare Wave Rover's onboard ESP32 ("General Driver
for Robots"). That board already runs its own closed-loop motor PID - this
just sends it the documented JSON command over USB serial, exactly what the
stock app does under the hood.

    {"T": 1, "L": 0.3, "R": 0.3}   # left/right wheel speed, m/s, -0.5..0.5

Two hard-won details, discovered by testing against the real board (see
docs/DESIGN.md - the ESP32's USB-serial chip toggles the board's reset line
when a serial connection opens, same auto-reset circuitry used by flashing
tools like esptool):

1. DTR/RTS must be set to False *before* the port opens, not after -
   otherwise the brief pulse at open() time still triggers a reset.
2. The board takes several seconds to reboot and reach its main command
   loop after that reset. Sending commands before then is silently
   ignored. We wait for "Server Starts." (the last line the boot log
   prints, right before the command loop is ready) rather than guessing a
   fixed delay.

In real operation this reset only happens once, when RoverSerial is first
constructed at startup - not a recurring cost during actual driving.
"""
import json
import time

import serial

from shared.protocol import MAX_WHEEL_SPEED_MPS, ROVER_SERIAL_BAUD, ROVER_SERIAL_PORT

BOOT_READY_MARKER = b"Server Starts."
BOOT_TIMEOUT_S = 15.0


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class RoverSerial:
    def __init__(self, port: str = ROVER_SERIAL_PORT, baud: int = ROVER_SERIAL_BAUD):
        self._ser = serial.Serial()
        self._ser.port = port
        self._ser.baudrate = baud
        self._ser.timeout = 1
        self._ser.dtr = False
        self._ser.rts = False
        self._ser.open()
        self._wait_for_boot()

    def _wait_for_boot(self) -> None:
        buffer = b""
        start = time.time()
        while BOOT_READY_MARKER not in buffer and time.time() - start < BOOT_TIMEOUT_S:
            buffer += self._ser.read(500)
        if BOOT_READY_MARKER not in buffer:
            raise RuntimeError(
                f"Rover did not finish booting within {BOOT_TIMEOUT_S}s - check the USB "
                "connection and that the Rover has power.")
        self._ser.reset_input_buffer()

    def set_speeds(self, left: float, right: float) -> None:
        """left/right in -1..1, scaled to the Rover's actual m/s range."""
        l_mps = _clamp(left, -1.0, 1.0) * MAX_WHEEL_SPEED_MPS
        r_mps = _clamp(right, -1.0, 1.0) * MAX_WHEEL_SPEED_MPS
        self._send({"T": 1, "L": l_mps, "R": r_mps})

    def stop(self) -> None:
        self.set_speeds(0.0, 0.0)

    def _send(self, msg: dict) -> None:
        self._ser.write((json.dumps(msg) + "\n").encode())

    def close(self) -> None:
        self.stop()
        self._ser.close()

# Ball Boy

An autonomous tennis ball retrieval robot. Parked by the net just outside
the doubles sideline, it waits for a button press signaling a point has
ended, spins in place to spot the ball, drives out and collects it, finds
the nearest person and brings the ball to them, then returns to the
nearest net post and parks again.

Full design rationale and the reasoning behind each behavior:
[docs/DESIGN.md](docs/DESIGN.md).

## Hardware

- **Body:** Waveshare Wave Rover (its onboard ESP32 handles low-level
  motor control; the Jetson commands it over serial, doesn't replace it)
- **Brain:** NVIDIA Jetson Orin Nano, JetPack 6.2.1
- **Ball scooper:** MELIFE TT motor gearbox + rollers, own motor driver on
  Jetson GPIO
- **Trigger:** a physical push-button on Jetson GPIO
- **Camera:** one USB webcam, mast-mounted on the robot
- **Power:** Ryobi 18V battery → Wago lever nuts → 18V→12V and 12V→5V buck
  converters

## Why there's no localization anywhere in this codebase

The robot always starts and ends each trip from the same physical spot, and
every leg has a natural landmark to visually aim at instead: the ball
(HSV yellow), the nearest person (small pretrained detector), or the
nearest net post (HSV white threshold on the net's regulation-white top
band). Every navigation behavior is "rotate in place to find it, then
visually servo toward it" - no coordinate system, no odometry, no markers
to place. See [docs/DESIGN.md §2](docs/DESIGN.md#2-why-no-localization-is-needed-here)
for why this is reliable rather than just convenient.

## Layout

```
robot/
  rover_serial.py    # JSON-over-serial drive commands to the Rover's ESP32
  scooper.py           # GPIO motor control for the ball-collection rollers
  button.py              # manual point-over trigger
  camera.py                # onboard USB webcam capture
  ball_detector.py           # HSV yellow -> bearing/size servo signal
  person_detector.py           # YOLOv8n person detection -> bearing/size per person
  post_detector.py               # HSV white band -> nearest net post bearing/size
  controller.py                    # visual-servo steering, shared across all three targets
  point_state.py                     # rally state machine
  main.py                              # main loop

shared/
  protocol.py    # states, GPIO pin map, HSV ranges, servo/scan tuning constants
```

## Setup (Jetson Orin Nano)

1. Flash JetPack 6.2.1 to a microSD card (Balena Etcher).
2. First boot: `sudo systemctl enable ssh` for headless operation once
   mounted on the robot.
3. Set the power mode for battery operation: `sudo nvpmodel -m <7W-id>`
   (check `sudo nvpmodel -q --verbose` for the mode ID on your JetPack
   version).
4. Serial + GPIO access without sudo: `sudo usermod -aG dialout $USER`,
   then follow `Jetson.GPIO`'s one-time udev setup.
5. ```
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```
6. Plug the USB cable from the Jetson into the Rover's ESP32 board, confirm
   it enumerates: `ls /dev/ttyUSB*`.
7. Check the GPIO pin numbers in `shared/protocol.py` (`BUTTON_PIN`,
   `SCOOPER_MOTOR_PWM_PIN`, `SCOOPER_MOTOR_DIR_PIN`) against your actual
   wiring.
8. Run it:
   ```
   python -m robot.main
   ```

## Tuning before real use

- `BALL_HSV_LOWER/UPPER` and `WHITE_HSV_LOWER/UPPER` in
  `shared/protocol.py` - both need real-world tuning against actual court
  lighting. The white threshold especially: net-post/line detection is a
  harder problem than the ball's very reliable, unique color and will need
  more iteration.
- `FULL_ROTATION_SWEEP_S` - calibrate against the actual chassis turn rate
  so it corresponds to roughly one full rotation.
- `CLOSE_ENOUGH_PERSON_HEIGHT_PX` - tune the stop distance for comfort/
  safety so a person steps forward to take the ball rather than the robot
  closing the last distance itself.

## Status

Phase 1 prototype: manual-trigger fetch, single robot, no networking
anywhere in the system. See
[docs/DESIGN.md §8](docs/DESIGN.md#8-open-questions--next-steps) for open
questions before real-world testing.

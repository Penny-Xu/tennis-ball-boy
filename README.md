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
- **Brain:** NVIDIA Jetson Orin Nano, JetPack 7.2 (L4T R39.2)
- **Ball scooper:** MELIFE TT motor gearbox + rollers, own motor driver on
  Jetson GPIO
- **Trigger:** a physical push-button on Jetson GPIO
- **Camera:** one USB webcam, mast-mounted on the robot
- **Power:** Ryobi 18V battery → Wago lever nuts → 18V→12V and 12V→5V buck
  converters

## Why there's no localization anywhere in this codebase

The robot always starts and ends each trip from the same physical spot, and
every leg has a natural landmark to visually aim at instead: the ball
(a custom-trained RF-DETR model via Roboflow - see
[docs/DESIGN.md §8](docs/DESIGN.md#8-training-and-deploying-a-custom-ball-detector-rf-detr);
an original HSV-yellow threshold also still exists in `ball_detector.py`
but isn't what `main.py` runs anymore), the nearest person (small
pretrained detector), or the nearest net post (HSV white threshold on the
net's regulation-white top band). Every navigation behavior is "rotate in
place to find it, then visually servo toward it" - no coordinate system,
no odometry, no markers to place. See
[docs/DESIGN.md §2](docs/DESIGN.md#2-why-no-localization-is-needed-here)
for why this is reliable rather than just convenient.

## Layout

```
robot/
  rover_serial.py    # JSON-over-serial drive commands to the Rover's ESP32
  scooper.py           # GPIO motor control for the ball-collection rollers
  button.py              # manual point-over trigger
  camera.py                # onboard USB webcam capture
  ball_detector.py           # HSV yellow -> bearing/size servo signal (superseded, kept for reference)
  rf_detr_ball_detector.py     # trained RF-DETR model via Roboflow Inference -> normalized bearing/size
  person_detector.py             # YOLOv8n person detection -> bearing/size per person
  post_detector.py                 # HSV white band -> nearest net post bearing/size
  controller.py                      # visual-servo steering (pixel- and normalized-input variants)
  point_state.py                     # rally state machine
  main.py                              # main loop

shared/
  protocol.py    # states, GPIO pin map, HSV ranges, servo/scan tuning constants
```

## Setup (Jetson Orin Nano) - one-time

1. Flash JetPack 7.2 (L4T R39.2) to the Jetson (Balena Etcher).
2. First boot: `sudo systemctl enable ssh` for headless operation once
   mounted on the robot.
3. Serial + GPIO access without sudo: `sudo usermod -aG dialout $USER`,
   then follow `Jetson.GPIO`'s one-time udev setup.
4. ```
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```
5. Install Docker + the NVIDIA Container Runtime, then Roboflow Inference
   (`pip install inference inference-sdk inference-cli`) - this is what
   actually serves the trained RF-DETR model with GPU acceleration; see
   [docs/DESIGN.md §8](docs/DESIGN.md#8-training-and-deploying-a-custom-ball-detector-rf-detr).
6. Plug the USB cable from the Jetson into the Rover's ESP32 board, confirm
   it enumerates: `ls /dev/ttyUSB*`.
7. Check the GPIO pin numbers in `shared/protocol.py` (`BUTTON_PIN`,
   `SCOOPER_MOTOR_PWM_PIN`, `SCOOPER_MOTOR_DIR_PIN`) against your actual
   wiring. (`BUTTON_PIN` isn't physically wired yet as of this writing -
   see the `BALL_BOY_SKIP_BUTTON` bypass below.)

## Running it - every boot

```bash
# 1. Go to the project and activate the venv
cd ~/Desktop/tennis      # or wherever this repo lives on the Jetson
source .venv/bin/activate

# 2. Set the API key
export ROBOFLOW_API_KEY="..."

# 3. Lock in max clocks - doesn't persist across reboots on its own
sudo nvpmodel -m 0
sudo jetson_clocks

# 4. Start the Roboflow Inference Docker container with GPU providers enabled
export ONNXRUNTIME_EXECUTION_PROVIDERS='[CUDAExecutionProvider]'
inference server start

# 5. Confirm it's actually up before trusting it
inference server status

# 6. Confirm the Rover shows up
ls /dev/ttyUSB0

# 7. Run it. Drop BALL_BOY_SKIP_BUTTON once the physical button is wired.
BALL_BOY_SKIP_BUTTON=1 python3 -m robot.main
```

If `ssh penny@penny.local` doesn't resolve, the Jetson likely isn't on
WiFi (mDNS needs a live network connection to work at all) - check via a
directly-attached monitor, or `hostname -I` once logged in locally to get
an IP to SSH to directly instead.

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

## Performance notes (RF-DETR ball detector)

As of 2026-08-21: ~5fps via the Docker/HTTP inference path at full
1920x1080 resolution (0.181s/call). GPU use was uncertain from
`tegrastats` alone (it mostly read 0%, with only rare brief spikes) but
was confirmed genuine by loading the cached model directly and checking
`onnxruntime`'s `session.get_providers()` - `CUDAExecutionProvider` really
is active, it's just a brief burst inside a longer, CPU-bound request. The
bulk of the ~0.18s appears to be JPEG encode/decode of the full-resolution
frame and Workflow orchestration, not model compute.

Confirmed by a resize experiment (`test_resize_fps.py`): downsizing the
frame before sending cuts round-trip meaningfully with no confidence loss
on the one test frame used - 960px width: 0.103s (~9.7fps); 640px: 0.087s
(~11.5fps), vs. 0.181s (~5.5fps) at full 1920px. Not yet adopted in
`robot/rf_detr_ball_detector.py` - still needs testing specifically
against a distant/far-corner ball before committing to a smaller size,
since that's the scenario a smaller frame is most likely to hurt. See
[docs/DESIGN.md §8](docs/DESIGN.md#8-training-and-deploying-a-custom-ball-detector-rf-detr)
for the full writeup.

## Status

Phase 1 prototype: manual-trigger fetch, single robot, no networking
anywhere in the system. See
[docs/DESIGN.md §9](docs/DESIGN.md#9-open-questions--next-steps) for open
questions before real-world testing.

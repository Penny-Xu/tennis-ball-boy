# Ball Boy — Autonomous Tennis Ball Retrieval Robot

Prototype design document — Phase 1 (v4: single robot, real hardware)

## 1. Concept

A single ground robot that behaves like a human ball-kid: parked by the net
just outside the doubles sideline, it waits for a signal that a point has
ended, spins in place to spot the ball anywhere on the court, drives out
and collects it, finds the nearest person and brings it to them (they hand
it on to the actual server - simplifies the robot's job considerably), then
returns to the nearest net post and parks again.

### Design history in one paragraph
Earlier versions of this design explored an external elevated camera (v1),
a fully onboard two-robot system with wheel-odometry navigation (v2), and a
hybrid with a dedicated net-post localization station (v3). This version
(v4) is built around the real hardware in hand - a Waveshare Wave Rover
chassis and an NVIDIA Jetson Orin Nano - and a simpler behavioral model the
robot doesn't need to solve general localization for at all: it never
travels far from a single known spot, so it can navigate entirely by
*visually finding and driving toward things* (the ball, the nearest person,
a net post) rather than tracking its own position in any coordinate system.
No external station, no odometry, no markers to place.

### Phase 1 scope
- One robot, parked by the net just outside the doubles sideline.
- **Manual point-over trigger** (a physical button) - no automatic rally/
  point-end detection. Removes the least reliable part of every earlier
  version of this design.
- On trigger: rotate in place to find the ball, drive to it and collect it,
  rotate to find the nearest person and bring the ball to them, then rotate
  to find the nearest net post and return there.
- Every navigation step is visual servoing toward a detected target -
  there is no global coordinate system anywhere in this design.

## 2. Why no localization is needed here

The key behavioral choice that makes this tractable: the robot always
starts and ends each trip from the same physical spot, and every leg of the
trip has a natural, visually-findable landmark to aim at:

| Leg | Target | How it's found |
|---|---|---|
| Fetch the ball | the ball | trained RF-DETR model, served via Roboflow Inference (§8) - HSV color threshold (optic yellow) was the original approach, kept as `ball_detector.py` but no longer what `main.py` runs |
| Deliver it | nearest person | lightweight object detector (person class) |
| Return home | nearest net post | HSV white threshold on the net's top band |

Each leg is the same pattern: **rotate in place scanning with a detector,
then visually servo toward whatever was found.** No coordinates, no
odometry, no markers, no external camera. This is the same technique used
in every earlier version for ball-chasing specifically - this version just
extends it to be the *only* navigation technique needed anywhere in the
system.

Two rule-based facts about tennis courts make this reliable rather than
approximate:
- **The net's top band is always white** (ITF regulation - the mesh below
  it is usually dark specifically for ball contrast, but the top band is
  always a white strip spanning the full court width), and **court lines
  are white** on the large majority of courts. A simple white HSV threshold
  is a robust, general detector for both - no court-specific tuning needed
  beyond the same lighting adjustments any color threshold needs.
- **Net posts are required to sit outside the doubles sidelines** (0.914m/
  3ft, by rule) - so "go to the nearest net post" *is* "get out of the
  doubles court," with no separate sideline-detection or lateral-correction
  step needed. One detector, one target, done.

## 3. Hardware

- **Body:** Waveshare Wave Rover. Its onboard ESP32 ("General Driver for
  Robots") already handles motor PID, IMU, and low-level motion - the
  Jetson talks to it, it doesn't replace it.
- **Brain:** NVIDIA Jetson Orin Nano, JetPack 7.2 (L4T R39.2), running at
  the 15W/MAXN power mode
  (`nvpmodel -m 0` + `jetson_clocks`, reapplied on every boot - it doesn't
  persist across reboots on its own). Originally planned to run at 7W
  since classical CV didn't need the headroom, but the RF-DETR model (§8)
  benefits from the GPU clock margin 15W allows, even capped at this
  board's stock ~635MHz ceiling (see §8's note on "Super Mode").
- **Ball scooper:** MELIFE TT motor gearbox + rubber/foam rollers, driven
  by its own small motor driver board (not part of the Rover's own
  drivetrain), controlled from Jetson GPIO.
- **Manual trigger:** a physical push-button wired to a Jetson GPIO pin.
  Deliberately no networking involved in triggering a fetch.
- **Camera:** one USB webcam, mast-mounted for the best practical sightline
  while the robot is parked and rotating in place.
- **Power (target field design, not yet built):** Ryobi 18V battery via a
  power-tool-battery adapter dock, Wago 221 lever nuts for tool-free
  distribution, two buck converters (18V→12V for the Rover/scooper driver,
  12V→5V for the Jetson). The 5V stage needs to be rated for the Jetson's
  *peak* current draw, not just its average, to avoid brownout resets under
  load.
- **Power (current bench testing):** Jetson on wall-outlet power; the
  Rover runs on its own separate battery, as it does under phone/app
  control too. The two are only ever connected via the USB serial cable
  (§4) - not through the Waveshare adapter board, which is what caused the
  dual-power-source smoke incident early in this build. A portable
  power bank for the Jetson is the likely next step once testing moves off
  a wall outlet, ahead of committing to the full buck-converter chain
  above.

## 4. Communication with the Rover

The Jetson talks to the Rover's ESP32 over USB serial at 115200 baud using
its documented JSON command protocol - no custom firmware, no bypassing the
board that's already handling low-level motor control:

```python
{"T": 1, "L": 0.3, "R": 0.3}   # direct left/right wheel speed, m/s, range -0.5..0.5
```

This is the only thing `robot/rover_serial.py` does - translate a
`(left_speed, right_speed)` pair from the steering controller into that
JSON message.

## 5. Point / rally state machine

| State | Trigger to enter | What happens |
|---|---|---|
| `AT_HOME` | Startup / `ARRIVED_HOME` completes | Parked, scooper off, waiting for the button |
| `SCAN_FOR_BALL` | Button pressed | Rotate in place; first plausible ball detection wins - stop and lock on |
| `CHASE_BALL` | Ball found | Visual-servo toward it, scooper spinning in collect mode |
| `COLLECT` | Ball fills enough of the frame | Slow final approach, scooper sweeps it in |
| `SCAN_FOR_PERSON` | Ball collected | Rotate through a full sweep (not early-exit - see §6), recording every person detection with its apparent size and the heading it was seen at |
| `APPROACH_PERSON` | Sweep complete, at least one person found | Turn back toward the largest (closest) detection's recorded heading, then visual-servo in |
| `RELEASE_TO_PERSON` | Close enough to the person | Stop, release the ball, back off slightly |
| `SCAN_FOR_POST` | Ball released, **or** `SCAN_FOR_PERSON` completes with nobody found (edge case) | Rotate in place; first plausible net-post detection wins |
| `RETURN_TO_POST` | Post found | Visual-servo toward it |
| `ARRIVED_HOME` | Close enough to the post | Stop; back to `AT_HOME` |

**Edge cases handled explicitly:**
- No person found after a full sweep → go straight to `SCAN_FOR_POST`
  (return home with the ball still aboard) rather than waiting indefinitely
  or driving around blind.
- No ball found after a full rotation in `SCAN_FOR_BALL` → back to
  `AT_HOME` and wait for the next button press, rather than spinning
  forever.
- If the ball is lost from view mid-`CHASE_BALL`/`COLLECT` (rolled behind
  the net, picked up by a player), skip straight to `SCAN_FOR_POST` -
  same reasoning as the no-person case.

## 6. Why `SCAN_FOR_PERSON` sweeps fully but `SCAN_FOR_BALL`/`SCAN_FOR_POST` don't

There's normally only one ball in play and effectively any net post works
(both are legally "outside the doubles lines"), so those two scans can
stop as soon as they see *anything* plausible - fast, and "which one"
doesn't matter. "Nearest person" is different - it's the whole point of
that step, so it needs to compare candidates. Since the robot has no
odometry, "which detection came from where" is tracked simply: rotate at a
constant, calibrated turn rate, and record *elapsed time since the sweep
started* alongside each detection (elapsed time at a constant turn rate is
a reasonable proxy for heading, without needing IMU integration). After a
full sweep, rotate back for approximately the elapsed time of the best
(largest apparent bounding box = closest) detection, then hand off to
closed-loop visual servoing, which self-corrects for the approximation
once the person is back in view.

## 7. Software modules

```
robot/
  rover_serial.py       # pyserial JSON wrapper -> the Rover's ESP32
  scooper.py              # GPIO motor control for the TT gearbox (collect/release/off)
  button.py                 # debounced GPIO read for the manual trigger
  camera.py                   # onboard USB webcam capture
  ball_detector.py              # HSV optic-yellow threshold -> bearing/size servo signal
  rf_detr_ball_detector.py        # trained RF-DETR model via Roboflow Inference -> normalized bearing/size (§8)
  person_detector.py                # lightweight NN (person class) -> bearing/size per detection
  post_detector.py                    # HSV white-band threshold -> net post bearing/size
  controller.py                         # generic visual-servo steering (pixel- and normalized-input variants)
  point_state.py                          # rally state machine (§5)
  main.py                                   # main loop

shared/
  protocol.py              # states, GPIO pin map, HSV ranges, servo/scan tuning constants
```

## 8. Training and deploying a custom ball detector (RF-DETR)

### Why move beyond HSV
The HSV threshold detector (§2, `ball_detector.py`) works at close range but
proved unreliable in real testing: false positives on other yellow-ish
objects in frame (a Dyson air purifier, tree foliage), and a real risk of
misses at the far corner of a half-court, where the ball's apparent
diameter is only ~4-5px (see `MIN_CONTOUR_AREA_PX` in `shared/protocol.py`).
Rather than continuing to hand-tune HSV bounds and circularity heuristics,
the more robust fix is a small object detector trained specifically on
tennis balls under this robot's actual operating conditions.

### Building the training dataset
1. **Capture** (`capture_training_data.py`) - raw frames from the robot's
   own camera, indoors and outdoors, at a range of distances, to match real
   deployment conditions rather than a generic public tennis-ball dataset.
2. **Labeling** - two approaches were tried:
   - **Auto-labeling** (`prelabel_training_data.py`), using the existing
     HSV detector to propose boxes. Got the precision/recall tradeoff wrong
     both directions: loose thresholds produced ~49 false-positive boxes
     per image; thresholds tight enough to fix that also missed genuine
     distant balls.
   - **Manual click-labeling** (`click_label.py`) - clicking the ball's
     location by hand per image. Slower, but ground-truth-accurate, and
     what the final 126-image dataset actually used.
3. **Review tools** (`inspect_candidates.py`, `visualize_labels.py`) -
   sanity-check labeled boxes against the source images before upload,
   since a systematically wrong dataset trains a systematically wrong
   model.
4. **Upload** (`prepare_roboflow_upload.py`) - converts the labeled set
   into the folder/annotation format Roboflow's upload expects (YOLO-format
   labels + `data.yaml`).

### Roboflow: training and the Workflow
The labeled dataset (126 images, ~6100 boxes) was uploaded to a Roboflow
project and trained there as an **RF-DETR Small** model - a real-time
DETR-based detector, well suited to a single-class ("tennis ball") problem
on modest hardware. Training itself runs on Roboflow's infrastructure, not
the Jetson - the Jetson's role is inference only.

On top of the trained model, a Roboflow **Workflow**
(`robot-tennis-ball-targeting-...`) wraps the raw model output into exactly
what the robot's steering needs, computed server-side rather than in
`robot/`:
- `has_target` - whether any ball was detected in this frame
- `target.horizontal_error` - -1 (far left) .. +1 (far right), replacing
  raw pixel coordinates
- `target.area_ratio` - detected box area as a fraction of frame area,
  growing as the robot approaches (replaces a pixel-radius "close enough"
  measurement)
- `target.confidence`

This normalization is why `robot/rf_detr_ball_detector.py` returns a
different shape (`NormalizedBallTarget`) than the HSV detector's
pixel-based `BallDetection`, and why a dedicated `normalized_servo_drive()`
exists in `controller.py` alongside the original `visual_servo_drive()`.

### Running inference on the Jetson
The model is served locally via **Roboflow Inference**, Roboflow's own
Docker-based inference server (`inference server start`, listening on
`localhost:9001`) - not the native in-process `InferencePipeline`. Both
were tried; the Docker path won:
- The Docker container ships a Jetson-matched, CUDA-accelerated ONNX
  Runtime build. GPU engagement was confirmed via `tegrastats`
  (`GR3D_FREQ` spikes during inference) once
  `ONNXRUNTIME_EXECUTION_PROVIDERS='[CUDAExecutionProvider]'` was set at
  container start.
- The native `InferencePipeline` path, by contrast, pulls in a PyTorch
  build with no CUDA support for the Orin's compute capability (8.7) - it
  silently falls back to CPU regardless of environment variables, and
  measured meaningfully slower (~1.7fps vs ~3.3fps) as a result.

`robot/rf_detr_ball_detector.py` calls the running container over HTTP
(`InferenceHTTPClient.run_workflow()`) on-demand, only when the current
state (`SCAN_FOR_BALL`/`CHASE_BALL`/`COLLECT`) actually needs a fresh
detection - not continuously in the background.

**Measured performance**: ~5fps via the Docker/HTTP path as of the
2026-08-21 measurement (0.20s/call; an earlier measurement got ~3.3fps,
possibly a slower cached image - Roboflow's `:latest` tag isn't pinned, so
this can drift between sessions). Well under the ~15fps that would let it
run at the same rate as the rest of the control loop (`CONTROL_LOOP_HZ`),
but accepted as sufficient since `CHASE_BALL` targets a slow-moving/
stationary object rather than something needing tight real-time tracking
(see the widened `BALL_LOST_TARGET_TIMEOUT_S` in `shared/protocol.py`,
tuned specifically around this round-trip latency).

GPU engagement was re-verified decisively on 2026-08-21, since
`tegrastats` alone was ambiguous (`GR3D_FREQ` sat at 0% almost the entire
time, with only a rare brief spike) - directly loading the cached model
inside the container and checking `session.get_providers()` confirmed
`CUDAExecutionProvider` genuinely initializes and is the active provider,
not a silent fallback to CPU. The low `tegrastats` reading is because the
actual GPU compute portion of each request is a brief burst (confirmed via
a `GR3D_FREQ` spike to 98%) inside a much longer CPU-bound request - JPEG
encode of the 1920x1080 frame client-side, decode server-side, and
Workflow orchestration all happen on CPU and appear to dominate the
~0.20s round-trip, not the model's GPU compute time itself. This is why
the Jetson's GPU clock being locked at this board's stock ceiling (635MHz,
rather than the ~1020-1050MHz an official "Super Mode" firmware upgrade
would unlock) was correctly judged not worth pursuing: GPU clock speed
isn't the bottleneck here regardless.

**Resize experiment** (`test_resize_fps.py`, 2026-08-21): confirms the
overhead theory above - shrinking the frame before sending it cuts
round-trip time substantially, with confidence holding steady on the one
test frame used:

| Width | Round-trip | ~fps | Confidence |
|---|---|---|---|
| 1920px (full) | 0.181s | 5.5 | 0.765 |
| 960px | 0.103s | 9.7 | 0.762 |
| 640px | 0.087s | 11.5 | 0.777 |

960px roughly halves round-trip time for effectively no confidence cost
here, and 640px more than doubles fps versus full resolution. **Caveat**:
this only tested one frame, at whatever distance the ball happened to be
at the time - it doesn't confirm a small/distant ball (the far-corner
case that was the original reason the HSV detector stayed at full
resolution, see §3's camera notes and `MIN_CONTOUR_AREA_PX`) stays
detectable once downsized. **Decision: keeping full 1920x1080 resolution
for now** - ~5fps is already accepted as sufficient (see above), so this
is documented as a lever to pull later if a future need calls for more
fps, not something adopted today.

## 9. Open questions / next steps

- **Performance lever, not yet needed**: downsize the frame before
  sending to the RF-DETR detector (960px cuts round-trip roughly in half,
  640px more than doubles fps - see the resize experiment above) if a
  future requirement needs more than the current ~5fps. Requires
  validating detection still holds at the far corner of a half-court
  before adopting, since that's the case a smaller frame is most likely
  to hurt.
- Confirm the Rover's JSON protocol exposes IMU/odometry feedback (a
  status/query command) - if so, it could replace the elapsed-time heading
  proxy in §6 with something more accurate, for free, no new hardware.
- Net-post and white-band detection will need more real-world lighting/
  background tuning than the ball detector did - test against the actual
  court(s) early.
- Validate the 5V buck converter's peak current rating against the Jetson
  under real load before full-system power-on.
- Person-detector model choice: start with a small pretrained model (e.g.
  YOLOv8n) run via the `ultralytics` package - simplest path to a working
  detector; a TensorRT-optimized version is a later optimization if
  frame rate turns out too low.
- Tune the approach-stop distance for `RELEASE_TO_PERSON` for comfort/
  safety - stop far enough out that a person steps forward rather than the
  robot closing the last distance itself.

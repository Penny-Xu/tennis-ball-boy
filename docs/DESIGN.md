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
| Fetch the ball | the ball | HSV color threshold (optic yellow) |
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
- **Brain:** NVIDIA Jetson Orin Nano, JetPack 6.2.1, running at the 7W
  power mode (classical CV + a small object detector don't need the 15W
  headroom; revisit if profiling says otherwise).
- **Ball scooper:** MELIFE TT motor gearbox + rubber/foam rollers, driven
  by its own small motor driver board (not part of the Rover's own
  drivetrain), controlled from Jetson GPIO.
- **Manual trigger:** a physical push-button wired to a Jetson GPIO pin.
  Deliberately no networking involved in triggering a fetch.
- **Camera:** one USB webcam, mast-mounted for the best practical sightline
  while the robot is parked and rotating in place.
- **Power:** Ryobi 18V battery via a power-tool-battery adapter dock, Wago
  221 lever nuts for tool-free distribution, two buck converters
  (18V→12V for the Rover/scooper driver, 12V→5V for the Jetson). The 5V
  stage needs to be rated for the Jetson's *peak* current draw, not just
  its average, to avoid brownout resets under load.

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
  person_detector.py              # lightweight NN (person class) -> bearing/size per detection
  post_detector.py                  # HSV white-band threshold -> net post bearing/size
  controller.py                       # generic visual-servo steering, reused across all three targets
  point_state.py                        # rally state machine (§5)
  main.py                                 # main loop

shared/
  protocol.py              # states, GPIO pin map, HSV ranges, servo/scan tuning constants
```

## 8. Open questions / next steps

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

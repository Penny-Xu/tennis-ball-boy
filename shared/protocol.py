"""
Shared constants for the single-robot Jetson + Waveshare Rover design. See
docs/DESIGN.md for the full picture. Everything runs in one process on the
Jetson - this module exists just to keep tuning values in one place rather
than scattered across files.
"""

# --- Rally state machine states (see robot/point_state.py) -----------------

STATE_AT_HOME = "AT_HOME"
STATE_SCAN_FOR_BALL = "SCAN_FOR_BALL"
STATE_CHASE_BALL = "CHASE_BALL"
STATE_COLLECT = "COLLECT"
STATE_SCAN_FOR_PERSON = "SCAN_FOR_PERSON"
STATE_APPROACH_PERSON = "APPROACH_PERSON"
STATE_RELEASE_TO_PERSON = "RELEASE_TO_PERSON"
STATE_SCAN_FOR_POST = "SCAN_FOR_POST"
STATE_RETURN_TO_POST = "RETURN_TO_POST"
STATE_ARRIVED_HOME = "ARRIVED_HOME"

# --- Scooper modes -------------------------------------------------------

SCOOPER_COLLECT = "collect"
SCOOPER_RELEASE = "release"
SCOOPER_OFF = "off"

# --- Rover serial link ---------------------------------------------------

ROVER_SERIAL_PORT = "/dev/ttyUSB0"
ROVER_SERIAL_BAUD = 115200
MAX_WHEEL_SPEED_MPS = 0.5  # the Rover firmware's own documented range is -0.5..0.5

# --- GPIO pin map (BCM-style numbering on the Jetson 40-pin header) -------

BUTTON_PIN = 18
SCOOPER_MOTOR_PWM_PIN = 33
SCOOPER_MOTOR_DIR_PIN = 31
BUTTON_DEBOUNCE_S = 0.05

# --- HSV color thresholds -------------------------------------------------

# Optic-yellow tennis ball. This range is based on a clean sample taken
# directly from the ball's interior (sampling well inside the detected
# radius, avoiding background bleed at the edges) - observed HSV range was
# H:31-49, S:70-131, V:106-159, mean [37, 112, 143]. Widened somewhat
# beyond that observed range for lighting variation margin, especially on
# saturation/value where outdoor sun and shadow will likely go well beyond
# what one indoor sample point covers. Still a starting point - expect
# more tuning once tested outdoors, where lighting will differ a lot from
# this indoor sample.
BALL_HSV_LOWER = (25, 50, 40)
BALL_HSV_UPPER = (55, 200, 255)

# Net top band / court lines - both white: low saturation, high value.
# Tune the value (brightness) floor against actual lighting; shadows are
# the main failure mode for a plain white threshold like this.
WHITE_HSV_LOWER = (0, 0, 200)
WHITE_HSV_UPPER = (180, 40, 255)

# Lowered from a more conservative default because of the court's actual
# geometry: at the InnoMaker's 130deg FOV and 1920px width, a tennis ball
# (6.7cm) at the far corner of a half-court (~12-13m from a net-side robot)
# only covers roughly 4-5px of apparent diameter - a ~16px^2 contour area.
# A higher threshold would filter that out entirely before it even reaches
# the circularity check. This value is a starting point, not a validated
# one - real testing is what actually confirms whether a blob this small is
# usable at all, versus needing a narrower FOV lens instead (see
# docs/DESIGN.md). Expect real tuning here, in both directions: raise it if
# noise/false positives are the bigger problem in practice, not misses.
MIN_CONTOUR_AREA_PX = 8
MIN_CIRCULARITY = 0.6  # ball only - circularity doesn't apply to the post/band
# Note: circularity itself is inherently noisy at these tiny blob sizes (a
# handful of pixels barely constrains "how circular" something looks) -
# this is a residual limitation of detecting something this small at range,
# not fully solved by threshold tuning alone.

# --- Visual servo tuning (shared across ball/person/post targets) ---------

# Full native resolution of the InnoMaker 1080p camera - deliberately not
# downsampled, since downsampling was making the far-corner ball case
# (see MIN_CONTOUR_AREA_PX above) effectively undetectable (~1.5px instead
# of ~4-5px across).
FRAME_WIDTH_PX = 1920
FRAME_HEIGHT_PX = 1080
FRAME_CENTER_DEADBAND_PX = 60          # scaled 3x with frame width vs. the old 640px baseline
CLOSE_ENOUGH_PERSON_HEIGHT_PX = 675    # scaled 2.25x with frame height; stop at a comfortable distance, not bumper-close
CLOSE_ENOUGH_POST_WIDTH_PX = 180       # scaled 2.25x with frame height (post_detector reports band thickness, a height measurement, despite this constant's name)

# Ball-only, RF-DETR path: area_ratio (fraction of frame area the detected
# box covers) rather than a pixel radius - matches the value used during
# manual chase testing in test_rf_detr_chase.py. Retune once wheels-down.
CLOSE_ENOUGH_BALL_AREA_RATIO = 0.025

# COLLECT's actual creep-in target, deliberately much closer than
# CLOSE_ENOUGH_BALL_AREA_RATIO above (which only stops the coarse chase).
# Wheels-down testing on 2026-08-19 showed the robot stopping ~1 foot short
# of the ball: COLLECT was reusing CLOSE_ENOUGH_BALL_AREA_RATIO as its own
# target, which is already satisfied the instant COLLECT is entered, so its
# forward speed computed to zero immediately. This needs to be bigger
# ("closer") than the observed ~0.03-0.045 area_ratio at that 1-foot
# distance - starting guess, not calibrated against actual scooper reach.
COLLECT_TARGET_AREA_RATIO = 0.12

# --- Scan behavior ---------------------------------------------------------

SCAN_TURN_SPEED = 0.3          # constant rotation speed while scanning, -1..1
FULL_ROTATION_SWEEP_S = 12.0   # calibrate against the actual chassis - time for ~360 degrees
SCAN_GIVE_UP_S = FULL_ROTATION_SWEEP_S  # ball/post scans give up after one full sweep with nothing found

# --- Dwell timers -----------------------------------------------------

COLLECT_DWELL_S = 1.5          # continued fine-approach/scoop time once close, before declaring collected
RELEASE_DWELL_S = 1.5          # how long to run the scooper in reverse to eject the ball
LOST_TARGET_TIMEOUT_S = 1.0    # consecutive missed-detection time before giving up a chase/approach (person, still local YOLOv8n - fast per-frame)

# Ball chase only: the RF-DETR detector is a network round-trip to the
# Docker inference server (~0.3-0.6s/call measured, not a per-frame local
# model like person/post) - 1.0s would only tolerate 1-2 missed calls.
# Starting point, not validated - retune against real measured round-trips.
BALL_LOST_TARGET_TIMEOUT_S = 3.0

# --- Safety ------------------------------------------------------------

CONTROL_LOOP_HZ = 15

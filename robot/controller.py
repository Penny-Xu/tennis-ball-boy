"""
Steering. Every leg of this design (chase the ball, approach a person,
return to a net post) uses the same technique: no coordinates anywhere,
just "which way is the target off-center, and how big does it look."

Also provides the constant-rate rotation used while scanning for a target
(see docs/DESIGN.md §5-6) - not a target-seeking behavior, just a steady
spin the state machine samples a detector against each frame.
"""
from shared.protocol import FRAME_CENTER_DEADBAND_PX, SCAN_TURN_SPEED

TURN_GAIN = 1.5
NORMAL_FORWARD_GAIN = 1.0
# Raised from 0.4 - wheels-down testing on 2026-08-19 showed COLLECT's
# combined forward command (this gain, further scaled down by both the
# distance-progress and off-center factors below) landing around ~0.13,
# weaker than the ~0.3 command that a separate isolated test showed only
# clicks the motors without producing visible motion. Starting guess, not
# fully calibrated - watch that it doesn't now overshoot into the ball.
FINE_FORWARD_GAIN = 0.8
# Beyond this fraction of the half-frame-width off-center, stop driving
# forward and just turn in place rather than arcing wide.
FULL_TURN_OFFSET_FRACTION = 0.35


def _clamp(value: float, low: float = -1.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def visual_servo_drive(pixel_x: float, size_px: float, frame_width: int,
                        close_enough_size_px: float, fine: bool = False) -> tuple:
    """Steer to keep a detected target (ball, person, or post) centered,
    slowing down as its apparent size approaches close_enough_size_px."""
    offset = pixel_x - frame_width / 2.0
    if abs(offset) <= FRAME_CENTER_DEADBAND_PX:
        offset = 0.0
    normalized_offset = offset / (frame_width / 2.0)  # roughly -1..1
    turn = _clamp(TURN_GAIN * normalized_offset)

    if abs(normalized_offset) > FULL_TURN_OFFSET_FRACTION:
        forward = 0.0
    else:
        progress = min(1.0, size_px / close_enough_size_px)
        base_forward = FINE_FORWARD_GAIN if fine else NORMAL_FORWARD_GAIN
        forward = base_forward * max(0.0, 1.0 - progress)
        forward *= max(0.0, 1.0 - abs(normalized_offset) / FULL_TURN_OFFSET_FRACTION)

    # Negative turn (target left-of-center) should make the robot turn
    # left: right wheel faster, left wheel slower - confirmed against the
    # real Rover on 2026-08-19, the naive "left = forward - turn" version
    # turned the robot away from the target instead of toward it.
    left = _clamp(forward + turn)
    right = _clamp(forward - turn)
    return left, right


def scan_rotate_drive() -> tuple:
    """Constant-rate rotation in place, used while scanning for a target."""
    return -SCAN_TURN_SPEED, SCAN_TURN_SPEED


NORMALIZED_CENTER_DEADBAND = 0.03  # analogous to FRAME_CENTER_DEADBAND_PX, but in -1..1 units


def normalized_servo_drive(horizontal_error: float, area_ratio: float,
                            close_enough_area_ratio: float, fine: bool = False) -> tuple:
    """Same role as visual_servo_drive(), for a detector (e.g. the RF-DETR
    Workflow) that already reports pre-normalized values instead of raw
    pixels - horizontal_error in -1..1, area_ratio as a fraction of frame
    area that grows as the robot approaches."""
    if abs(horizontal_error) <= NORMALIZED_CENTER_DEADBAND:
        horizontal_error = 0.0
    turn = _clamp(TURN_GAIN * horizontal_error)

    if abs(horizontal_error) > FULL_TURN_OFFSET_FRACTION:
        forward = 0.0
    else:
        progress = min(1.0, area_ratio / close_enough_area_ratio)
        base_forward = FINE_FORWARD_GAIN if fine else NORMAL_FORWARD_GAIN
        forward = base_forward * max(0.0, 1.0 - progress)
        forward *= max(0.0, 1.0 - abs(horizontal_error) / FULL_TURN_OFFSET_FRACTION)

    # Negative turn (target left-of-center) should make the robot turn
    # left: right wheel faster, left wheel slower - confirmed against the
    # real Rover on 2026-08-19, the naive "left = forward - turn" version
    # turned the robot away from the target instead of toward it.
    left = _clamp(forward + turn)
    right = _clamp(forward - turn)
    return left, right

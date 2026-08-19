"""
Main loop. Run on the Jetson Orin Nano mounted on the Rover.

    python -m robot.main

Every state either (a) rotates in place scanning for a target, or (b)
visually servos toward one already found - see docs/DESIGN.md sections 5-6
for the full state table and the reasoning behind each behavior.
"""
import os
import time

from robot.button import Button
from robot.camera import open_camera
from robot.controller import normalized_servo_drive, scan_rotate_drive, visual_servo_drive
from robot.person_detector import detect_people
from robot.point_state import RallyStateMachine
from robot.post_detector import detect_post
from robot.rf_detr_ball_detector import detect_ball
from robot.rover_serial import RoverSerial
from robot.scooper import Scooper
from shared.protocol import (
    BALL_LOST_TARGET_TIMEOUT_S,
    CLOSE_ENOUGH_BALL_AREA_RATIO,
    CLOSE_ENOUGH_PERSON_HEIGHT_PX,
    CLOSE_ENOUGH_POST_WIDTH_PX,
    COLLECT_DWELL_S,
    COLLECT_TARGET_AREA_RATIO,
    CONTROL_LOOP_HZ,
    FRAME_WIDTH_PX,
    FULL_ROTATION_SWEEP_S,
    LOST_TARGET_TIMEOUT_S,
    RELEASE_DWELL_S,
    SCAN_GIVE_UP_S,
    SCOOPER_COLLECT,
    SCOOPER_OFF,
    SCOOPER_RELEASE,
    STATE_APPROACH_PERSON,
    STATE_ARRIVED_HOME,
    STATE_AT_HOME,
    STATE_CHASE_BALL,
    STATE_COLLECT,
    STATE_RELEASE_TO_PERSON,
    STATE_RETURN_TO_POST,
    STATE_SCAN_FOR_BALL,
    STATE_SCAN_FOR_PERSON,
    STATE_SCAN_FOR_POST,
)


class ScanTimer:
    """Tracks elapsed time since a scan/dwell phase began - reset whenever
    the state changes so each phase gets its own fresh budget."""

    def __init__(self):
        self.phase = None
        self.started_at = None

    def enter(self, phase: str) -> bool:
        """Returns True if this call caused a fresh transition into `phase`."""
        if phase != self.phase:
            self.phase = phase
            self.started_at = time.time()
            return True
        return False

    def elapsed(self) -> float:
        return 0.0 if self.started_at is None else time.time() - self.started_at


def main() -> None:
    rover = RoverSerial()
    scooper = Scooper()
    button = Button()
    cap = open_camera()
    sm = RallyStateMachine()
    timer = ScanTimer()

    # Bench-testing escape hatch for when the physical button isn't wired
    # yet: BALL_BOY_SKIP_BUTTON=1 starts straight into SCAN_FOR_BALL instead
    # of waiting at AT_HOME forever. Leave unset once the button is wired.
    if os.environ.get("BALL_BOY_SKIP_BUTTON") == "1":
        sm.button_pressed()

    # Accumulated (elapsed_time, PersonDetection) pairs during a person sweep.
    person_sweep_candidates = []
    reaim_target_time = None
    # Separate from `timer` - tracks "last time the current chase/approach
    # target was actually seen," independent of how long we've been in the
    # state overall.
    last_seen_at = time.time()

    loop_interval = 1.0 / CONTROL_LOOP_HZ

    try:
        while True:
            loop_start = time.time()
            ok, frame = cap.read()
            if not ok:
                continue

            just_entered = timer.enter(sm.state)
            if just_entered:
                print(f"-> {sm.state}")
            if just_entered and sm.state in (STATE_CHASE_BALL, STATE_APPROACH_PERSON):
                last_seen_at = time.time()

            if sm.state == STATE_AT_HOME:
                rover.stop()
                scooper.set_mode(SCOOPER_OFF)
                if button.was_pressed():
                    sm.button_pressed()

            elif sm.state == STATE_SCAN_FOR_BALL:
                ball = detect_ball(frame)
                if ball is not None:
                    print(f"   ball found: conf={ball.confidence:.2f} "
                          f"error={ball.horizontal_error:+.3f} area={ball.area_ratio:.4f}")
                    rover.stop()
                    sm.ball_found()
                elif timer.elapsed() > SCAN_GIVE_UP_S:
                    rover.stop()
                    sm.ball_scan_timed_out()
                else:
                    left, right = scan_rotate_drive()
                    rover.set_speeds(left, right)

            elif sm.state == STATE_CHASE_BALL:
                scooper.set_mode(SCOOPER_COLLECT)
                ball = detect_ball(frame)
                if ball is not None:
                    print(f"   chasing: conf={ball.confidence:.2f} "
                          f"error={ball.horizontal_error:+.3f} area={ball.area_ratio:.4f}")
                    last_seen_at = time.time()
                    if ball.area_ratio >= CLOSE_ENOUGH_BALL_AREA_RATIO:
                        sm.ball_close()
                    else:
                        left, right = normalized_servo_drive(
                            ball.horizontal_error, ball.area_ratio, CLOSE_ENOUGH_BALL_AREA_RATIO)
                        rover.set_speeds(left, right)
                        print(f"     -> drive left={left:.2f} right={right:.2f}")
                else:
                    print(f"   no ball this frame ({time.time() - last_seen_at:.1f}s since last seen)")
                    if time.time() - last_seen_at > BALL_LOST_TARGET_TIMEOUT_S:
                        rover.stop()
                        sm.ball_lost_during_chase()

            elif sm.state == STATE_COLLECT:
                scooper.set_mode(SCOOPER_COLLECT)
                ball = detect_ball(frame)
                if ball is not None:
                    print(f"   collecting: conf={ball.confidence:.2f} "
                          f"error={ball.horizontal_error:+.3f} area={ball.area_ratio:.4f}")
                    left, right = normalized_servo_drive(
                        ball.horizontal_error, ball.area_ratio, COLLECT_TARGET_AREA_RATIO, fine=True)
                    rover.set_speeds(left, right)
                    print(f"     -> drive left={left:.2f} right={right:.2f}")
                if timer.elapsed() > COLLECT_DWELL_S:
                    rover.stop()
                    sm.ball_collected()

            elif sm.state == STATE_SCAN_FOR_PERSON:
                if just_entered:
                    person_sweep_candidates = []
                for person in detect_people(frame):
                    person_sweep_candidates.append((timer.elapsed(), person))
                if timer.elapsed() > FULL_ROTATION_SWEEP_S:
                    rover.stop()
                    if person_sweep_candidates:
                        best_time, _ = max(person_sweep_candidates, key=lambda p: p[1].height_px)
                        reaim_target_time = best_time
                        sm.person_sweep_found_someone()
                    else:
                        sm.person_sweep_found_nobody()
                else:
                    left, right = scan_rotate_drive()
                    rover.set_speeds(left, right)

            elif sm.state == STATE_APPROACH_PERSON:
                # First, rotate back toward the recorded heading of the
                # closest sighting from the sweep (see docs/DESIGN.md §6),
                # then hand off to closed-loop visual servoing once
                # reacquired.
                if reaim_target_time is not None and timer.elapsed() < reaim_target_time:
                    left, right = scan_rotate_drive()
                    rover.set_speeds(-left, -right)  # rotate back, opposite direction from the sweep
                else:
                    people = detect_people(frame)
                    if people:
                        last_seen_at = time.time()
                        target = max(people, key=lambda p: p.height_px)
                        if target.height_px >= CLOSE_ENOUGH_PERSON_HEIGHT_PX:
                            rover.stop()
                            sm.person_close()
                        else:
                            left, right = visual_servo_drive(
                                target.pixel_xy[0], target.height_px, FRAME_WIDTH_PX,
                                CLOSE_ENOUGH_PERSON_HEIGHT_PX)
                            rover.set_speeds(left, right)
                    elif time.time() - last_seen_at > LOST_TARGET_TIMEOUT_S:
                        rover.stop()
                        sm.ball_lost_during_chase()  # no one in view - treat like a lost chase, head home

            elif sm.state == STATE_RELEASE_TO_PERSON:
                rover.stop()
                scooper.set_mode(SCOOPER_RELEASE)
                if timer.elapsed() > RELEASE_DWELL_S:
                    scooper.set_mode(SCOOPER_OFF)
                    sm.ball_released()

            elif sm.state == STATE_SCAN_FOR_POST:
                post = detect_post(frame)
                if post is not None:
                    rover.stop()
                    sm.post_found()
                else:
                    left, right = scan_rotate_drive()
                    rover.set_speeds(left, right)
                    # No give-up timeout here by design - there's nowhere
                    # better to fall back to than "keep looking for home."

            elif sm.state == STATE_RETURN_TO_POST:
                post = detect_post(frame)
                if post is not None:
                    if post.size_px >= CLOSE_ENOUGH_POST_WIDTH_PX:
                        rover.stop()
                        sm.arrived_at_post()
                    else:
                        left, right = visual_servo_drive(
                            post.pixel_xy[0], post.size_px, FRAME_WIDTH_PX, CLOSE_ENOUGH_POST_WIDTH_PX)
                        rover.set_speeds(left, right)
                else:
                    rover.stop()

            elif sm.state == STATE_ARRIVED_HOME:
                rover.stop()
                sm.settled()

            elapsed = time.time() - loop_start
            time.sleep(max(0.0, loop_interval - elapsed))
    except KeyboardInterrupt:
        pass
    finally:
        rover.close()
        scooper.stop()
        button.close()
        cap.release()


if __name__ == "__main__":
    main()

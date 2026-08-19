"""
Rally state machine. See docs/DESIGN.md section 5 for the full state table
and the edge-case reasoning in section 6.

This class only tracks *state* - main.py drives the actual scanning/
steering behavior for each state and calls these transition methods once a
condition is met (target found, close enough, sweep timed out, etc.).
"""
from dataclasses import dataclass

from shared.protocol import (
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


@dataclass
class RallyStateMachine:
    state: str = STATE_AT_HOME

    def button_pressed(self) -> None:
        if self.state == STATE_AT_HOME:
            self.state = STATE_SCAN_FOR_BALL

    def ball_found(self) -> None:
        if self.state == STATE_SCAN_FOR_BALL:
            self.state = STATE_CHASE_BALL

    def ball_scan_timed_out(self) -> None:
        """No ball found after a full rotation - give up and wait for the
        next button press rather than spinning forever."""
        if self.state == STATE_SCAN_FOR_BALL:
            self.state = STATE_AT_HOME

    def ball_close(self) -> None:
        if self.state == STATE_CHASE_BALL:
            self.state = STATE_COLLECT

    def ball_collected(self) -> None:
        if self.state == STATE_COLLECT:
            self.state = STATE_SCAN_FOR_PERSON

    def ball_lost_during_chase(self) -> None:
        """Ball disappeared mid-chase (behind the net, picked up, etc.) -
        head home with nothing to deliver rather than chase blindly."""
        if self.state in (STATE_CHASE_BALL, STATE_COLLECT):
            self.state = STATE_SCAN_FOR_POST

    def person_sweep_found_someone(self) -> None:
        if self.state == STATE_SCAN_FOR_PERSON:
            self.state = STATE_APPROACH_PERSON

    def person_sweep_found_nobody(self) -> None:
        """Edge case: nobody found after a full sweep - return home with
        the ball still aboard rather than waiting indefinitely."""
        if self.state == STATE_SCAN_FOR_PERSON:
            self.state = STATE_SCAN_FOR_POST

    def person_close(self) -> None:
        if self.state == STATE_APPROACH_PERSON:
            self.state = STATE_RELEASE_TO_PERSON

    def ball_released(self) -> None:
        if self.state == STATE_RELEASE_TO_PERSON:
            self.state = STATE_SCAN_FOR_POST

    def post_found(self) -> None:
        if self.state == STATE_SCAN_FOR_POST:
            self.state = STATE_RETURN_TO_POST

    def arrived_at_post(self) -> None:
        if self.state == STATE_RETURN_TO_POST:
            self.state = STATE_ARRIVED_HOME

    def settled(self) -> None:
        if self.state == STATE_ARRIVED_HOME:
            self.state = STATE_AT_HOME

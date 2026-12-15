import io

P = "garagebridge/door_controller.py"
t = io.open(P, encoding="utf-8").read()


def swap(old, new):
    global t
    assert t.count(old) == 1, old[:70]
    t = t.replace(old, new, 1)


# The two holds were one field, and they are not the same thing.
swap(
    """        self._hold_until = 0.0""",
    """        self._hold_until = 0.0
        # The machine's pause, kept APART from the hold above.
        #
        # They were one field and it cost the owner the one press that
        # must always work. The hold above is a HUMAN pause - a beat to
        # notice the door did something unexpected - and it applies to
        # everything, deliberately. This one is only about not sending
        # a trigger the opener would eat, and it has no business
        # refusing a stop. See press.
        self._spacing_until = 0.0""",
)

swap(
    """            if now < self._hold_until:
                self._log.info("press held: %.1fs left", self._hold_until - now)
                return PressOutcome(
                    PressResult.HELD,
                    self.status,
                    self._held_interruption,
                    seconds_remaining=self._hold_until - now,
                )""",
    """            if now < self._hold_until:
                self._log.info("press held: %.1fs left", self._hold_until - now)
                return PressOutcome(
                    PressResult.HELD,
                    self.status,
                    self._held_interruption,
                    seconds_remaining=self._hold_until - now,
                )

            # The spacing, which NEVER refuses a stop.
            #
            # It exists so the bridge does not send a trigger the opener
            # would ignore and then believe it landed. That is worth
            # having for a press which STARTS the door: a lost one leaves
            # the bridge describing a travel that never happened.
            #
            # It is not worth having for a press which STOPS one. A door
            # you cannot halt is worse than a label that is briefly
            # wrong, and the owner reports stopping and reversing this
            # door immediately from the wall button. Refusing that press
            # for a second and a half, with a greyed button, is the
            # bridge inventing a restriction the hardware does not have.
            #
            # The number itself rests on less than it looks: the
            # incident behind it - "pressed again a second later and the
            # opener ate it" - was later attributed to the MSG100
            # dropping a repeated command, not to the logic board. See
            # DEFAULT_PULSE_SPACING_SECONDS.
            if now < self._spacing_until:
                if self._next_press().action is NextAction.STOP:
                    self._log.info("spacing ignored - a stop is never refused")
                else:
                    left = self._spacing_until - now
                    self._log.info("press spaced: %.1fs left", left)
                    return PressOutcome(
                        PressResult.HELD,
                        self.status,
                        self._held_interruption,
                        seconds_remaining=left,
                    )""",
)

swap(
    """            self._hold_until = 0.0
            self._held_interruption = None""",
    """            self._hold_until = 0.0
            self._spacing_until = 0.0
            self._held_interruption = None""",
)

swap(
    """            self._hold_until = now + settle""",
    """            self._spacing_until = now + settle""",
)

io.open(P, "w", encoding="utf-8", newline="\n").write(t)
print("spacing separated from the hold")

"""A whole garage door with nothing on the end of the wire.

Its family, and why it is shaped this way, is in garagebridge.simulated.
"""

from __future__ import annotations

import logging
from .simulated_door_device import SimulatedDoorDevice
from ..device import Clock
from ..door_controller import DoorController


class SimulatedDoor(DoorController):
    """A whole garage door with nothing on the end of the wire.

    A device in its own right, not a mode. That distinction is the point
    of the class: simulation used to be a FLAG on a door, so the only way
    to get a fake was to tell the real door it was one - and a config that
    can say "the garage is pretend" is a config that will eventually say
    it by accident, with the opener still wired up. Now a simulated door
    is a separate entry with its own id, and the real door's entry only
    ever describes the real door.

    Which also makes several of them ordinary. A bridge can offer three
    simulated doors, in different states, beside the live one: enough to
    exercise a client's tiles, its ordering and its per-device state
    without anything in the garage moving.

    **A DoorController, deliberately.** Everything about how a press
    behaves - the inference, the interruption, the hold, the travel
    estimate - is identical here and MUST be, because exercising that
    exact path is the entire reason a simulator exists. The only thing
    that differs is what the wire is attached to, so this supplies its own
    device and changes nothing else. A simulated door that behaved like a
    simplified door would be a test of something nobody ships.

    One speed. The simulator travels at `open_seconds` in both
    directions; a real door is slightly quicker to close, and modelling
    that would be a fiction with no sensor to check it against. Closing
    is judged by the reed switch here exactly as it is on the real thing.
    """

    def __init__(
        self,
        clock: Clock,
        identifier: str = "simulated",
        name: str = "Simulated door",
        open_seconds: float = 12.0,
        close_seconds: float = 11.0,
        close_grace_seconds: float = 5.0,
        starts_open: bool = False,
        logger: logging.Logger | None = None,
    ) -> None:
        super().__init__(
            device=SimulatedDoorDevice(
                clock=clock,
                travel_seconds=open_seconds,
                starts_open=starts_open,
                # A DRY CONTACT, which is the hardware being built - not
                # the module being removed.
                #
                # The default is False because SimulatedDoorDevice is
                # also the fake MSG100 the Meross tests need, and a fake
                # that could do what that module cannot would let a test
                # pass over the fault that put a door on the floor. But
                # the door an owner can ADD, and the one a client
                # actually drives, should behave like the thing it will
                # become: a photorelay across the opener's own button
                # terminals, which stops a travelling door and reverses
                # it immediately.
                #
                # Everything that follows from it is already here and
                # already tested - StopsAMovingDoor, the STOPPED
                # position, the direction surviving a stop, the
                # reversal off it. None of it was deleted when the
                # Meross turned out not to support it; it was gated
                # behind this flag.
                pulses=True,
            ),
            clock=clock,
            identifier=identifier,
            name=name,
            open_seconds=open_seconds,
            close_seconds=close_seconds,
            close_grace_seconds=close_grace_seconds,
            logger=logger,
        )

    async def report(self) -> dict:
        """The same answer a real door gives, plus the one thing it isn't.

        A fake that is indistinguishable from the real door, offered to a
        client over the same API, is how somebody presses a tile in a car
        park, sees "Opening...", and concludes the garage is broken. So it
        says what it is, and the client may draw that however it likes.

        The real door says nothing: absent means real. One place writes
        this key, which is here - a door that could be told from outside
        whether it was simulated would be a door that could be told
        wrongly.
        """
        return {**await super().report(), "simulated": True}

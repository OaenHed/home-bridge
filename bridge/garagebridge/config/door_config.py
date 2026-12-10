"""One door, as config.toml describes it.

Its family, and why it is shaped this way, is in garagebridge.config.
"""

from __future__ import annotations

from dataclasses import dataclass
from .config_error import ConfigError
from .meross_config import MerossConfig
from .simulated_config import SimulatedConfig


@dataclass(frozen=True)
class DoorConfig:
    """One door. There can be any number of these.

    A double garage with two openers is the ordinary case rather than the
    exotic one - a single opener across a double-wide bay is the oddity.
    Nothing here is shared between doors: two openers on one wall can have
    genuinely different travel times, and one can be simulated while the
    other is real, which is how a new door gets tested beside a live one.

    Exactly one opener section, and it says which kind: [door.meross] for
    the real thing, [door.simulated] for one with nothing attached. Not a
    default and not a flag - an absent section is refused, because a
    missing or mistyped [door.meross] that fell back to a simulation
    would leave somebody pressing a tile at a door that never moves.
    """

    # Stable, and the key everything else references - routes, the
    # activity log, whatever a client files against it. Renaming the door
    # changes `name`, never this.
    identifier: str
    name: str
    # Measured with a stopwatch on the real door, average of three:
    # 12.5s to open, 11.0s to close. Deliberately NOT taken from the
    # Meross app, whose dropdown only offers multiples of five and so
    # cannot express either number.
    #
    # open_seconds is the one that matters. Nothing corrects it - there is
    # no sensor at the top - and it decides when `opening` becomes `open`,
    # and therefore whether the next press stops the door or closes it.
    # It leans LOW on purpose: guessing short means a press stops a door
    # that is still moving (harmless), guessing long means a press meant
    # to stop it closes it instead (not harmless).
    open_seconds: float = 12.0
    # Only ever used to decide a close is overdue. The reed switch reports
    # the actual arrival, so this does not need to be precise.
    close_seconds: float = 11.0
    close_grace_seconds: float = 5.0
    # Exactly one of these. Which one is present is what kind of opener
    # this door has; there is no third state and no default.
    meross: MerossConfig | None = None
    simulated: SimulatedConfig | None = None
    # Anything true of this entry that somebody should hear about but
    # which is not bad enough to refuse - a setting that is no longer
    # read, say. Carried as data rather than logged from the loader,
    # because this file is a value and the caller decides where its
    # complaints are shown: the journal on startup, stdout for
    # check-config.
    notices: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.identifier:
            raise ConfigError("every door needs an id")
        openers = [
            name
            for name, section in (
                ("[door.meross]", self.meross),
                ("[door.simulated]", self.simulated),
            )
            if section is not None
        ]
        if not openers:
            raise ConfigError(
                f"door {self.identifier!r} has no opener: give it a "
                "[door.meross] section, or a [door.simulated] one for a "
                "door with no hardware"
            )
        if len(openers) > 1:
            # Honouring one and ignoring the other would mean a door
            # whose behaviour depends on which section this file happens
            # to check first.
            raise ConfigError(
                f"door {self.identifier!r} names two openers "
                f"({' and '.join(openers)}) - a door has one"
            )

    @property
    def opener_summary(self) -> str:
        """What this door is wired to, safe to print.

        Deliberately never the device key. This goes on a terminal during
        a deploy and into whatever scrolls back from it, and the key is
        the one credential the Meross cloud account has.
        """
        if self.meross is not None:
            return f"meross {self.meross.host} channel {self.meross.channel}"
        return "simulated"

"""One simulated door, as config.toml describes it.

Its family, and why it is shaped this way, is in garagebridge.config.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SimulatedConfig:
    """A door with no hardware behind it.

    Its own kind of opener rather than a flag on a real one. `simulate =
    true` used to be a property OF a door, which meant the only way to
    get a fake was to tell the real door it was pretend - and the real
    door's entry, opener and all, stayed exactly where it was. One stray
    line and the garage was a simulation with the relay still wired up.

    A simulated door is now a separate [[door]] with its own id, and the
    real door's entry only ever describes the real door.
    """

    # Which state it is found in. A bridge offering several simulated
    # doors can show a client an open tile and a closed one at once,
    # which is the point of being able to say this at all.
    starts_open: bool = False

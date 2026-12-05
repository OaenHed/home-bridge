"""Every kind of device this bridge can be told to control.

A driver is the pairing of two things that must never be apart: the code
that talks to a particular product, and the list of what that product needs
to be told. They live together - in `meross/driver.py`, in `simulated.py` -
so that adding a second opener brand means writing one class, registering
it, and touching nothing else. No branch in the API, no case in the page, no
field list anywhere but in the driver.

**The dropdowns are projections of this list, not tables of their own.** The
page asks for a device type, then a manufacturer, then a model; all three
answers are derived by grouping the registered drivers. Nothing anywhere
holds a hand-written list of manufacturers, so a list cannot go stale and
cannot offer something with nothing behind it. There is exactly one device
type today - a garage door - and the page will say so, because that is the
truth. A dropdown offering washing machines leads somebody to a dead end.

**Fields are cumulative and the driver declares only its own.** See
fields.py: the chain runs identity -> family -> product, with room for any
number of levels between. A driver that wanted to share credential fields
with a sibling product would put them in a level between the family and
itself, and nothing above or below would notice.

**Registered explicitly, in the composition root.** `DeviceTypes` is handed
its drivers by service.py rather than discovering them by import side
effect. A registry that fills itself when a module happens to be imported
cannot be read to find out what is in it, and cannot be given a different
set by a test.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field, replace

from .declared import DeviceSpec
from .fields import FieldSet
from .iot import IoTDevice


class UnknownModel(Exception):
    """Nothing registered answers to that model key."""


class UnknownFetch(Exception):
    """That driver offers no such fetch."""


class FetchFailed(Exception):
    """The fetch ran and could not get the value.

    Its message is shown to whoever pressed the button, so it must say
    something they can act on and must never carry what they typed - a
    credential in an error ends up in a journal.
    """


@dataclass(frozen=True)
class Found:
    """One candidate a driver turned up on the network.

    **Always a list, never a single answer, and that is a framework rule
    rather than each driver's choice.** Plenty of houses have two garage
    doors; almost nobody with one security camera has only one. A probe
    that returned "the device" would be right in the easy case and
    silently wrong in the common one - it would pick, and the owner would
    never learn there had been a choice.

    So a driver returns everything it saw, the page shows all of it even
    when there is one, and the owner picks. That also answers the harder
    case: when two were expected and only the wrong one appears, the
    missing one is visible by its absence from a list somebody is looking
    at, instead of being hidden behind an automatic choice.

    `label` and `detail` are what makes that possible, so they have to
    distinguish two of the same product in one house - an address and a
    serial, not just "Garage opener".
    """

    # Stable and unique to this unit, in whatever terms the family uses -
    # a uuid, a serial. The framework matches it against what is already
    # declared to set `already`; it is never shown on its own.
    identity: str
    # One line naming it, and one saying which one it is.
    label: str
    detail: str = ""
    # What picking this would put in the form. Only the fields the probe
    # could actually establish: a device that answers without proving
    # what it is fills in less than one that proves it.
    values: dict = field(default_factory=dict)
    # Whether this is confirmed to be the thing being added. False for
    # something that answered but could not be identified further - shown
    # anyway, because "something is there and I cannot tell what" is a
    # fact worth having when the device you wanted is missing.
    confirmed: bool = True
    # Set by the FRAMEWORK, never by a driver. See DeviceTypes.probe.
    already: bool = False

    def as_json(self) -> dict:
        return {
            "identity": self.identity,
            "label": self.label,
            "detail": self.detail,
            "values": dict(self.values),
            "confirmed": self.confirmed,
            "already": self.already,
        }


class DeviceDriver(abc.ABC):
    """One product this bridge knows how to drive."""

    @property
    @abc.abstractmethod
    def model_key(self) -> str:
        """Stable identifier, saved against every device it builds.

        Appears in the declared-device file, so it must survive a rename
        of the class and a change to the display name. Namespaced by
        convention - "meross.msg100" - because the model number alone
        belongs to whoever made it and two makers will eventually collide.
        """

    @property
    @abc.abstractmethod
    def family(self) -> str:
        """Which kind of thing this drives - the `kind` its devices report.

        The same string a built device answers with, so a catalogue
        lookup for a door and a dropdown entry for a door cannot disagree.
        """

    @property
    @abc.abstractmethod
    def family_label(self) -> str:
        """What a person calls that kind. "Garage Door", not "door"."""

    @property
    @abc.abstractmethod
    def manufacturer(self) -> str:
        """Who made it, as a person would say it. Grouping only.

        It decides nothing. It exists because "Meross MSG100" is how
        somebody standing in a garage with the box in their hand knows
        which entry is theirs.
        """

    @property
    @abc.abstractmethod
    def model(self) -> str:
        """The product name, as printed on the thing. "MSG100"."""

    @property
    @abc.abstractmethod
    def fields(self) -> FieldSet:
        """Everything a device of this model must be told, whole chain."""

    @property
    def probeable(self) -> bool:
        """Whether this model can be searched for at all.

        False by default, and the default is the honest one: most things
        cannot be found by looking. A driver that can search says so, and
        a driver that cannot gets a page that stops offering a Find
        button it would be unable to answer - rather than one that
        offers it, searches, finds nothing, and leaves somebody deciding
        whether their device is broken.

        "Found nothing" and "cannot look" are different answers and must
        not be shown as the same one.
        """
        return False

    @property
    def probe_advice(self) -> str:
        """What to tell somebody when there is nothing to search with.

        Shown in place of the search, so it has to say where the answers
        actually come from. The default sends them to whoever made the
        thing, which is the only general answer; a driver whose values
        come from somewhere else - or that has no hardware at all -
        overrides it.
        """
        return (
            f"This bridge cannot search for a {self.manufacturer} "
            f"{self.model}. Its settings have to come from the "
            "manufacturer's own app or documentation."
        )

    @property
    def nothing_found_hint(self) -> str:
        """The one thing worth saying when a search comes back empty.

        A driver's to give, because why a search finds nothing depends
        on how it looks: a LAN protocol fails when the two machines are
        on different networks, a cloud one when an account is wrong.

        Shown only in that case - it is the answer to something that
        just happened, not a line parked above the form. Empty is a
        perfectly good value.
        """
        return ""

    async def probe(self, values: dict) -> list[Found]:
        """Everything of this model the bridge can see, right now.

        What fills the Add dialog. Called before any device exists, which
        is why it is on the DRIVER and not on IoTDevice - there is nothing
        to ask yet. (IoTDevice.probe is the other question entirely: an
        existing device asking whether its own hardware is still there.)

        `values` is whatever the owner has typed so far, which may be
        nothing. A driver that can find more with a credential in hand
        should use it and say more; one that finds nothing without it
        should return an empty list rather than an error.

        The default is empty: a driver that cannot look is not broken,
        and a simulator has nothing to look for. The page shows "none
        found", which is the truth.

        Never raises. A network that will not answer is an empty list and
        a quiet log - this runs while somebody is waiting at a form.
        """
        return []

    async def fetch(self, action: str, values: dict) -> dict:
        """Go and GET a value the owner would otherwise have to find.

        Declared by a field (see FieldFetch) and run here. Returns the
        values to fill in - a dict, not a single string, because one
        login can reasonably yield several answers.

        `values` carries whatever the fetch's own inputs collected. They
        are a means to an end: a cloud password is not a device setting,
        and nothing here stores, logs or returns one.

        Never called unless a field declared it, so the default is an
        error rather than a shrug - reaching it means a page asked for a
        fetch this driver never offered.
        """
        raise UnknownFetch(action)

    @property
    def editable(self) -> tuple:
        """The fields a device can be asked to change its mind about.

        Everything that is neither established by a search nor a secret:
        what it is called, how long it takes to move. Those are the
        things an owner revises - a door gets slower, a name turns out
        to be ambiguous once there are two of them.

        What is left out is left out for a reason. An address or a
        serial is what the device SAID, and hand-editing it would be
        inventing hardware; a secret is write-only, so offering it for
        editing would mean showing it first.

        Derived rather than declared, so a driver that adds a field gets
        the right answer without being asked a second question about it.
        """
        return tuple(
            field for field in self.fields.fields
            if not field.discovered and not field.secret
        )

    def identity_of(self, values: dict) -> str:
        """What makes a saved device THAT unit rather than another.

        The framework matches this against what a probe found, to mark
        the ones already connected. Returning "" means "cannot tell",
        and nothing is ever marked - which is the safe way round: a
        wrongly matched device would be hidden from a list somebody is
        using to find it.
        """
        return ""

    @abc.abstractmethod
    def build(self, spec: DeviceSpec) -> IoTDevice:
        """The live device, from values its own fields already accepted.

        Dependencies that are not the owner's business - a clock, a
        logger, an http client - belong to the driver and are given to it
        when it is constructed. This takes nothing but what was declared.
        """

    def as_json(self) -> dict:
        """What the page needs to offer this model and then ask for it."""
        return {
            "model": self.model_key,
            "family": self.family,
            "familyLabel": self.family_label,
            "manufacturer": self.manufacturer,
            "modelLabel": self.model,
            "fields": self.fields.as_json(),
        }


class DeviceTypes:
    """The registered drivers, and the three questions a page asks them.

    Order is kept as given. It is the order the dropdowns offer, and the
    composition root is entitled to decide that a real opener should be
    listed above a simulator.
    """

    def __init__(self, drivers: list[DeviceDriver]) -> None:
        self._drivers = list(drivers)
        self._by_key = {driver.model_key: driver for driver in self._drivers}
        if len(self._by_key) != len(self._drivers):
            # Two drivers claiming one key would make a saved device
            # ambiguous, and which one won would depend on import order.
            raise ValueError("two drivers share a model key")

    def __len__(self) -> int:
        return len(self._drivers)

    @property
    def drivers(self) -> tuple[DeviceDriver, ...]:
        return tuple(self._drivers)

    def driver_for(self, model_key: str) -> DeviceDriver:
        try:
            return self._by_key[model_key]
        except KeyError:
            raise UnknownModel(model_key) from None

    def build(self, spec: DeviceSpec) -> IoTDevice:
        """The device a saved declaration describes.

        Raises UnknownModel if the file names a driver this build does
        not have - which happens when a device is declared, the bridge is
        downgraded, and the file is newer than the code. Saying so beats
        starting without the door and leaving somebody to find out by
        pressing it.
        """
        return self.driver_for(spec.model).build(spec)

    def known_values(self, model_key: str, declared) -> dict:
        """What this bridge already knows that a new device of this model
        would need told - taken from one it is already driving.

        An account key is the case this exists for: it belongs to the
        account, not the opener, so the second door in a house needs the
        same string as the first. Asking for it again - or worse,
        fetching it again with a cloud password - is work nobody should
        have to do twice.

        Only fields marked `needed_to_probe` are offered, and the VALUES
        NEVER LEAVE THE BRIDGE. The page is told which fields are known,
        presses a button, and this fills them in on the way through; a
        saved secret is not handed back to a browser so it can hand it
        straight back.

        The most recently declared device wins. If two are on different
        accounts, the newer one is the better guess at what the next one
        will use, and the search says plainly when a device does not
        accept it.
        """
        try:
            driver = self.driver_for(model_key)
        except UnknownModel:
            return {}

        wanted = [f.name for f in driver.fields.fields if f.needed_to_probe]
        for spec in reversed(declared.devices):
            if spec.model != model_key:
                continue
            found = {
                name: spec.values[name]
                for name in wanted
                if str(spec.values.get(name, "") or "").strip()
            }
            if found:
                return found
        return {}

    async def probe(self, model_key: str, values: dict, declared) -> list[Found]:
        """What that model can see, with the ones already ours marked.

        The marking is done HERE rather than by each driver, which is the
        whole reason this method exists instead of the page calling a
        driver directly. A driver knows how to find its own products; it
        has no business knowing what this bridge has already been told
        about, and every driver solving that again would be four copies
        of one rule, three of them eventually wrong.

        Nothing is filtered out. A device already connected stays in the
        list wearing a flag, because a list that silently omitted it
        would look - to somebody hunting for a door that is missing -
        exactly like a device that failed to answer.
        """
        driver = self.driver_for(model_key)
        found = await driver.probe(values)

        mine = {
            driver.identity_of(spec.values)
            for spec in declared.devices
            if spec.model == model_key
        }
        mine.discard("")
        return [
            replace(entry, already=entry.identity in mine) if entry.identity else entry
            for entry in found
        ]

    def as_json(self) -> dict:
        """The whole offer, grouped the way the dialog cascades.

        One request, because the three dropdowns are three views of one
        answer and fetching them separately would let them disagree
        mid-selection. The page filters what it already holds.
        """
        families: list[dict] = []
        for driver in self._drivers:
            family = next(
                (entry for entry in families if entry["family"] == driver.family),
                None,
            )
            if family is None:
                family = {
                    "family": driver.family,
                    "label": driver.family_label,
                    "manufacturers": [],
                }
                families.append(family)
            makers = family["manufacturers"]
            maker = next(
                (entry for entry in makers if entry["name"] == driver.manufacturer),
                None,
            )
            if maker is None:
                maker = {"name": driver.manufacturer, "models": []}
                makers.append(maker)
            offer = {
                "model": driver.model_key,
                "label": driver.model,
                "probeable": driver.probeable,
                "fields": driver.fields.as_json(),
            }
            if not driver.probeable:
                # Only when there is nothing to search for. A page that
                # always carried the advice would be telling people to go
                # and look things up beside a button that finds them.
                offer["advice"] = driver.probe_advice
            maker["models"].append(offer)
        return {"types": families}

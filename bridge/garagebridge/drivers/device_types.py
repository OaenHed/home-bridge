"""Every model the bridge can be asked to add.

Its family, and why it is shaped this way, is in garagebridge.drivers.
"""

from __future__ import annotations

from dataclasses import replace
from .device_driver import DeviceDriver
from .found import Found
from .unknown_model import UnknownModel
from ..declared import DeviceSpec
from ..iot import IoTDevice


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

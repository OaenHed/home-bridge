"""A DoorDevice backed by a real MSG100 on the local network.

Two things here exist because of an incident rather than a design, and both
should be left alone:

*Short timeouts.* The default used to be ten seconds for everything. On a
LAN that is not patience, it is a socket held open on the device for ten
seconds. These are ESP-class chips with a handful of sockets in total.

*A cool-off after failures.* With the bridge polling and every attempt
hanging until timeout, the device ran out of sockets, stopped being able
to hold its own cloud connection, and went offline - LED red, gone from the
Meross app. It had been up for three hours before we started talking to it.
Stopping the bridge brought it back on its own, without a power cycle,
which is what identified the cause. Retrying an unresponsive device without
pause does not reach it sooner; it keeps it down.
"""

from __future__ import annotations

import json
import logging
import time

import httpx

from ..device import DeviceUnreachable, DoorDevice, SensorReading
from ..iot import ProbeResult
from ..doorstate import DoorPosition
from .discovery import HostAddress
from .protocol import (
    NAMESPACE_GARAGE_STATE,
    NAMESPACE_SYSTEM_ALL,
    MerossEnvelope,
    MerossProtocolError,
    describe_digest,
    read_garage_channel,
)


# First failure pauses briefly; a device that is properly out stops being
# contacted every few seconds within a minute or so.
BACKOFF_BASE = 5.0

# How long the module is assumed to still be acting on what it was last
# told, during which repeating it does nothing.
#
# The door's own travel time, handed in per device, because that is the
# thing being timed. This default is only for a device built without
# one; the driver passes the configured figure.
DEFAULT_TRANSIT_SECONDS = 20.0
BACKOFF_CEILING = 300.0

# Said whenever nothing answers. One spelling, in one place, because it
# is the first thing to check and the last thing people think of.
SAME_NETWORK = "Ensure that it's on the same network as this device."


class MerossLanDoorDevice(DoorDevice):
    def __init__(
        self,
        address: HostAddress,
        device_key: str,
        device_uuid: str,
        channel: int = 1,
        timeout_seconds: float = 4.0,
        transit_seconds: float = DEFAULT_TRANSIT_SECONDS,
        client: httpx.AsyncClient | None = None,
        logger: logging.Logger | None = None,
        monotonic=time.monotonic,
    ) -> None:
        self._address = address
        self._envelope = MerossEnvelope(key=device_key)
        self._uuid = device_uuid
        self._channel = channel
        self._timeout = timeout_seconds
        self._transit_seconds = transit_seconds
        # What we last told the module, and when. See request().
        self._last_sent: DoorPosition | None = None
        self._last_sent_at = 0.0
        self._client = client
        self._owns_client = client is None
        self._log = logger or logging.getLogger(__name__)
        self._monotonic = monotonic
        self._failures = 0
        self._quiet_until = 0.0

    async def _ensure_client(self) -> httpx.AsyncClient:
        if self._client is None:
            # Split rather than one blanket value: connecting to something
            # on the same LAN either happens at once or is not going to.
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(
                    connect=2.0,
                    read=self._timeout,
                    write=self._timeout,
                    pool=2.0,
                )
            )
        return self._client

    # -- not making it worse ----------------------------------------------

    def _resting(self) -> float:
        """Seconds left of the cool-off, or 0 if we may try again."""
        return max(0.0, self._quiet_until - self._monotonic())

    def _note_failure(self) -> None:
        self._failures += 1
        wait = min(BACKOFF_CEILING, BACKOFF_BASE * (2 ** (self._failures - 1)))
        self._quiet_until = self._monotonic() + wait
        self._log.debug("backing off %.0fs after %d failures", wait, self._failures)

    def _note_success(self) -> None:
        if self._failures:
            self._log.info("device answering again after %d failures", self._failures)
        self._failures = 0
        self._quiet_until = 0.0

    async def aclose(self) -> None:
        if self._client is not None and self._owns_client:
            await self._client.aclose()
            self._client = None

    async def _post(self, host: str, message: dict) -> dict:
        client = await self._ensure_client()
        response = await client.post(f"http://{host}/config", json=message)
        response.raise_for_status()
        return response.json()

    async def _send(self, namespace: str, method: str, payload: dict) -> dict:
        """Send once; if the address has gone quiet, go looking and retry.

        A device that stops answering has usually not died - it has been
        handed a different lease. Chasing the MAC costs one sweep and saves
        a service that would otherwise sit there talking to nobody.
        """
        resting = self._resting()
        if resting > 0:
            # Deliberately without touching the network. The device is not
            # answering; opening another socket it will not close is how
            # it was knocked off the air in the first place.
            raise DeviceUnreachable(
                f"not answering - waiting {resting:.0f}s before trying again"
            )

        message = self._envelope.build(namespace, method, payload)
        host = self._address.current()

        try:
            answer = await self._post(host, message)
            self._note_success()
            return answer
        except (httpx.HTTPError, ValueError) as first_error:
            detail = str(first_error) or type(first_error).__name__
            moved = await self._address.rediscover()
            if moved is None:
                self._note_failure()
                raise DeviceUnreachable(f"http://{host}/config: {detail}") from first_error

            self._log.info("retrying at %s", moved)
            try:
                # A fresh envelope: the signature is timestamped.
                retry = self._envelope.build(namespace, method, payload)
                answer = await self._post(moved, retry)
                self._note_success()
                return answer
            except (httpx.HTTPError, ValueError) as second_error:
                detail = str(second_error) or type(second_error).__name__
                self._note_failure()
                raise DeviceUnreachable(f"http://{moved}/config: {detail}") from second_error

    async def probe(self) -> ProbeResult:
        """Is there an MSG100 at that address, answering to that key?

        A better question than the inherited one, because it can separate
        three failures that look identical from a press:

            nothing answered        wrong address, or it is off
            answered, bad channel   the one setting most often wrong
            answered                the key signed correctly, so the
                                    credential is right too

        The cool-off is cleared first. Backoff exists to stop an
        unreachable device being hammered by a service that cannot help
        itself; somebody pressing a button to ask is not that, and
        refusing to look because of what happened a minute ago is the
        opposite of what they asked for. A failure here re-arms it.
        """
        self._quiet_until = 0.0
        try:
            response = await self._send(NAMESPACE_SYSTEM_ALL, "GET", {})
        except DeviceUnreachable as error:
            # The commonest cause by a distance, and the one somebody is
            # least likely to think of while staring at an address they
            # just checked: the Meross protocol is LAN-only, so the two
            # machines have to be on the same network. A Pi on a wired
            # subnet and an opener on the wifi will do this every time.
            return ProbeResult(False, f"{error}. {SAME_NETWORK}")

        host = self._address.current()
        try:
            read_garage_channel(response, self._channel)
        except MerossProtocolError as error:
            # It is there and it signed our request - the address and the
            # key are both right - so say that rather than letting a
            # channel mistake read as an unreachable device.
            return ProbeResult(
                False, f"answered at {host}, but {error}"
            )
        return ProbeResult(True, f"answered at {host}{self._described(response)}")

    def _described(self, response: dict) -> str:
        """Whatever the device said about itself that is worth repeating.

        Best effort: the firmware version is the one field that has ever
        mattered here - channel 0 and the System.All read path were both
        established against a particular one - and a device that does not
        offer it is not a problem worth reporting.
        """
        try:
            system = response["payload"]["all"]["system"]
            return f", firmware {system['firmware']['version']}"
        except (KeyError, TypeError):
            return ""

    async def read(self) -> SensorReading:
        """Read the sensor through Appliance.System.All, not GarageDoor.State.

        Observed on a real msg100, firmware 7.1.1, at full signal: a GET of
        Appliance.GarageDoor.State is accepted at the TCP level and then
        never answered - it times out. The same device answers
        Appliance.System.All in milliseconds, and that response already
        carries what we need:

            "digest": {"garageDoor": [{"channel": 0, "open": 1}]}

        So we ask the question this firmware is willing to answer. It is a
        larger response than we need, which costs nothing on a LAN, and it
        is the only read path that has ever been observed to work.
        """
        response = await self._send(NAMESPACE_SYSTEM_ALL, "GET", {})
        # DIAGNOSTIC - see protocol.describe_digest, and remove it once
        # the question it was added to answer is answered.
        self._log.info("digest %s", describe_digest(response))
        try:
            sensor_open = read_garage_channel(response, self._channel)
        except MerossProtocolError as error:
            # A malformed answer is not the same as no answer, but for the
            # controller's purposes both mean 'we do not know'.
            raise DeviceUnreachable(str(error)) from error
        return SensorReading(fully_closed=not sensor_open)

    async def request(self, target: DoorPosition) -> None:
        """Make the relay click. See DoorDevice.request for why this is
        not a pulse, and why that matters more than it reads.

        **We cannot pulse this device.** There is no "press the button"
        on an MSG100 - there is only "put the door in this state", and
        the relay fires when that CHANGES what the module is acting on.
        So the value here is not a request about the door at all. It is
        whatever makes the contact close; which way the door then goes
        was always the opener's decision, never ours.

        WHY THIS IS NOT JUST THE SENSOR ANY MORE. The caller picks the
        target by contradicting the reed switch, which is right while
        the module is settled and wrong while it is not. A door was
        opened, stopped, and asked to close four seconds later: the stop
        and the close are both "closed" as far as this API goes, so the
        same command went out twice and the second did nothing at all.
        The identical command twenty-eight seconds later worked. The
        bridge recorded a successful press over a door standing still.

        So a repeat inside the window the module is still acting in goes
        out as the OPPOSITE value. It changes what the module last
        heard, which is the only thing that makes the contact close, and
        the opener does exactly what a button press does.

        The window is the door's own travel time, because that is what
        the module is timing when it ignores us. Outside it the sensor
        rule stands, and it has to: once the module has settled back on
        what the reed switch says, "the opposite of what I last sent"
        can be precisely what it already believes, which fires nothing.
        """
        if target not in (DoorPosition.OPEN, DoorPosition.CLOSED):
            raise ValueError(f"cannot command door to {target}")

        now = self._monotonic()
        sending = target
        if (
            self._last_sent is target
            and now - self._last_sent_at < self._transit_seconds
        ):
            sending = (
                DoorPosition.CLOSED
                if target is DoorPosition.OPEN
                else DoorPosition.OPEN
            )
            self._log.info(
                "repeat of %s inside %.0fs - sending %s so the relay fires",
                target.value,
                self._transit_seconds,
                sending.value,
            )

        payload = {
            "state": {
                "channel": self._channel,
                "open": 1 if sending is DoorPosition.OPEN else 0,
                "uuid": self._uuid,
            }
        }
        # SET stays on GarageDoor.State: that is the namespace that
        # actually drives the relay, and System.All is read-only. Whether
        # this firmware answers a SET is UNVERIFIED - the only thing we
        # know is that it ignores a GET on this namespace.
        await self._send(NAMESPACE_GARAGE_STATE, "SET", payload)
        # Recorded only once the send succeeded. A command that never
        # reached the module cannot be the one it is acting on, and
        # treating it as such would invert the next press for nothing.
        self._last_sent = sending
        self._last_sent_at = now
        # INFO, not debug. What went on the wire was the one fact
        # missing when a press did nothing, and a diagnostic nobody has
        # switched on is a diagnostic that is not there.
        self._log.info(
            "sent %s: %s",
            NAMESPACE_GARAGE_STATE,
            json.dumps(payload["state"], separators=(",", ":"), sort_keys=True),
        )

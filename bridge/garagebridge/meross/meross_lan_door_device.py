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

from .discovery import HostAddress
from ..device import DeviceUnreachable, DoorDevice, SensorReading
from ..doorstate import DoorPosition
from ..iot import ProbeResult
from .protocol import (
    NAMESPACE_GARAGE_CONFIG,
    NAMESPACE_GARAGE_STATE,
    NAMESPACE_SYSTEM_ALL,
    MerossEnvelope,
    MerossProtocolError,
    describe_digest,
    read_garage_channel,
    read_repeat_window,
)


# First failure pauses briefly; a device that is properly out stops being
# contacted every few seconds within a minute or so.
BACKOFF_BASE = 5.0
BACKOFF_CEILING = 300.0

# Said whenever nothing answers. One spelling, in one place, because it
# is the first thing to check and the last thing people think of.
SAME_NETWORK = "Ensure that it's on the same network as this device."

# The optional read gets a shorter leash than the ones that matter.
# A firmware that does not implement the namespace costs this much,
# once, and the bridge gets on with reading the door.
WINDOW_TIMEOUT_SECONDS = 2.0

# How long this module swallows a repeated command for. Named so a test
# can state the figure it is exercising; the reasoning is on
# MerossLanDoorDevice.pulse_spacing_seconds.
#
# It lived on DoorController as DEFAULT_PULSE_SPACING_SECONDS and
# applied to every door the bridge drove, which is how a Chamberlain
# opener reached through a dry contact came to refuse a reversal it has
# no trouble with. Here it governs the one device it was ever about.
PULSE_SPACING_SECONDS = 1.5


class MerossLanDoorDevice(DoorDevice):
    def __init__(
        self,
        address: HostAddress,
        device_key: str,
        device_uuid: str,
        channel: int = 1,
        timeout_seconds: float = 4.0,
        client: httpx.AsyncClient | None = None,
        logger: logging.Logger | None = None,
        monotonic=time.monotonic,
    ) -> None:
        self._address = address
        self._envelope = MerossEnvelope(key=device_key)
        self._uuid = device_uuid
        self._channel = channel
        self._timeout = timeout_seconds
        self._client = client
        self._owns_client = client is None
        self._log = logger or logging.getLogger(__name__)
        self._monotonic = monotonic
        self._failures = 0
        self._quiet_until = 0.0
        # What the module says about its own door timer, and whether it
        # has been asked. See repeat_window_seconds.
        self._repeat_window = 0.0
        self._window_settled = False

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

    async def _post(
        self, host: str, message: dict, timeout: float | None = None
    ) -> dict:
        client = await self._ensure_client()
        response = await client.post(
            f"http://{host}/config",
            json=message,
            **({} if timeout is None else {"timeout": timeout}),
        )
        response.raise_for_status()
        return response.json()

    # -- what the module knows about itself --------------------------------

    @property
    def pulses(self) -> bool:
        """No. It takes a state, and a door in motion has none left.

        Settled at the door rather than argued. `open:0` repeats what
        started it down, `open:1` matches the reed switch, and the two
        of them sent 125ms apart did nothing either - the module
        discards the one matching the switch WITHOUT recording it, so
        the second was still a repeat. The Meross app cannot stop the
        door either, which puts it in the firmware rather than in the
        protocol.

        A dry contact across the opener's button terminals is the fix,
        and it is a wiring job rather than a code one.
        """
        return False

    @property
    def pulse_spacing_seconds(self) -> float:
        """A second and a half, and this module is why the number exists.

        What a logic board does with a trigger arriving too soon was the
        first theory; it was wrong. The incident - a door stopped
        halfway, pressed again 1.0s later, then reported closing for
        thirteen seconds before the bridge invented a close that had
        failed, over a door that had not moved since the stop - was
        attributed to the MSG100 dropping a repeated command. So the
        window belongs here, on the module that drops them, rather than
        on the controller that used to apply it to everything.

        Specified rather than measured, and comfortably longer than any
        debounce actually observed. Keeping it is not a claim that the
        exact figure is right; it is that this device demonstrably eats
        a quick repeat, and a pulse the bridge believes landed is worse
        than one it never sent.

        NOT [repeat_window_seconds], which is the module's own door
        timer, is read off the module, and decides nothing. These two
        were one comment for a while and the confusion cost a week.
        """
        return PULSE_SPACING_SECONDS

    @property
    def repeat_window_seconds(self) -> float:
        """How long the module says it acts on a command, as IT reports it.

        The "door open/close duration" slider in the Meross app, read
        from the module that holds it rather than typed in by its owner.

        INFORMATION, not a rule. It was briefly used to predict when a
        repeated command would start working again, and the real door
        disproved that: five seconds elapsed, the module reported five,
        and the repeat was still dropped. So it is reported and logged
        and nothing is decided on it. Two theories about this number
        have now been wrong; a third would need evidence first.
        """
        return self._repeat_window

    async def _settle_window(self) -> None:
        """Ask the module its door timer, once, and never get in the way.

        ONCE PER PROCESS, and that is the whole policy. The number lives
        behind a slider somebody set when they installed the thing; it
        does not change while the bridge runs, and a restart or a probe
        picks up a change. Asking on every poll would be a second HTTP
        round trip per read against a chip with a handful of sockets,
        which is how this device was knocked off the air once already.

        It deliberately does NOT go through _send, and that is the care
        this needs rather than an oversight:

        *No backoff.* _send counts a failure and arms the cool-off that
        protects the device from being hammered. This read is optional.
        A namespace the firmware does not implement would otherwise
        poison the sensor reads that do work - the door would go offline
        because the bridge asked an extra question.

        *No rediscovery.* The address was good a moment ago; this runs
        straight after a read that succeeded on it.

        *Its own short timeout.* The sibling State namespace is known to
        accept a GET on this firmware and then never answer it. If this
        one does the same, it costs two seconds at startup and nothing
        afterwards, because it is not asked again.

        Everything is swallowed. There is no failure mode here that
        should ever reach a caller asking where the door is.
        """
        if self._window_settled:
            return
        self._window_settled = True

        message = self._envelope.build(NAMESPACE_GARAGE_CONFIG, "GET", {})
        try:
            answer = await self._post(
                self._address.current(), message, timeout=WINDOW_TIMEOUT_SECONDS
            )
        except Exception as error:  # noqa: BLE001 - optional, never fatal
            self._log.info(
                "%s not answered (%s) - nothing will be withheld",
                NAMESPACE_GARAGE_CONFIG,
                type(error).__name__,
            )
            return

        seconds = read_repeat_window(answer, self._channel)
        if seconds is None:
            # The payload WHOLE, because this is the first time anything
            # has seen what this firmware answers here. A summary would
            # throw away the one thing worth having.
            self._log.info(
                "%s answered but named no duration - nothing will be "
                "withheld. It said: %s",
                NAMESPACE_GARAGE_CONFIG,
                json.dumps(answer.get("payload"), separators=(",", ":"))[:600],
            )
            return

        self._repeat_window = seconds
        self._log.info(
            "module door duration is %.0fs - a repeat inside that is dropped",
            seconds,
        )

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
        # Asked again, because this is somebody asking. The slider moves
        # in the Meross app and nothing tells us; a probe is the one
        # place a person has said "go and look now", and it is already
        # the path that re-checks everything else about the device.
        self._window_settled = False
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
        await self._settle_window()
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

        # Only now, and only ever once. The device has just answered, so
        # the address is good and the key signs correctly - which is the
        # cheapest moment there is to ask it the one other thing we want
        # to know about it. See _settle_window.
        await self._settle_window()

        return SensorReading(fully_closed=not sensor_open)

    async def request(self, target: DoorPosition) -> None:
        """State an intent. See DoorDevice.request for why this is not a pulse."""
        if target not in (DoorPosition.OPEN, DoorPosition.CLOSED):
            raise ValueError(f"cannot command door to {target}")
        payload = {
            "state": {
                "channel": self._channel,
                "open": 1 if target is DoorPosition.OPEN else 0,
                "uuid": self._uuid,
            }
        }
        # SET stays on GarageDoor.State: that is the namespace that
        # actually drives the relay, and System.All is read-only. Whether
        # this firmware answers a SET is UNVERIFIED - the only thing we
        # know is that it ignores a GET on this namespace.
        await self._send(NAMESPACE_GARAGE_STATE, "SET", payload)
        # INFO, not debug. What went on the wire was the one fact
        # missing when a press did nothing, and a diagnostic nobody has
        # switched on is a diagnostic that is not there.
        self._log.info(
            "sent %s: %s",
            NAMESPACE_GARAGE_STATE,
            json.dumps(payload["state"], separators=(",", ":"), sort_keys=True),
        )

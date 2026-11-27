"""The HTTP surface the car talks to.

Deliberately tiny: three endpoints, one of which is unauthenticated so a
tunnel health check can use it. The car app is given a complete DoorStatus
on every response - including the press response - so it never has to make
a second call to find out what happened.

There is one action, `press`, because the hardware has one action. There are
still no open and close endpoints: every activation is the same pulse, and
the opener alone decides what it means.

A press MAY declare an intent - what the press is FOR, which for a garage
button is always "open". That is not a command and does not change what is
sent to the opener; it is a premise the bridge checks against the door it
can actually see. It catches a press made out of habit at a door that is
already open. When the premise is wrong nothing is pulsed and a 409 comes
back describing the disagreement; pressing again goes through.

State flows one way only: the bridge tells the caller what the door is, and
the caller never tells the bridge. A caller's idea of the door is worth
nothing here - the bridge reads the sensor itself, at the top of every
request.
"""

from __future__ import annotations

from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

import logging
from pathlib import Path

from .auth import TokenAuthenticator
from .controller import DoorController
from .activity import ActivityLog
from .enrolment import EnrolmentPolicy
from .phrase import AlreadyClaimed, EnrolmentPhrase, PhraseTooShort
from .addresses import BridgeAddresses
from .external_address import ExternalAddress
from .tokens import DeviceToken, TokenStore
from .doorstate import NextAction


LOGGER = logging.getLogger(__name__)

# A ceiling on a requested hold, NOT a floor.
#
# The caller's pause is honoured as given - that is the whole design, and
# there is deliberately no minimum. But the hold locks a real door against
# every client, so a malformed number must not be able to wedge it shut:
# holdSeconds of 999999 is eleven days of a garage nobody can operate.
#
# Ten seconds, because there is no honest reason to ask for longer. The
# attention beat is three and the opener's own soft-start is two; anything
# approaching this is a bug in the caller rather than a pause somebody
# chose. Anything past it is treated as absent rather than clamped - a
# caller sending nonsense has not expressed a pause we can honour.
MAX_HOLD_SECONDS = 10.0


def create_app(
    controller: DoorController,
    authenticator: TokenAuthenticator,
    store: TokenStore,
    enrolment: EnrolmentPolicy,
    phrase: EnrolmentPhrase,
    activity: ActivityLog,
    external_address: ExternalAddress,
) -> FastAPI:
    app = FastAPI(title="Garage Door Bridge", docs_url=None, redoc_url=None)
    addresses = BridgeAddresses(external_address, LOGGER.getChild("addresses"))

    async def require_token(
        authorization: str | None = Header(default=None),
    ) -> DeviceToken:
        """Returns WHICH device, not merely whether it was allowed.

        A shared secret could only ever answer yes or no. Per-device
        tokens can name the caller, and a door that can be opened
        remotely should say who opened it.
        """
        device = authenticator.device_for(authorization)
        if device is None:
            raise HTTPException(status_code=401, detail="bad or missing bearer token")
        return device

    @app.get("/api/health")
    async def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/door")
    async def read_door(_: DeviceToken = Depends(require_token)) -> dict:
        status = await controller.refresh()
        return status.as_json()

    @app.post("/api/door/press")
    async def press_door(
        body: dict | None = Body(default=None),
        device: DeviceToken = Depends(require_token),
    ) -> JSONResponse:
        # Two standing instructions, sent on every press. The caller
        # cannot know which will apply - whether a press interrupts, or
        # starts the door off the floor, is settled by a sensor read
        # inside the controller - so it states both policies and the
        # bridge applies whichever fits.
        outcome = await controller.press(
            _declared_intent(body),
            hold_seconds=_requested_pause(body, "holdSeconds"),
            open_guard_seconds=_requested_pause(body, "openGuardSeconds"),
        )
        # The line that makes the journal answer "who opened the garage at
        # 3am", which is the question a log of a door actually gets asked.
        LOGGER.info(
            "%s pressed -> %s (%s)",
            device.describe(),
            outcome.result.value,
            outcome.status.position.value,
        )
        activity.record(
            device="garage",
            actor=device.describe(),
            action="press",
            outcome=outcome.result.value,
            detail=outcome.status.label,
        )
        return JSONResponse(status_code=outcome.http_status, content=outcome.as_json())

    # -- enrolment ---------------------------------------------------------
    #
    # Deliberately NOT behind require_token: the whole point is to get a
    # token for a device that has none. Being on the house network is the
    # credential instead - see EnrolmentPolicy for exactly which addresses
    # qualify and why loopback never does.

    def require_local(request: Request) -> None:
        host = request.client.host if request.client else None
        if not enrolment.permits(host):
            raise HTTPException(
                status_code=403,
                detail="only possible from the house network",
            )

    def require_phrase(request: Request) -> None:
        """The same phrase that gates enrolment, reused for administration.

        Not a second privilege level, and deliberately so: knowing the
        phrase already lets you enrol a device that opens the door, so
        being able to list or revoke devices grants nothing further. What
        it DOES buy is closing a lockout - without it, anybody on the wifi
        could revoke every device and leave the owner unable to open their
        own garage until they went and found an SSH client.
        """
        require_local(request)
        offered = request.headers.get("X-Enrolment-Phrase")
        if not enrolment.accepts_challenge(offered):
            raise HTTPException(status_code=403, detail="wrong enrolment phrase")

    @app.get("/api/devices/challenge", dependencies=[Depends(require_local)])
    async def challenge_required() -> dict:
        """Whether a phrase is needed. Never reveals what it is."""
        return {"challengeRequired": enrolment.wants_challenge}

    @app.post("/api/devices", dependencies=[Depends(require_local)])
    async def enrol_device(
        request: Request,
        body: dict | None = Body(default=None),
    ) -> JSONResponse:
        label = ""
        owner = ""
        offered = None
        if body:
            raw = body.get("label")
            if isinstance(raw, str):
                label = raw
            who = body.get("owner")
            if isinstance(who, str):
                owner = who
            given = body.get("challenge")
            if isinstance(given, str):
                offered = given

        if not enrolment.accepts_challenge(offered):
            # Deliberately says nothing about length or format.
            LOGGER.warning("enrolment refused: wrong challenge, label %r", label)
            raise HTTPException(status_code=403, detail="wrong enrolment phrase")

        # Mint FIRST. If anything goes wrong issuing the replacement the
        # device keeps what it had, rather than being left with neither.
        device, token = store.enrol(label, owner)

        replaced = body.get("replaces") if body else None
        if isinstance(replaced, str) and replaced.strip():
            retired = store.retire(replaced.strip())
            if retired is not None:
                LOGGER.info("retired %s, replaced by %s",
                            retired.identifier, device.identifier)
                activity.record(
                    device="bridge", actor=retired.describe(),
                    action="replace", outcome="retired",
                )
            else:
                # Nothing to retire. Deliberately not an error - see
                # TokenStore.retire.
                LOGGER.info("re-enrolment offered a token we do not hold")
        # The only time the token exists anywhere but the caller's hands.
        # It is not logged, here or anywhere else.
        LOGGER.info("enrolled %s as %s", device.describe(), device.identifier)
        activity.record(
            device="bridge", actor=device.describe(),
            action="enrol", outcome="enrolled",
        )
        # The addresses go back WITH the token, so a device never has to
        # be told a remote address by a person - which is the only way one
        # gets typed wrong. The LAN entry is the address this very request
        # arrived over, so it is known to work rather than merely believed.
        return JSONResponse(
            status_code=201,
            content={
                "id": device.identifier,
                "label": device.label,
                "token": token,
                "addresses": await addresses.as_json(_arrived_over(request)),
            },
        )

    @app.post("/api/devices/rotate", dependencies=[Depends(require_local)])
    async def rotate_device(
        request: Request,
        device: DeviceToken = Depends(require_token),
    ) -> JSONResponse:
        """A fresh credential, and the addresses that go with it.

        Authenticated by the token the device ALREADY holds, and gated on
        being at home - deliberately NOT on the enrolment phrase. A device
        holding a live token, on the house network, has already proved it
        was admitted once; asking for the phrase again would mean carrying
        it round the house to every device, which is the burden that makes
        people switch a feature off. Enrolling something NEW still needs
        the phrase, because nothing has proved anything about it yet.

        This is how a client learns the house has a new public address.
        The address list is rebuilt from scratch on the way out, so a
        client that rotates after an ISP change walks away knowing where
        to find the bridge from away. That is the whole point of coupling
        the two: the one moment a client is certainly reachable on the LAN
        is the one moment it can be handed a remote address it can trust.
        """
        replacement, token = store.rotate(device)
        LOGGER.info(
            "rotated %s -> %s for %s",
            device.identifier,
            replacement.identifier,
            replacement.describe(),
        )
        activity.record(
            device="bridge",
            actor=replacement.describe(),
            action="rotate",
            outcome="rotated",
        )
        return JSONResponse(
            status_code=200,
            content={
                "id": replacement.identifier,
                "label": replacement.label,
                "token": token,
                "addresses": await addresses.as_json(_arrived_over(request)),
            },
        )

    @app.get("/api/devices", dependencies=[Depends(require_phrase)])
    async def list_devices() -> dict:
        """Self-auditing: a device nobody recognises is visible here."""
        return {
            "devices": [
                {
                    "id": d.identifier,
                    "label": d.label,
                    "owner": d.owner,
                    "created": d.created,
                    "lastUsed": d.last_used,
                    "revoked": d.revoked,
                }
                for d in store.devices
            ]
        }

    @app.delete("/api/devices/{identifier}", dependencies=[Depends(require_phrase)])
    async def revoke_device(identifier: str) -> JSONResponse:
        if not store.revoke(identifier):
            raise HTTPException(status_code=404, detail="no such live device")
        LOGGER.info("revoked %s", identifier)
        activity.record(
            device="bridge", actor=identifier,
            action="revoke", outcome="revoked",
        )
        return JSONResponse(status_code=200, content={"revoked": identifier})

    # -- administration ----------------------------------------------------

    def known_devices() -> dict[str, dict]:
        """Every device, by id, and how each describes itself.

        ONE definition. Both /api/home and /api/activity resolve through
        it, so a device's name and kind cannot differ between the two, and
        nothing downstream has to keep its own table mapping ids to how
        they should look. When a second device arrives it is added here and
        every consumer learns about it at once.
        """
        return {
            "garage": {"id": "garage", "name": "Garage", "kind": "door"},
            # Not a device - the bridge logs enrolments and revocations
            # against itself, and they need a name and a glyph too.
            "bridge": {"id": "bridge", "name": "Bridge", "kind": "bridge"},
        }

    @app.get("/api/home", dependencies=[Depends(require_phrase)])
    async def home_summary() -> dict:
        """Everything this bridge controls. Read-only - it never presses.

        A LIST with one member, deliberately. The bridge has only ever
        known about a garage door, but the app has modelled a section of
        nine slots since the start, and a door lock is expected. Returning
        a list now means adding the second thing is an entry here rather
        than a redesign of everything that consumes it.

        The admin page renders whatever it is given and counts nothing.
        """
        status = await controller.refresh()
        return {"devices": [{**known_devices()["garage"], **status.as_json()}]}

    @app.get("/api/activity", dependencies=[Depends(require_phrase)])
    async def recent_activity(device: str | None = None, limit: int = 50) -> dict:
        """What has happened, newest first, optionally for one device.

        The journal has the same events and more, but journalctl is not
        something you consult from a phone in a driveway, and it cannot
        answer "just the garage" without somebody writing a grep.
        """
        known = known_devices()
        events = activity.recent(device=device, limit=min(limit, 200))
        # Each event carries its device's own description, rather than the
        # page cross-referencing. The renderer draws what it is handed.
        for event in events:
            described = known.get(event["device"])
            if described is not None:
                event["name"] = described["name"]
                event["kind"] = described["kind"]
        return {"events": events}

    @app.get("/api/admin/status", dependencies=[Depends(require_local)])
    async def admin_status() -> dict:
        """Whether the bridge has been claimed. Reveals no secret."""
        return {"claimed": phrase.is_claimed}

    @app.post("/api/admin/claim", dependencies=[Depends(require_local)])
    async def claim_bridge(body: dict = Body(...)) -> JSONResponse:
        """First-run only. Afterwards, changing needs the current phrase.

        Not gated by a phrase, because by definition there is not one yet -
        the network check is what stands in for it, exactly as it does for
        enrolment. The window is one-time rather than a permanent known
        credential, which is why there is no default phrase to guess.
        """
        try:
            phrase.claim(str(body.get("phrase", "")))
        except AlreadyClaimed:
            raise HTTPException(status_code=409, detail="already claimed")
        except PhraseTooShort as error:
            raise HTTPException(status_code=400, detail=str(error))
        LOGGER.info("bridge claimed - enrolment now requires the phrase")
        return JSONResponse(status_code=201, content={"claimed": True})

    @app.post("/api/admin/phrase", dependencies=[Depends(require_phrase)])
    async def change_phrase(body: dict = Body(...)) -> dict:
        try:
            phrase.change(
                str(body.get("current", "")),
                str(body.get("replacement", "")),
            )
        except PermissionError:
            raise HTTPException(status_code=403, detail="the current phrase is wrong")
        except PhraseTooShort as error:
            raise HTTPException(status_code=400, detail=str(error))
        LOGGER.info("enrolment phrase changed")
        return {"changed": True}

    @app.get("/api/admin/external-address", dependencies=[Depends(require_phrase)])
    async def external_address_status() -> dict:
        """What this bridge currently believes, for the admin page.

        [ip] may be null or stale - this is DISPLAY, never a lease. A
        lease answers through refresh() and says nothing at all when the
        last attempt did not just confirm it.
        """
        return {
            "ip": external_address.ip,
            "confirmedAt": _as_iso(external_address.confirmed_at),
            "port": external_address.port,
        }

    @app.post("/api/admin/external-address", dependencies=[Depends(require_phrase)])
    async def set_external_port(body: dict = Body(...)) -> dict:
        """The one thing a person sets here. The IP is never hand-set -
        it would only ever be wrong the moment the ISP changed it."""
        try:
            port = int(body.get("port"))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="port must be a number")
        if not 1 <= port <= 65535:
            raise HTTPException(status_code=400, detail="port must be 1-65535")
        external_address.set_port(port)
        return {"port": port}

    @app.post(
        "/api/admin/external-address/refresh",
        dependencies=[Depends(require_phrase)],
    )
    async def refresh_external_address() -> dict:
        """"Check now". Blocks - the whole point of asking is a confirmed
        answer, not whatever was already cached."""
        ip = await external_address.refresh()
        return {
            "ip": ip,
            "confirmedAt": _as_iso(external_address.confirmed_at),
            "port": external_address.port,
        }

    @app.get("/admin", response_class=HTMLResponse)
    async def admin_page(request: Request) -> HTMLResponse:
        """Always served on the house network, claimed or not.

        An unclaimed bridge still gets the page, because the page is how
        you claim it. What it can DO while unclaimed is exactly one thing -
        set the phrase. No device list, no revoke, no door state, because
        every one of those is behind require_phrase and an unclaimed
        bridge matches nothing.
        """
        host = request.client.host if request.client else None
        if not enrolment.permits(host):
            raise HTTPException(status_code=404, detail="not found")
        return HTMLResponse(ADMIN_PAGE.read_text(encoding="utf-8"))

    return app


def _arrived_over(request: Request) -> str:
    """The base address this request actually came in over.

    Taken from the request rather than from an interface list or the
    config, because this is the one address we can hand over KNOWING it
    works - a request reached us through it a moment ago. Enumerating the
    Pi's own interfaces would offer several addresses, most of them wrong
    from where the caller is standing.

    The Host header is the caller's own claim, which sounds like a weakness
    and is not: the value goes straight back to that same caller, so a
    client lying about it can only mislead itself. Enrolment is already
    refused to anything off the house network.
    """
    return str(request.base_url).rstrip("/")


def _as_iso(unix_seconds: float | None) -> str | None:
    """Matches ActivityLog's own timestamps, so the admin page's one
    `when()` helper reads either without needing to know which is which."""
    if unix_seconds is None:
        return None
    from datetime import datetime, timezone

    return datetime.fromtimestamp(unix_seconds, tz=timezone.utc).isoformat(
        timespec="seconds"
    )


ADMIN_PAGE = Path(__file__).resolve().parent / "admin.html"


def _declared_intent(body: dict | None) -> NextAction | None:
    """What the press is for, read leniently.

    An absent, empty or unrecognised intent is treated as no intent at all
    rather than as an error. A client we cannot understand should still be
    able to work the door - older builds send no body whatsoever - and
    refusing them would turn a safety feature into an outage.
    """
    if not body:
        return None
    declared = body.get("intent")
    if not isinstance(declared, str):
        return None
    try:
        return NextAction(declared.strip().lower())
    except ValueError:
        return None


def _requested_pause(body: dict | None, field: str) -> float:
    """A pause the caller is asking the door to take, in seconds.

    Read as leniently as the intent, and for the same reason: a client we
    cannot parse should still be able to work the door.

    Absent means ZERO, not a default. There is no floor, deliberately -
    the bridge obeys what the caller asked for rather than supplying a
    rule nobody chose. A client that wants a pause says so.

    Negative, absurd and non-numeric values are discarded rather than
    rejected. A pause is a lock on a real door, so there has to be a
    point past which a malformed number cannot wedge it shut. The bool
    check is not pedantry: in Python `True` is an int, and would
    otherwise be read as a one-second hold.
    """
    if not body:
        return 0.0
    requested = body.get(field)
    if not isinstance(requested, (int, float)) or isinstance(requested, bool):
        return 0.0
    if requested <= 0.0 or requested > MAX_HOLD_SECONDS:
        return 0.0
    return float(requested)

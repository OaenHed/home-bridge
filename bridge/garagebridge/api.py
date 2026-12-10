"""The HTTP surface the car talks to.

Two shapes of path, and the split matters:

    /api/devices            GENERIC. Everything the bridge answers for,
                            each describing itself. Nothing in this route
                            knows what a door is, which is why a lock or a
                            camera appears in it without an edit here.
    /api/door/{id}/...      FAMILY-SHAPED. A press and a reading are a
                            door's verbs. A camera would get its own path
                            rather than a press it would have to refuse,
                            and an id naming one is told so - see `door`.

Nothing below talks to DoorController. The door routes hold a GarageDoor
(see garagedoor.py), so the brand on the opener is not a fact this file
has ever needed. The car app is given a complete DoorStatus on every
response - including the press response - so it never has to make a second
call to find out what happened.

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

from .activity import ActivityLog, TheBridgeItself
from .admin_page import ADMIN_PATH
from .bridge_addresses import BridgeAddresses
from .catalogue import Catalogue, UnknownDevice, WrongFamily
from .declared import DeclaredDevices, DeviceSpec
from .doorstate import NextAction
from .drivers import DeviceTypes, FetchFailed, UnknownFetch, UnknownModel
from .enrolment_policy import EnrolmentPolicy
from .external_address import ExternalAddress
from .fields import FieldError
from .garagedoor import GarageDoor
from .phrase import AlreadyClaimed, EnrolmentPhrase, PhraseTooShort
from .token_authenticator import TokenAuthenticator
from .tokens import DeviceToken, TokenStore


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
    catalogue: Catalogue,
    authenticator: TokenAuthenticator,
    store: TokenStore,
    enrolment: EnrolmentPolicy,
    phrase: EnrolmentPhrase,
    activity: ActivityLog,
    external_address: ExternalAddress,
    # What can be added, and what has been. Required, not defaulted: an
    # app holding one and not the other would answer the add route by
    # failing inside it, and a half-built object that looks built is the
    # shape this codebase keeps refusing to make. A bridge that offers
    # nothing to add is handed an empty DeviceTypes, which says so.
    types: DeviceTypes,
    declared: DeclaredDevices,
) -> FastAPI:
    app = FastAPI(title="Garage Door Bridge", docs_url=None, redoc_url=None)
    addresses = BridgeAddresses(external_address, LOGGER.getChild("addresses"))
    # What an enrolment or a revocation is filed against. Not a device.
    itself = TheBridgeItself()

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

    def require_reader(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> None:
        """Either an enrolled client, or an administrator at home.

        Two credentials because there are two legitimate readers and they
        hold different things. A car holds a token and needs this list to
        draw its tiles. The admin page holds the phrase and has no token
        at all - it is a browser, and minting it one would mean a
        credential that opens the door living in somebody's local storage.

        Neither grants more than reading. Everything that CHANGES a thing
        is still behind one gate or the other on its own.
        """
        if authenticator.device_for(authorization) is not None:
            return
        require_phrase(request)

    def door(identifier: str) -> GarageDoor:
        """The door with that id, or an answer saying which mistake it was.

        A missing id and an id naming a lock are different errors and get
        different codes: 404 means there is no such thing, 409 means there
        is, but it does not take presses. A client told "not found" about
        a device it can see in the catalogue would have nowhere to go.

        Returns the INTERFACE, not DoorController. Every route below is
        written against the four things a garage door offers, so an opener
        that works nothing like the MSG100 is reachable here the moment it
        is in the catalogue - nothing in this file would change. The kind
        asked for comes from the family itself rather than being spelled
        out again at this call site.
        """
        try:
            return catalogue.of_kind(identifier, GarageDoor.KIND)
        except UnknownDevice:
            raise HTTPException(status_code=404, detail=f"no device {identifier!r}")
        except WrongFamily as wrong:
            raise HTTPException(status_code=409, detail=str(wrong))

    @app.get("/api/devices", dependencies=[Depends(require_reader)])
    async def list_devices() -> dict:
        """Everything this bridge controls, each describing itself.

        Readable by an enrolled client rather than only by the admin
        phrase: a car cannot draw a tile for a door it is not allowed to
        hear about, and the id it needs for every later call comes from
        here. The phrase guards CHANGING things, not seeing them.
        """
        return {"devices": await catalogue.describe()}

    # -- adding and removing devices ---------------------------------------
    #
    # Behind the phrase, not a token: this is administration, and the
    # credential for it is the one a browser on the house network holds.
    # A car with a device token may READ the listing - it has to, to draw
    # its tiles - and may not change what exists.

    @app.get("/api/device-types", dependencies=[Depends(require_phrase)])
    async def list_device_types() -> dict:
        """Everything that can be added, and what each one needs told.

        One request for all three dropdowns, because they are three views
        of one answer: picking a type filters the manufacturers, picking a
        manufacturer filters the models, and the chosen model carries its
        own field list. Fetching them separately would let the page hold a
        model that no longer belongs to the manufacturer beside it.

        The page renders whatever this says and knows nothing about garage
        doors. Everything here is declared by the drivers - see
        drivers.py - so a new opener brand appears in the dialog without a
        line changing in the page or in this file.
        """
        offer = types.as_json()
        # Which models this bridge could already answer for itself. The
        # NAMES only - never the values, which stay here. It lets the
        # page offer "use the key from the opener you already have"
        # instead of asking for a credential it has been given once.
        for family in offer["types"]:
            for maker in family["manufacturers"]:
                for model in maker["models"]:
                    known = types.known_values(model["model"], declared)
                    if known:
                        model["knownFields"] = sorted(known)
        return offer

    def with_reused(model: str, body: dict) -> dict:
        """The submitted values, with anything reused filled in here.

        `reuse` asks the bridge to supply what it already knows about
        this model from a device it is already driving - an account key
        shared by every opener on that account, typically.

        Filled on the server and never sent to the page. A saved secret
        handed to a browser so the browser can hand it back is a secret
        that has been in two more places than it needed to be.

        What was typed wins. Somebody entering a different key is
        telling us the new device is not on the old account, and the
        answer to that is to believe them.
        """
        if not body.get("reuse"):
            return body
        known = types.known_values(model, declared)
        return {**known, **{k: v for k, v in body.items() if v not in (None, "")}}

    @app.post(
        "/api/device-types/{model}/probe",
        dependencies=[Depends(require_phrase)],
    )
    async def probe_for_devices(model: str, body: dict | None = Body(default=None)) -> dict:
        """What of that model is on this network, for the Add dialog.

        A POST because it carries whatever has been typed so far - a
        credential, usually - and because it is an action with a cost:
        it sweeps the subnet. Neither belongs in a URL.

        Always a list, even for one device, and nothing is filtered out.
        A device already connected comes back wearing a flag rather than
        being dropped, because an absent entry and a connected one look
        identical to somebody hunting for a door that is missing.
        """
        try:
            driver = types.driver_for(model)
        except UnknownModel:
            raise HTTPException(status_code=400, detail=f"no model {model!r}")

        if not driver.probeable:
            # Refused rather than answered with an empty list: "found
            # nothing" and "cannot look" are different, and a page that
            # showed them the same way would have somebody checking a
            # network that was never going to be searched.
            raise HTTPException(status_code=409, detail=driver.probe_advice)

        found = await types.probe(model, with_reused(model, body or {}), declared)
        LOGGER.info("probe for %s found %d", model, len(found))
        answer = {"found": [entry.as_json() for entry in found]}
        if not found and driver.nothing_found_hint:
            # Only when there is nothing to show. It is the answer to
            # something that just happened - why a search came back
            # empty - and the driver gives it, because why depends
            # entirely on how that driver looks.
            answer["hint"] = driver.nothing_found_hint
        return answer

    @app.post(
        "/api/device-types/{model}/fetch",
        dependencies=[Depends(require_phrase)],
    )
    async def fetch_a_value(model: str, body: dict = Body(...)) -> dict:
        """Go and get a value the owner would otherwise have to hunt for.

        What the button beside a field calls - see FieldFetch. The body
        carries that fetch's own inputs, which are a means to an end: for
        the Meross key they are a cloud email and password, used for one
        login and then gone. They are not stored, and they are not
        logged here or anywhere below.
        """
        try:
            driver = types.driver_for(model)
        except UnknownModel:
            raise HTTPException(status_code=400, detail=f"no model {model!r}")

        action = str(body.get("action", "")).strip()
        try:
            values = await driver.fetch(action, body)
        except UnknownFetch:
            raise HTTPException(
                status_code=400, detail=f"no such fetch {action!r}"
            )
        except FetchFailed as failed:
            # 502: this bridge is fine, the thing it asked on your behalf
            # said no. The message is the driver's and is safe to show.
            raise HTTPException(status_code=502, detail=str(failed))

        # Deliberately no detail: the thing just fetched is a credential.
        LOGGER.info("fetched %s for %s", action, model)
        return {"values": values}

    @app.post("/api/devices", dependencies=[Depends(require_phrase)])
    async def add_device(body: dict = Body(...)) -> JSONResponse:
        """Declare a device, save it, and start answering for it.

        Order matters and is deliberate:

        The values are read by the DRIVER'S OWN fields, so a bad channel
        is caught by the code that knows what a channel is, and the reply
        names the field rather than the form.

        It is BUILT before it is saved. A declaration that cannot become a
        device is not written down - otherwise the next restart reads a
        file it cannot start from, which is the one failure that takes the
        garage off the air.

        It is SAVED before it is catalogued. If the disk refuses, nothing
        is serving a device that will vanish on restart.
        """
        model = str(body.get("model", "")).strip()
        try:
            driver = types.driver_for(model)
        except UnknownModel:
            raise HTTPException(status_code=400, detail=f"no model {model!r}")

        try:
            values = driver.fields.read(with_reused(model, body))
        except FieldError as wrong:
            # 400 with the field named, so the page can mark one box.
            raise HTTPException(
                status_code=400,
                detail={"field": wrong.name, "problem": wrong.problem},
            )

        # The name is asked for as a field - it is the first question the
        # dialog puts - but it belongs to the device rather than to its
        # settings, so it moves out of the values here. The id is derived
        # from it and then fixed forever; see identifier_for.
        name = str(values.pop("name"))
        spec = DeviceSpec(
            identifier=declared.identifier_for(name),
            name=name,
            model=driver.model_key,
            values=values,
        )

        try:
            device = types.build(spec)
        except Exception as refused:
            LOGGER.warning("could not build %s: %r", spec.model, refused)
            raise HTTPException(
                status_code=400,
                detail=f"that device cannot be built: {refused}",
            )

        declared.add(spec)
        catalogue.add(device)
        LOGGER.info("added %s (%s) as %s", spec.name, spec.model, spec.identifier)
        activity.record(
            device=spec.identifier,
            actor=itself.name,
            action="add",
            outcome="added",
            detail=f"{driver.manufacturer} {driver.model}",
        )
        return JSONResponse(status_code=201, content=await device.describe())

    @app.get("/api/devices/{identifier}/settings",
             dependencies=[Depends(require_phrase)])
    async def device_settings(identifier: str) -> dict:
        """What can be changed about a device, and what it says now.

        Only the editable fields - see DeviceDriver.editable - so this
        response cannot carry a credential even by accident, and a page
        built from it cannot offer to edit an address the device itself
        reported.
        """
        spec = declared.find(identifier)
        if spec is None:
            raise HTTPException(status_code=404, detail=f"no device {identifier!r}")
        try:
            driver = types.driver_for(spec.model)
        except UnknownModel:
            raise HTTPException(
                status_code=409,
                detail=f"this build cannot drive a {spec.model!r}",
            )

        editable = driver.editable
        values = {"name": spec.name}
        for field in editable:
            if field.name in spec.values:
                values[field.name] = spec.values[field.name]
        return {
            "id": spec.identifier,
            "fields": [field.as_json() for field in editable],
            "values": values,
        }

    @app.patch("/api/devices/{identifier}", dependencies=[Depends(require_phrase)])
    async def change_device(identifier: str, body: dict = Body(...)) -> JSONResponse:
        """Change what an owner is entitled to change about a device.

        The id is NOT among those things, and that is the point of a
        name being a label: routes, the activity log and whatever each
        client stored all key on the id, so a door can be renamed from
        "Garage" to "Left bay" without a single one of them noticing.

        The device is rebuilt rather than adjusted in place. Travel
        times are given to a door when it is constructed, and reaching
        into a running one to change them would be two sources for one
        number - the saved value and whatever the object happened to
        hold. It is built BEFORE the change is saved, so settings that
        cannot produce a working device are never written down.
        """
        spec = declared.find(identifier)
        if spec is None:
            raise HTTPException(status_code=404, detail=f"no device {identifier!r}")
        try:
            driver = types.driver_for(spec.model)
        except UnknownModel:
            raise HTTPException(
                status_code=409,
                detail=f"this build cannot drive a {spec.model!r}",
            )

        changed = dict(spec.values)
        name = spec.name
        try:
            for field in driver.editable:
                if field.name not in body:
                    # Absent means unchanged. A page sending one box
                    # must not blank the others.
                    continue
                value = field.read(body[field.name])
                if field.name == "name":
                    name = str(value)
                else:
                    changed[field.name] = value
        except FieldError as wrong:
            raise HTTPException(
                status_code=400,
                detail={"field": wrong.name, "problem": wrong.problem},
            )

        updated = DeviceSpec(spec.identifier, name, spec.model, changed)
        try:
            device = types.build(updated)
        except Exception as refused:
            LOGGER.warning("could not rebuild %s: %r", identifier, refused)
            raise HTTPException(
                status_code=400, detail=f"those settings do not work: {refused}"
            )

        declared.replace(updated)
        await catalogue.remove(identifier)
        catalogue.add(device)
        LOGGER.info("changed %s", identifier)
        activity.record(
            device=identifier,
            actor=itself.name,
            action="change",
            outcome="changed",
            detail=name,
        )
        return JSONResponse(status_code=200, content=await device.describe())

    @app.delete("/api/devices/{identifier}", dependencies=[Depends(require_phrase)])
    async def remove_device(identifier: str) -> JSONResponse:
        """Forget a device, and stop answering for it.

        Its history is NOT deleted. The activity log is a record of what
        happened, and a door having been removed does not unpress it - the
        entries stay, and show the id without a name once nothing in the
        catalogue claims it.
        """
        if declared.find(identifier) is None:
            raise HTTPException(status_code=404, detail=f"no device {identifier!r}")

        declared.remove(identifier)
        try:
            await catalogue.remove(identifier)
        except UnknownDevice:
            # Declared but never built - a model this build does not have.
            # Removing it is exactly what somebody would be trying to do.
            LOGGER.info("%s was declared but not catalogued", identifier)
        LOGGER.info("removed %s", identifier)
        activity.record(
            device=identifier,
            actor=itself.name,
            action="remove",
            outcome="removed",
        )
        return JSONResponse(status_code=200, content={"removed": identifier})

    @app.get("/api/door/{identifier}")
    async def read_door(
        identifier: str,
        _: DeviceToken = Depends(require_token),
    ) -> dict:
        status = await door(identifier).refresh()
        return status.as_json()

    @app.post("/api/door/{identifier}/press")
    async def press_door(
        identifier: str,
        body: dict | None = Body(default=None),
        device: DeviceToken = Depends(require_token),
    ) -> JSONResponse:
        controller = door(identifier)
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
            "%s pressed %s -> %s (%s)",
            device.describe(),
            controller.identifier,
            outcome.result.value,
            outcome.status.position.value,
        )
        activity.record(
            device=controller.identifier,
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

    @app.get("/api/clients/challenge", dependencies=[Depends(require_local)])
    async def challenge_required() -> dict:
        """Whether a phrase is needed. Never reveals what it is."""
        return {"challengeRequired": enrolment.wants_challenge}

    @app.post("/api/clients", dependencies=[Depends(require_local)])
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
                    device=itself.identifier, actor=retired.describe(),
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
            device=itself.identifier, actor=device.describe(),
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

    @app.post("/api/clients/rotate", dependencies=[Depends(require_local)])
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
            device=itself.identifier,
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

    @app.get("/api/clients", dependencies=[Depends(require_phrase)])
    async def list_clients() -> dict:
        """Self-auditing: a client nobody recognises is visible here.

        Each one says what it shows - see DeviceToken.as_listing. The
        route does not pick fields, which is what kept the token hash out
        of this response by accident rather than by rule.
        """
        return {"devices": [client.as_listing() for client in store.devices]}

    @app.delete("/api/clients/{identifier}", dependencies=[Depends(require_phrase)])
    async def revoke_device(identifier: str) -> JSONResponse:
        if not store.revoke(identifier):
            raise HTTPException(status_code=404, detail="no such live device")
        LOGGER.info("revoked %s", identifier)
        activity.record(
            device=itself.identifier, actor=identifier,
            action="revoke", outcome="revoked",
        )
        return JSONResponse(status_code=200, content={"revoked": identifier})

    # -- administration ----------------------------------------------------

    def known_devices() -> dict[str, dict]:
        """How each id describes itself, for the activity log.

        Built from the catalogue rather than from a literal, so a door
        added to config appears in the history without a second edit. The
        bridge is in here too and is not a device - it is what enrolments
        and revocations are filed against, and they need a name as much as
        a press does.
        """
        known = {
            device.identifier: device.identify() for device in catalogue.devices
        }
        known[itself.identifier] = itself.identify()
        return known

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

    @app.get(ADMIN_PATH, response_class=HTMLResponse)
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

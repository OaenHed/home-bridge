"""One-time setup: retrieve the Meross account key the LAN protocol needs.

Every local message is signed with a key that is issued per Meross account.
It is fetched from Meross's cloud exactly once, written into config.toml,
and after that the bridge never contacts Meross again.

Rather than hand-roll Meross's cloud login - which is undocumented, changes
between regions, and cannot be tested here - this leans on the maintained
`meross-iot` package. It is needed only for this command, which is why it is
not in requirements.txt.

Verified against meross-iot 0.4.10.4. The surface is small but it has moved
between releases, so credentials and device fields are read defensively:
`cloud_credentials` is a property in 0.4.x (it was a method in older
releases), and device objects are read through `to_dict()` because that is
the one accessor guaranteed to exist.
"""

from __future__ import annotations

import asyncio
import getpass

CLOUD_REGIONS = {
    "us": "https://iotx-us.meross.com",
    "eu": "https://iotx-eu.meross.com",
    "ap": "https://iotx-ap.meross.com",
}

# Should never be seen: meross-iot is in requirements.txt and the deploy
# installs it. It survives for somebody running from a checkout they
# assembled by hand.
_MISSING_DEPENDENCY = (
    "The Meross cloud login needs the meross-iot package, which this "
    "install does not have. Redeploy, or: pip install meross-iot"
)


def _read_key(client) -> str | None:
    """`cloud_credentials` is a property in 0.4.x, a method in older ones."""
    credentials = getattr(client, "cloud_credentials", None)
    if callable(credentials):
        credentials = credentials()
    if credentials is None:
        getter = getattr(client, "get_cloud_credentials", None)
        if callable(getter):
            credentials = getter()
    if credentials is None:
        return None
    return getattr(credentials, "key", None)


def _describe(device) -> dict:
    """Device fields have been renamed between releases; to_dict has not."""
    try:
        raw = device.to_dict()
    except Exception:
        raw = {}

    def pick(*names: str) -> str:
        for name in names:
            value = raw.get(name) or getattr(device, name, None)
            if value:
                return str(value)
        return "?"

    return {
        "name": pick("devName", "dev_name", "name"),
        "type": pick("deviceType", "device_type", "type"),
        "uuid": pick("uuid"),
    }


class KeyFetchError(Exception):
    """The account could not be read. Safe to show; never carries the
    password, which is not repeated anywhere once it has been used."""


async def account_details(
    email: str, password: str, region: str = "us"
) -> tuple[str, list[dict]]:
    """Log in to Meross's cloud and read the account key and its devices.

    Shared by the CLI and by the admin page's fetch button, so there is
    one implementation of a login rather than two that drift. It returns
    rather than prints, which is what made it shareable.

    **The password is used and dropped.** It is never stored, never
    logged, and never put in an exception message - an error that echoed
    a credential would end up in a journal somebody later pastes into a
    bug report.
    """
    if not email or not password:
        raise KeyFetchError("email and password are both required")

    # No region asked for, by default. Meross runs three clouds and an
    # account lives on exactly one of them, which is a thing nobody
    # knows about their own account - so the three are tried in turn
    # rather than made into a question with a wrong answer available.
    # A named region short-circuits it.
    if region:
        if region.lower() not in CLOUD_REGIONS:
            raise KeyFetchError(
                f"unknown region {region!r} - choose one of: "
                + ", ".join(CLOUD_REGIONS)
            )
        wanted = [CLOUD_REGIONS[region.lower()]]
    else:
        wanted = list(CLOUD_REGIONS.values())

    try:
        from meross_iot.http_api import MerossHttpClient
    except ImportError:
        raise KeyFetchError(_MISSING_DEPENDENCY) from None

    client = None
    for api_base_url in wanted:
        try:
            client = await MerossHttpClient.async_from_user_password(
                api_base_url=api_base_url, email=email, password=password
            )
            break
        except TypeError:
            # Older releases did not take api_base_url.
            client = await MerossHttpClient.async_from_user_password(
                email=email, password=password
            )
            break
        except Exception:
            # Wrong cloud for this account, or wrong credentials. Either
            # way the next one is worth trying; only the last failure is
            # worth reporting.
            continue

    if client is None:
        # Deliberately not the underlying exception text, which some
        # versions build by echoing the request back at you - password
        # included.
        raise KeyFetchError(
            "Meross would not accept that login. Check the email address "
            "and password you use in the Meross app."
        )

    try:
        key = _read_key(client)
        if not key:
            raise KeyFetchError(
                "Logged in, but could not read the account key from this "
                "version of meross-iot."
            )
        devices = [_describe(device) for device in await client.async_list_devices()]
        return key, devices
    finally:
        try:
            await client.async_logout()
        except Exception:
            pass


async def _fetch(email: str, password: str, region: str, show_key: bool) -> int:
    """The command-line face of account_details: print what it returns."""
    try:
        key, devices = await account_details(email, password, region)
    except KeyFetchError as problem:
        print(problem)
        return 2

    # Openers first when there are any; everything on the account when
    # there are not, because "no MSG100 found" is a result worth seeing
    # rather than an empty list.
    garages = [d for d in devices if "msg" in d["type"].lower()]

    print()
    if show_key:
        print("Meross account key - this is a SECRET, treat it like a password:")
        print(f'    device_key = "{key}"')
    else:
        # Off by default: a run that only needed a uuid should not put
        # the one real credential into scrollback. --show-key asks for it.
        print("Meross account key: found (pass --show-key to print it)")
    print()

    print("Devices on the account:")
    for device in garages or devices:
        print(f'    {device["name"]}   type={device["type"]}')
        print(f'        device_uuid = "{device["uuid"]}"')

    print()
    print("Add the device on the admin page - its Devices found popup can")
    print("fetch this key for you, so there is usually nothing to copy.")
    return 0


def run_fetch_key(region: str, show_key: bool = False) -> int:
    if region.lower() not in CLOUD_REGIONS:
        print(f"unknown region '{region}' - choose one of: {', '.join(CLOUD_REGIONS)}")
        return 2

    email = input("Meross account email: ").strip()
    password = getpass.getpass("Meross account password: ")
    if not email or not password:
        print("email and password are both required")
        return 2

    return asyncio.run(_fetch(email, password, region, show_key))

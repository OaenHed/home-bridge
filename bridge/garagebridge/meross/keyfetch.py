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

_MISSING_DEPENDENCY = (
    "fetch-key needs the meross-iot package, which is only used for this "
    "one-time step:\n\n    pip install meross-iot\n"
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


async def _fetch(email: str, password: str, api_base_url: str, show_key: bool) -> int:
    try:
        from meross_iot.http_api import MerossHttpClient
    except ImportError:
        print(_MISSING_DEPENDENCY)
        return 2

    try:
        client = await MerossHttpClient.async_from_user_password(
            api_base_url=api_base_url, email=email, password=password
        )
    except TypeError:
        # Older releases did not take api_base_url.
        client = await MerossHttpClient.async_from_user_password(
            email=email, password=password
        )

    try:
        key = _read_key(client)
        if not key:
            print("Logged in, but could not read the account key from this "
                  "version of meross-iot. Report the version and this message.")
            return 1

        devices = [_describe(d) for d in await client.async_list_devices()]
        garages = [d for d in devices if "msg" in d["type"].lower()]

        print("\nMeross account key - this is a SECRET, treat it like a password:")
        print(f'    device_key = "{key}"\n')

        print("Devices on the account:")
        for device in garages or devices:
            print(f'    {device["name"]}   type={device["type"]}')
            print(f'        device_uuid = "{device["uuid"]}"')

        print(
            "\nPut the key and the MSG100's uuid into config.toml alongside "
            "its LAN address.\nGive the device a DHCP reservation first - if "
            "its address moves, the bridge stops working."
        )
        return 0
    finally:
        try:
            await client.async_logout()
        except Exception:
            pass


def run_fetch_key(region: str, show_key: bool = False) -> int:
    api_base_url = CLOUD_REGIONS.get(region.lower())
    if api_base_url is None:
        print(f"unknown region '{region}' - choose one of: {', '.join(CLOUD_REGIONS)}")
        return 2

    email = input("Meross account email: ").strip()
    password = getpass.getpass("Meross account password: ")
    if not email or not password:
        print("email and password are both required")
        return 2

    return asyncio.run(_fetch(email, password, api_base_url, show_key))

package com.bradallan.garagedoor.net

/**
 * Every path this app asks a bridge for, in one readable place.
 *
 * They used to be string literals at the call sites, which is how the
 * client spent several days calling `/api/devices` to enrol after the
 * bridge had renamed that route to `/api/clients` and given the old name
 * to something else entirely. Nothing failed to compile, nothing failed
 * a test, and the symptom - "enrolment refused" - pointed at the network
 * rather than at a path.
 *
 * Gathering them here is half the fix. The other half is
 * `bridge/tests/test_client_routes.py`, which reads the templates below
 * and asserts the bridge actually declares each one. Rename a route on
 * the bridge and that test fails, naming the path, before anybody
 * installs anything.
 *
 * The `{id}` is a placeholder in the TEMPLATE only - the contract test
 * compares shapes, so it does not matter that FastAPI spells the same
 * parameter `{identifier}`.
 */
object BridgeRoutes {

    /**
     * Does the bridge answer at all.
     *
     * No credential, which is what makes it usable as a presence signal:
     * being able to reach this on a LAN address means being at the
     * house, and nothing else this app can ask is both that cheap and
     * that free of permissions. See net.Presence.
     */
    const val HEALTH = "/api/health"

    /** Everything this bridge controls. Readable by any enrolled client. */
    const val DEVICES = "/api/devices"

    /** One door's state. */
    const val DOOR = "/api/door/{id}"

    /** One pulse at one door. */
    const val DOOR_PRESS = "/api/door/{id}/press"

    /**
     * Becoming a client: asking for a token of this device's own.
     *
     * CLIENTS, not devices. A client is a thing holding a token - this
     * car, that phone - and a device is a thing in the garage.
     */
    const val CLIENTS = "/api/clients"

    /** A fresh token for a client that already holds one. */
    const val CLIENTS_ROTATE = "/api/clients/rotate"

    fun door(deviceId: String): String = DOOR.replace(ID, deviceId)

    fun press(deviceId: String): String = DOOR_PRESS.replace(ID, deviceId)

    private const val ID = "{id}"
}

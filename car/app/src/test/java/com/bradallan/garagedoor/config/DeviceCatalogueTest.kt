package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.net.DeviceDirectory
import com.bradallan.garagedoor.net.DirectoryResult
import com.bradallan.garagedoor.net.KnownDevice
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** A bridge that answers whatever the test chose. */
private class Saying(private var answer: DirectoryResult) : DeviceDirectory {
    var asked = 0
        private set

    override suspend fun list(): DirectoryResult {
        asked++
        return answer
    }

    fun nowSays(next: DirectoryResult) {
        answer = next
    }
}

private fun door(id: String, name: String) =
    KnownDevice(id = id, name = name, kind = "door", groupLabel = "Garage doors")

class DeviceCatalogueTest {

    @Test
    fun `an empty catalogue is what a fresh install has`() {
        val catalogue = DeviceCatalogue(Remembering(), Saying(DirectoryResult.Ok(emptyList())))

        assertTrue(catalogue.isEmpty)
        assertEquals(emptyList<KnownDevice>(), catalogue.devices)
    }

    @Test
    fun `what the bridge said is what comes back`() = runTest {
        val store = Remembering()
        val bridge = Saying(DirectoryResult.Ok(listOf(door("garage", "Garage"), door("right", "Right"))))
        val catalogue = DeviceCatalogue(store, bridge)

        catalogue.refresh()

        assertEquals(listOf("garage", "right"), catalogue.devices.map { it.id })
        assertEquals(listOf("Garage", "Right"), catalogue.devices.map { it.name })
    }

    @Test
    fun `the bridge's order is kept`() = runTest {
        val bridge = Saying(DirectoryResult.Ok(listOf(door("b", "B"), door("a", "A"))))
        val catalogue = DeviceCatalogue(Remembering(), bridge)

        catalogue.refresh()

        // Declared order, not alphabetical and not tidied. The slot the
        // owner puts each one in is a separate decision; this is only
        // the tie-break for a device nobody has moved.
        assertEquals(listOf("b", "a"), catalogue.devices.map { it.id })
    }

    @Test
    fun `an unreachable bridge costs nobody their buttons`() = runTest {
        val bridge = Saying(DirectoryResult.Ok(listOf(door("garage", "Garage"))))
        val catalogue = DeviceCatalogue(Remembering(), bridge)
        catalogue.refresh()

        bridge.nowSays(DirectoryResult.Unreachable("Can't reach the garage"))
        val answer = catalogue.refresh()

        // THE invariant. A car at the end of a driveway refreshes, fails,
        // and still has every tile it had a second ago - otherwise the
        // one place that cannot reach the bridge is also the place you
        // would have to be to get them back.
        assertTrue(answer is DirectoryResult.Unreachable)
        assertEquals(listOf("garage"), catalogue.devices.map { it.id })
    }

    @Test
    fun `a refusal changes nothing either`() = runTest {
        val bridge = Saying(DirectoryResult.Ok(listOf(door("garage", "Garage"))))
        val catalogue = DeviceCatalogue(Remembering(), bridge)
        catalogue.refresh()

        bridge.nowSays(DirectoryResult.Refused("Bridge rejected this app's token"))
        catalogue.refresh()

        assertEquals(listOf("garage"), catalogue.devices.map { it.id })
    }

    @Test
    fun `a bridge that now holds nothing empties the list`() = runTest {
        val bridge = Saying(DirectoryResult.Ok(listOf(door("garage", "Garage"))))
        val catalogue = DeviceCatalogue(Remembering(), bridge)
        catalogue.refresh()

        // Distinct from a failure on purpose: the bridge ANSWERED, and
        // said there is nothing. Somebody removed the last door on the
        // admin page, and a client holding on to it would offer a button
        // that presses something no longer there.
        bridge.nowSays(DirectoryResult.Ok(emptyList()))
        catalogue.refresh()

        assertTrue(catalogue.isEmpty)
    }

    @Test
    fun `an unreadable cache is empty rather than fatal`() {
        val store = Remembering()
        val catalogue = DeviceCatalogue(store, Saying(DirectoryResult.Ok(emptyList())))
        store.putText("section.catalogue", "")
        store.corrupt("section.catalogue")

        // A cache is a cache. Refreshing is one button away, and
        // crashing the app over a cached list would be a far worse
        // answer than showing none.
        assertEquals(emptyList<KnownDevice>(), catalogue.devices)
    }

    @Test
    fun `it is kept with the bridge, not with any device`() = runTest {
        val store = Remembering()
        val catalogue = DeviceCatalogue(store, Saying(DirectoryResult.Ok(listOf(door("garage", "Garage")))))

        catalogue.refresh()

        // Under the section's prefix: the list belongs to the bridge, and
        // a key under a device's id would vanish with that device.
        assertEquals(setOf("section.catalogue"), store.keys)
    }
}

class DeviceKindsTest {

    @Test
    fun `a family this build cannot drive is left out rather than guessed at`() {
        val kinds = DeviceKinds(emptyList())

        // A bridge is allowed to be newer than the app. A camera arriving
        // here is not an error and must not be a crash; the honest answer
        // is no button, said once in the trace.
        assertEquals(null, kinds.configure(KnownDevice("porch", "Porch", "camera"), 0))
    }
}

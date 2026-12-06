package com.bradallan.garagedoor.config

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The edge of a fence, which is where every geofence bug lives.
 *
 * A fix is a circle rather than a point, so a device standing still on
 * the boundary reports positions on both sides of it. Everything here
 * is about not turning that into a stream of arrivals.
 */
class FenceTest {

    // Somewhere in the documentation range of the map: a flat suburb,
    // chosen so the arithmetic is checkable by hand and no real address
    // appears in a test file.
    private val home = Place(43.9000, -79.0000)

    /** North by [metres], near enough at this latitude. */
    private fun north(metres: Double) =
        Place(home.latitude + metres / 111_320.0, home.longitude)

    @Test
    fun `distance is right to within a metre over a hundred`() {
        assertEquals(100.0, home.metresTo(north(100.0)), 1.0)
    }

    @Test
    fun `the first fix is never a crossing`() {
        val fence = Fence(home, radiusMetres = 50)

        // Somebody who has been at home all day opens the app. They did
        // not just arrive, and saying they did would be the first thing
        // this feature ever got wrong.
        assertNull(fence.sees(home, accuracyMetres = 5f))
        assertEquals(true, fence.inside)
    }

    @Test
    fun `arriving is a crossing, not a position`() {
        val fence = Fence(home, radiusMetres = 50)

        assertNull(fence.sees(north(200.0), 5f))       // established: away
        assertEquals(Crossing.ARRIVED, fence.sees(home, 5f))
        // Still inside, and still not arriving. The press offered on
        // arrival must not be offered again every second afterwards.
        assertNull(fence.sees(home, 5f))
    }

    @Test
    fun `leaving is reported too`() {
        val fence = Fence(home, radiusMetres = 50)
        fence.sees(home, 5f)

        assertEquals(Crossing.LEFT, fence.sees(north(200.0), 5f))
    }

    @Test
    fun `a fix that straddles the line says nothing at all`() {
        val fence = Fence(home, radiusMetres = 50)
        fence.sees(north(200.0), 5f)                    // away

        // 45m out, give or take 20m: could be either side.
        assertNull(fence.sees(north(45.0), 20f))
        // And it has not quietly changed its mind about where we were.
        assertEquals(false, fence.inside)
    }

    @Test
    fun `standing on the boundary does not produce a stream of arrivals`() {
        val fence = Fence(home, radiusMetres = 50)
        fence.sees(north(200.0), 5f)

        // The thing a naive distance test gets wrong: one person, one
        // spot, fixes landing either side of the line.
        val crossings = listOf(48.0, 52.0, 49.0, 51.0, 50.0)
            .mapNotNull { fence.sees(north(it), 8f) }

        assertTrue("every one of these straddles the edge", crossings.isEmpty())
    }

    @Test
    fun `a fix vaguer than the fence teaches it nothing`() {
        val fence = Fence(home, radiusMetres = 50)

        // Indoors on wifi positioning: 60m of error against a 50m
        // circle. There is no answer in that, and inventing one is how
        // a door gets offered to somebody two streets away.
        assertNull(fence.sees(home, accuracyMetres = 60f))
        assertNull(fence.inside)
    }

    @Test
    fun `arriving needs the whole circle inside`() {
        val fence = Fence(home, radiusMetres = 50)
        fence.sees(north(200.0), 5f)

        assertNull(fence.sees(north(30.0), 25f))        // 30 +/- 25: unsure
        assertEquals(Crossing.ARRIVED, fence.sees(north(30.0), 15f))
    }

    @Test
    fun `an edited fence forgets which side it was on`() {
        val fence = Fence(home, radiusMetres = 50)
        fence.sees(home, 5f)

        fence.forget()

        assertNull(fence.inside)
        assertNull("the next fix re-establishes, it does not arrive", fence.sees(home, 5f))
    }
}

class PlaceTest {

    @Test
    fun `a stored place round-trips`() {
        val place = Place(43.9, -79.0)

        assertEquals(place, Place.from(place.stored()))
    }

    @Test
    fun `nonsense is null rather than zero`() {
        // (0, 0) is a real place in the Gulf of Guinea, and a parser
        // that returns it for unreadable input builds a fence there.
        for (bad in listOf("", "43.9", "43.9,", "here", "43.9,-79.0,12", "91,0", "0,181")) {
            assertNull("'$bad' should not parse", Place.from(bad))
        }
    }

    @Test
    fun `zero is a legitimate coordinate and is kept`() {
        assertEquals(Place(0.0, 0.0), Place.from("0,0"))
    }
}

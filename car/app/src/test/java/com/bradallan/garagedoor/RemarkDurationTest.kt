package com.bradallan.garagedoor

import com.bradallan.garagedoor.ui.CarSurface
import com.bradallan.garagedoor.ui.PhoneSurface
import com.bradallan.garagedoor.ui.Toast
import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * How long the status line holds what it is saying.
 *
 * The surface owns it, because the surface already owns how tall that
 * line is and what size it is set in. It took three wrong homes to get
 * there: a flat constant in the tile that faded every remark after four
 * seconds whatever it was; then inside the bridge's own Interruption,
 * where a value object describing a door reached into how a screen
 * renders; then on the section, which needs a Context and so could never
 * have been tested.
 *
 * The rule underneath: a speaker ASKS, the line GRANTS. They are not the
 * same number. An offer valid for two minutes is the bridge's business
 * and does not entitle the words to sit there for two minutes.
 */
class RemarkDurationTest {

    private fun offer(millis: Long) = Toast("garage", "Push again to close", millis)

    @Test
    fun `a greedy remark is capped`() {
        // 117 seconds is what the recovery offer asked for when it was
        // tied to the confirm window. It read as a frozen screen.
        assertEquals(6_000L, CarSurface().remarkMillis(offer(117_000L)))
        assertEquals(6_000L, PhoneSurface().remarkMillis(offer(117_000L)))
    }

    @Test
    fun `a brief remark gets exactly what it asked for`() {
        val nudge = Toast("garage", "Holding. Wait for it to release", 1_500L)
        assertEquals(1_500L, CarSurface().remarkMillis(nudge))
    }

    @Test
    fun `nothing to say gets the default glance`() {
        assertEquals(4_000L, CarSurface().remarkMillis(null))
    }

    @Test
    fun `both surfaces agree until one has a reason not to`() {
        val asked = offer(2_000L)
        assertEquals(
            CarSurface().remarkMillis(asked),
            PhoneSurface().remarkMillis(asked)
        )
    }
}

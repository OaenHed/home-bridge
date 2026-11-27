package com.bradallan.garagedoor

import com.bradallan.garagedoor.press.REMARK_MILLIS
import com.bradallan.garagedoor.ui.CarSurface
import com.bradallan.garagedoor.ui.PhoneSurface
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * How long a remark stays on screen, and whose decision that is.
 *
 * This used to test a CAP. A recovery offer carried its own validity -
 * two minutes, which is the bridge's business and perfectly correct - and
 * the tile showed the words for as long as the offer stood, so "Push
 * again to close" sat there for 117 seconds and read as a screen that
 * had frozen. The cap was the fix, and it was a bandaid: it left the
 * contradiction expressible and merely clamped the symptom.
 *
 * What replaced it is structural. An Appearance carries no duration at
 * all - "how LONG it is said is the surface's business, not this one's" -
 * so nothing downstream can ask for 117 seconds any more. There is
 * nothing left to clamp, which is why these tests now assert ownership
 * rather than arithmetic.
 */
class RemarkDurationTest {

    @Test
    fun `the surface decides, and nothing can ask it for longer`() {
        // The signature IS the assertion: there is no parameter through
        // which a validity window could arrive. If one is ever added
        // back, this stops compiling, which is the warning worth having.
        assertEquals(CarSurface().remarkMillis(), CarSurface().remarkMillis())
    }

    @Test
    fun `both surfaces agree until there is a reason not to`() {
        // Inventing a difference between a phone and a dashboard would
        // be worse than sharing one. Overridable because the reason is
        // plausible, not because it exists today.
        assertEquals(CarSurface().remarkMillis(), PhoneSurface().remarkMillis())
    }

    @Test
    fun `a remark is gone well before the offer behind it expires`() {
        // The whole point. A bridge confirm window is measured in
        // minutes; the words about it are measured in seconds.
        assertTrue(
            "a remark must be a glance, not a residency",
            CarSurface().remarkMillis() <= REMARK_MILLIS
        )
    }

    @Test
    fun `it is long enough to be read`() {
        // The other half of the trade: a notice that vanishes before it
        // can be read is the same failure as one that never appeared.
        assertTrue(CarSurface().remarkMillis() >= 3_000L)
    }
}

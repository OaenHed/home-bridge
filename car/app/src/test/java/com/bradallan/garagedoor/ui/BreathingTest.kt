package com.bradallan.garagedoor.ui

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * One operation is one breath, and this is what says so.
 *
 * WHY IT EXISTS. A press is drawn as a sequence of looks - grey while
 * the open guard holds the control, then orange for the traverse - and
 * those two are drawn by two different Press objects, the second of
 * which takes over mid-breath. The worry that prompted the guard's
 * breath in the first place was that the handover would be visible: the
 * successor starting a breath of its own, so the glyph jumps from
 * whatever dimness the guard had reached back to full brightness.
 *
 * It does not, and the reason is structural rather than arranged.
 * Nothing about the breath lives in a Press. The routines state a
 * MOTION on a canvas; ControlTile.alphaFor branches on that motion and
 * on nothing else, so two consecutive breathing looks land in the same
 * composition group and the animation in it is never recreated. There
 * is no phase to hand from one routine to the next because nothing
 * stopped - which is why interrupt() takes no such argument, and must
 * not: a phase threaded through the objects would put the view's clock
 * inside them, and one canvas per device exists precisely so that the
 * screen does not follow object identity. See Canvas and Press.
 *
 * Both halves of that are easy to break from a long way away, and
 * neither breaks loudly - the app keeps working and the breath just
 * stutters once per press, which nobody writes a bug report about. So
 * the checkable part becomes a test. It reads source, which is unusual
 * here but not unprecedented: OnePlaceDrawsADeviceTest and the bridge's
 * route contract test do the same, for constraints that live between
 * files rather than inside one.
 *
 * The other half - that the guard asks for a breath at all, and that a
 * failed press does not - is behaviour, and lives in PulsingTest.
 */
class BreathingTest {

    /** Relative to the module, which is where Gradle runs a unit test from. */
    private val tile = File("src/main/java/com/bradallan/garagedoor/ui/ControlTile.kt")

    private fun source(): String {
        assertTrue(
            "the tile moved - this test is pointed at ${tile.absolutePath}",
            tile.isFile
        )
        return tile.readText()
    }

    @Test
    fun `the breath has exactly one call site`() {
        val text = source()
        val calls = Regex("""\bbreathing\(\)""").findAll(text).count()

        // One declaration, one call. Two calls would be two independent
        // animations in two composition groups, and a look that moved
        // between them would restart the breath at full - exactly the
        // jump this whole arrangement avoids.
        assertEquals(
            "breathing() must be declared once and called once - see the class note",
            2,
            calls
        )
    }

    @Test
    fun `the motion alone decides how hard the glyph shows`() {
        val text = source()

        // Taking a Motion rather than an Appearance is the whole
        // guarantee. Hand this the look and the branch starts depending
        // on the colour and the caption too, and every redraw during an
        // operation - the guard gaining the door's words, the traverse
        // turning orange - becomes a reason to start a new breath.
        assertTrue(
            "alphaFor must branch on the motion, not on the whole look - " +
                "see the class note",
            text.contains("private fun alphaFor(motion: Motion): Float")
        )
    }

    @Test
    fun `no Press decides where in a breath it is`() {
        // The design question this test's note answers, pinned so that
        // nobody re-opens it by adding the parameter. Appearance carries
        // a Motion and that is all it carries about movement: no phase,
        // no elapsed time, no start instant. A routine says "working";
        // how far through working looks is the surface's business.
        val appearance = File(
            "src/main/java/com/bradallan/garagedoor/press/Appearance.kt"
        ).readText()

        val leaked = listOf("phase", "Phase", "breathMillis", "startedAt", "elapsed")
            .filter { appearance.contains(it) }

        assertEquals(
            "an Appearance states a motion and nothing about its timing - " +
                "a Press that could say where in a breath it was would be " +
                "holding the view's clock. See the class note",
            emptyList<String>(),
            leaked
        )
    }
}

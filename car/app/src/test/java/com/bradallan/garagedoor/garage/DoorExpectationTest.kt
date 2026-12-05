package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.FakeBridge
import com.bradallan.garagedoor.MainDispatcherRule
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Motion
import com.bradallan.garagedoor.press.Press
import com.bradallan.garagedoor.press.Reply
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * docs/DoorExpectation.xlsx, as executable rows.
 *
 * One test per row of the Press Response sheet, named for it, so a
 * failure points at a line of the spec rather than at an opinion. The
 * sheet is the argument; this is the part that cannot drift from it.
 *
 * The principle every row derives from, and the thing to reason from
 * when a new case turns up:
 *
 *     A control never acts on something the user could not have
 *     anticipated, and says so whenever something unanticipated happens.
 *
 * Durations come from the Configured Durations sheet. They are repeated
 * here as the spec's numbers, deliberately NOT imported from the
 * production constants - a test that reads the same constant it is
 * checking proves only that a variable equals itself.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class DoorExpectationTest {

    @get:Rule
    val dispatcher = MainDispatcherRule()

    private val UP = 12_000L
    private val DOWN = 11_000L
    private val BLOCK_PRESS_ON_OPEN = 2_000L
    private val BLOCK_PRESS_ON_WARN = 3_000L
    private val SETTLE_MARGIN = 1_500L

    private class Recorder : Canvas {
        val shown = mutableListOf<Appearance>()
        override fun show(look: Appearance) {
            shown += look
        }

        fun last() = shown.last()
        fun captions() = shown.mapNotNull { it.caption }
    }

    private class Opener(
        var onPulse: Reply<Pulsed>,
        var onLook: Reply<DoorStatus> = Reply.Unreachable("not asked")
    ) : OpenerController {
        override val name = "the test garage"
        val asked = mutableListOf<Pulse>()
        var looks = 0

        override suspend fun look(): Reply<DoorStatus> {
            looks++
            return onLook
        }

        override suspend fun pulse(pulse: Pulse): Reply<Pulsed> {
            asked += pulse
            return onPulse
        }
    }

    /** A press of a door the client believes is [believed]. */
    private fun pressing(
        opener: Opener,
        canvas: Canvas,
        believed: DoorStatus?,
        assumeClosed: Boolean = true
    ): Press {
        val pulses = Pulses(assumeClosed = assumeClosed)
        return Pulsing(
            canvas, opener, DoorLook(), pulses, pulses.next(believed),
            BLOCK_PRESS_ON_WARN
        )
    }

    // -- A: client and bridge agree, door at rest -------------------------

    @Test
    fun `A1 - open from shut greys for the guard, then shows it travelling`() = runTest {
        val canvas = Recorder()
        val opener = Opener(Reply.Ok(Pulsed.Moved(FakeBridge.opening())), Reply.Ok(FakeBridge.open()))

        val run = launch { pressing(opener, canvas, FakeBridge.closed()).interrupt() }
        runCurrent()

        assertEquals("the guard is asked for", 2.0, opener.asked.single().openGuardSeconds, 0.001)
        assertTrue(
            "every frame before the guard ends is grey and unpressable",
            canvas.shown.all { it.colour == R.color.polestar_disabled && !it.pressable }
        )

        advanceTimeBy(BLOCK_PRESS_ON_OPEN + 100)
        runCurrent()
        assertEquals(R.color.polestar_accent, canvas.last().colour)
        assertEquals(Motion.BREATHING, canvas.last().motion)
        assertEquals("Opening...", canvas.last().caption)
        assertTrue("and pressable again, so it can be stopped", canvas.last().pressable)

        advanceTimeBy(UP + SETTLE_MARGIN + 500)
        runCurrent()
        run.join()
        assertEquals("settles ORANGE", R.color.polestar_accent, canvas.last().colour)
        assertEquals("Open", canvas.last().caption)
    }

    @Test
    fun `A2 - close from open asks for no guard and settles white`() = runTest {
        val canvas = Recorder()
        val opener = Opener(Reply.Ok(Pulsed.Moved(FakeBridge.closing())), Reply.Ok(FakeBridge.closed()))

        val run = launch { pressing(opener, canvas, FakeBridge.open()).interrupt() }
        runCurrent()

        assertEquals("no guard - already off the floor", 0.0, opener.asked.single().openGuardSeconds, 0.001)
        assertTrue("and never grey", canvas.shown.none { it.colour == R.color.polestar_disabled })

        advanceTimeBy(DOWN + SETTLE_MARGIN + 500)
        runCurrent()
        run.join()
        assertEquals("settles WHITE", R.color.polestar_icon, canvas.last().colour)
        assertEquals("Closed", canvas.last().caption)
    }

    // -- B: the client is stale and the bridge corrects it ----------------

    @Test
    fun `B1 - a press at a door already open is corrected, and nothing moves`() = runTest {
        val canvas = Recorder()
        val opener = Opener(
            Reply.Ok(
                Pulsed.Interrupted(
                    door = FakeBridge.open(), because = "Already open",
                    offer = "Push again to close", standsForSeconds = 120.0
                )
            )
        )

        val run = launch { pressing(opener, canvas, FakeBridge.closed()).interrupt() }
        runCurrent()

        val flash = canvas.last()
        assertEquals("yellow", R.color.polestar_warning, flash.colour)
        assertEquals("and BLINKING - it must catch somebody looking away", Motion.BLINKING, flash.motion)
        assertEquals("Already open", flash.caption)

        advanceTimeBy(BLOCK_PRESS_ON_WARN + 100)
        runCurrent()
        run.join()
        assertEquals("then the offer", "Push again to close", canvas.last().caption)
        assertEquals("settles ORANGE", R.color.polestar_accent, canvas.last().colour)
        assertTrue("pressable, so the second press can land", canvas.last().pressable)
    }

    @Test
    fun `B2 - a press at a door already closed is corrected the other way`() = runTest {
        val canvas = Recorder()
        val opener = Opener(
            Reply.Ok(
                Pulsed.Interrupted(
                    door = FakeBridge.closed(), because = "Already closed",
                    offer = "Push again to open", standsForSeconds = 120.0
                )
            )
        )

        val run = launch { pressing(opener, canvas, FakeBridge.open()).interrupt() }
        advanceTimeBy(BLOCK_PRESS_ON_WARN + 100)
        runCurrent()
        run.join()

        assertEquals("Push again to open", canvas.last().caption)
        assertEquals("settles WHITE", R.color.polestar_icon, canvas.last().colour)
    }

    // -- C: pressed while the door is moving ------------------------------

    @Test
    fun `C1 - a press while opening declares stop`() = runTest {
        val canvas = Recorder()
        val opener = Opener(Reply.Ok(Pulsed.Moved(FakeBridge.stopped(wasOpening = true))))

        val run = launch { pressing(opener, canvas, FakeBridge.opening()).interrupt() }
        advanceUntilIdle()
        run.join()

        assertEquals("stop", opener.asked.single().intent)
        assertEquals("settles YELLOW - head height, the roof is in play", R.color.polestar_warning, canvas.last().colour)
        assertEquals("Stopped partway", canvas.last().caption)
    }

    @Test
    fun `C2 - a press while closing declares stop`() = runTest {
        val canvas = Recorder()
        val opener = Opener(Reply.Ok(Pulsed.Moved(FakeBridge.stopped(wasOpening = false))))

        val run = launch { pressing(opener, canvas, FakeBridge.closing()).interrupt() }
        advanceUntilIdle()
        run.join()

        assertEquals("stop", opener.asked.single().intent)
        assertEquals(R.color.polestar_warning, canvas.last().colour)
    }

    @Test
    fun `C3 - a stop arriving after the door settled is corrected, not obeyed`() = runTest {
        // The animation overran. The user expected a stop; it had already
        // finished. Nothing moves - they did not ask to close - but they
        // are told, and offered what a second press would really do.
        val canvas = Recorder()
        val opener = Opener(
            Reply.Ok(
                Pulsed.Interrupted(
                    door = FakeBridge.open(), because = "Already open",
                    offer = "Push again to close", standsForSeconds = 120.0
                )
            )
        )

        val run = launch { pressing(opener, canvas, FakeBridge.opening()).interrupt() }
        runCurrent()
        assertEquals("stop", opener.asked.single().intent)
        assertEquals(Motion.BLINKING, canvas.last().motion)

        advanceTimeBy(BLOCK_PRESS_ON_WARN + 100)
        runCurrent()
        run.join()
        assertEquals("Push again to close", canvas.last().caption)
    }

    // -- D: stopped partway -----------------------------------------------

    @Test
    fun `D1 - stopped on the way up, the next press closes`() = runTest {
        val canvas = Recorder()
        val opener = Opener(Reply.Ok(Pulsed.Moved(FakeBridge.closing())), Reply.Ok(FakeBridge.closed()))

        val run = launch {
            pressing(opener, canvas, FakeBridge.stopped(wasOpening = true)).interrupt()
        }
        runCurrent()

        assertEquals("close", opener.asked.single().intent)
        assertEquals("no guard - off the floor", 0.0, opener.asked.single().openGuardSeconds, 0.001)

        advanceUntilIdle()
        run.join()
        assertEquals(R.color.polestar_icon, canvas.last().colour)
    }

    @Test
    fun `D2 - stopped on the way down, the next press opens WITHOUT the guard`() = runTest {
        // The exception the owner specified: the hazard is reversing a
        // door a few inches off the floor, and this one is already up.
        val canvas = Recorder()
        val opener = Opener(Reply.Ok(Pulsed.Moved(FakeBridge.opening())), Reply.Ok(FakeBridge.open()))

        val run = launch {
            pressing(opener, canvas, FakeBridge.stopped(wasOpening = false)).interrupt()
        }
        runCurrent()

        assertEquals("open", opener.asked.single().intent)
        assertEquals("NO guard", 0.0, opener.asked.single().openGuardSeconds, 0.001)
        assertTrue("and no grey window at all", canvas.shown.none { it.colour == R.color.polestar_disabled })

        advanceUntilIdle()
        run.join()
    }

    // -- E: somebody else is mid-press ------------------------------------

    @Test
    fun `E1 - a hold opened by another device flashes, then greys for what is left`() = runTest {
        val canvas = Recorder()
        val opener = Opener(
            Reply.Ok(
                Pulsed.Held(
                    door = FakeBridge.opening(), because = "Already open", secondsLeft = 2.0
                )
            )
        )

        val run = launch { pressing(opener, canvas, FakeBridge.closed()).interrupt() }
        runCurrent()

        val first = canvas.shown.last { it.caption != null }
        assertEquals("the reason leads", "Already open", first.caption)
        assertEquals(
            "UNEXPECTED - the user could not have known another phone pressed",
            Motion.BLINKING,
            first.motion
        )
        assertEquals("grey, because we are not acting", R.color.polestar_disabled, first.colour)
        assertFalse(first.pressable)

        advanceUntilIdle()
        run.join()
    }

    // -- F: the close did not complete ------------------------------------

    @Test
    fun `F1 - a close that did not complete flashes red`() = runTest {
        // closeFailed is discovered only by the SETTLE READ, never as the
        // immediate pulse reply: the bridge's pulse-time prediction is
        // always OPENING/CLOSING, and the fault only shows up once travel
        // and the grace period have elapsed with the switch still open.
        val canvas = Recorder()
        val opener = Opener(Reply.Ok(Pulsed.Moved(FakeBridge.closing())), Reply.Ok(FakeBridge.closeFailed()))

        val run = launch { pressing(opener, canvas, FakeBridge.open()).interrupt() }
        advanceUntilIdle()
        run.join()

        assertTrue(
            "red somewhere - the door is reporting a fault about itself",
            canvas.shown.any { it.colour == R.color.polestar_fault }
        )
        assertTrue(
            "and it flashes, because they may not have been watching it fail",
            canvas.shown.any { it.colour == R.color.polestar_fault && it.motion == Motion.BLINKING }
        )
        assertEquals("Close did not complete", canvas.last().caption)
    }

    @Test
    fun `F2 - pressing a failed close pulses with no premise, breathes yellow, and flashes where it landed`() =
        runTest {
            val canvas = Recorder()
            val opener = Opener(
                Reply.Ok(Pulsed.Moved(FakeBridge.moving())),
                Reply.Ok(FakeBridge.closed())
            )

            var after: Press? = null
            val run = launch {
                after = pressing(opener, canvas, FakeBridge.closeFailed(), assumeClosed = false)
                    .interrupt()
            }
            runCurrent()

            val sent = opener.asked.single()
            assertNull("no premise declared - responding to a red tile", sent.intent)
            assertEquals("already off the floor, so no open guard", 0.0, sent.openGuardSeconds, 0.001)
            assertEquals("no preliminary GET", 0, opener.looks)

            assertEquals("yellow while moving in an unpromised direction", R.color.polestar_warning, canvas.last().colour)
            assertEquals(Motion.BREATHING, canvas.last().motion)
            assertEquals("Moving...", canvas.last().caption)
            assertTrue("pressable so it can still be stopped", canvas.last().pressable)

            // End of traverse: one settle read, announced because neither we
            // nor the driver knew which way the opener would go.
            advanceTimeBy(UP + SETTLE_MARGIN + 100)
            runCurrent()
            assertEquals(1, opener.looks)
            assertEquals(R.color.polestar_icon, canvas.last().colour)
            assertEquals(Motion.BLINKING, canvas.last().motion)
            assertEquals("Closed", canvas.last().caption)

            advanceTimeBy(BLOCK_PRESS_ON_WARN + 100)
            runCurrent()
            run.join()

            assertEquals(R.color.polestar_icon, canvas.last().colour)
            assertEquals(Motion.STEADY, canvas.last().motion)
            assertEquals("Closed", canvas.last().caption)

            // And the next press is no longer trapped in GET - it offers open.
            opener.onPulse = Reply.Ok(Pulsed.Moved(FakeBridge.opening()))
            opener.onLook = Reply.Ok(FakeBridge.open())
            val nextRun = launch { after!!.interrupt() }
            runCurrent()
            assertEquals("open", opener.asked.last().intent)
            advanceUntilIdle()
            nextRun.join()
        }

    @Test
    fun `F2 - when the unpromised pulse opens instead of closing, it flashes orange Not closed`() =
        runTest {
            val canvas = Recorder()
            val opener = Opener(
                Reply.Ok(Pulsed.Moved(FakeBridge.moving())),
                Reply.Ok(FakeBridge.notClosed())
            )

            val run = launch {
                pressing(opener, canvas, FakeBridge.closeFailed(), assumeClosed = false).interrupt()
            }
            advanceTimeBy(UP + SETTLE_MARGIN + 100)
            runCurrent()

            assertEquals(R.color.polestar_accent, canvas.last().colour)
            assertEquals(Motion.BLINKING, canvas.last().motion)
            assertEquals("Not closed", canvas.last().caption)

            advanceTimeBy(BLOCK_PRESS_ON_WARN + 100)
            runCurrent()
            run.join()

            assertEquals(R.color.polestar_accent, canvas.last().colour)
            assertEquals(Motion.STEADY, canvas.last().motion)
            assertEquals("Not closed", canvas.last().caption)
        }

    // -- G: the opener is unreachable, but the bridge answers -------------

    @Test
    fun `G1 - an unreachable opener is GREY, never red`() = runTest {
        // Red is for a fault being REPORTED. Not being able to reach
        // something is not a fault it reported - it is us knowing nothing.
        val canvas = Recorder()
        val opener = Opener(
            Reply.Ok(Pulsed.Moved(FakeBridge.offline())),
            Reply.Ok(FakeBridge.offline())
        )

        val run = launch { pressing(opener, canvas, FakeBridge.closed()).interrupt() }
        advanceUntilIdle()
        run.join()

        assertEquals(
            "GREY - see Decisions Needed #2",
            R.color.polestar_disabled,
            canvas.last().colour
        )
        assertTrue(
            "never red",
            canvas.shown.none { it.colour == R.color.polestar_fault }
        )
    }

    // -- H: the bridge itself is unreachable -------------------------------

    @Test
    fun `H1 - nothing answered, so it stops drawing what it believed`() = runTest {
        val canvas = Recorder()
        val opener = Opener(Reply.Unreachable("Can't reach the garage. Press to try again"))

        val run = launch { pressing(opener, canvas, FakeBridge.closed()).interrupt() }
        runCurrent()

        assertEquals("flashes red - the press definitively failed", Motion.BLINKING, canvas.last().motion)
        assertEquals(R.color.polestar_fault, canvas.last().colour)

        advanceTimeBy(BLOCK_PRESS_ON_WARN + 100)
        runCurrent()
        run.join()

        assertEquals("then grey - we know nothing", R.color.polestar_disabled, canvas.last().colour)
        assertTrue("pressable, because pressing IS the retry", canvas.last().pressable)
    }

    // -- I: cold start, nothing known yet ----------------------------------

    @Test
    fun `I1 - assume-closed draws white and asks nobody`() = runTest {
        val canvas = Recorder()
        val opener = Opener(Reply.Unreachable("should never be called"))
        val pulses = Pulses(assumeClosed = true)
        val look = DoorLook()

        Assuming(canvas, opener, look, pulses, look.assumedShut(), BLOCK_PRESS_ON_WARN)
            .interrupt()

        assertEquals("the default, and it is silent", 0, opener.looks)
        assertEquals(0, opener.asked.size)
        assertEquals(R.color.polestar_icon, canvas.last().colour)
    }

    @Test
    fun `I2 - a failed startup read holds, then releases, with no flash`() = runTest {
        // Nothing was shown before this ran, so there is nothing the
        // owner could have anticipated wrongly - no flash, just a hold.
        val canvas = Recorder()
        val opener = Opener(
            Reply.Ok(Pulsed.Moved(FakeBridge.closed())),
            Reply.Unreachable("Can't reach the garage. Press to try again")
        )
        val pulses = Pulses(assumeClosed = false)
        val look = DoorLook()

        val run = launch {
            Looking(canvas, opener, look, pulses, BLOCK_PRESS_ON_WARN).interrupt()
        }
        runCurrent()

        assertEquals(1, opener.looks)
        assertFalse("locked while the reason is up", canvas.last().pressable)
        assertEquals(Motion.STEADY, canvas.last().motion)

        advanceTimeBy(BLOCK_PRESS_ON_WARN + 100)
        runCurrent()
        run.join()
        assertTrue("pressable once the hold ends - this IS the retry", canvas.last().pressable)
    }

    // -- J: a press that declares nothing ----------------------------------

    @Test
    fun `J1 - narrowed - a non-fault unknown action reads, never pulses`() = runTest {
        // NARROWED 2026-12-05: closeFailed moved to F2 so a red fault tile
        // can actually be cleared without walking out to the wall button.
        // Every non-fault state with ACTION_UNKNOWN still reads rather than
        // pulses (K1-K3).
        val canvas = Recorder()
        val opener = Opener(Reply.Ok(Pulsed.Moved(FakeBridge.opening())), Reply.Ok(FakeBridge.open()))
        val nonFaultUnknown = FakeBridge.stopped().copy(
            nextAction = DoorStatus.ACTION_UNKNOWN,
            direction = "none",
            actionLabel = "Press"
        )

        val run = launch {
            pressing(opener, canvas, nonFaultUnknown, assumeClosed = false).interrupt()
        }
        advanceUntilIdle()
        run.join()

        assertEquals("no pulse is sent", 0, opener.asked.size)
        assertEquals("a read happens instead", 1, opener.looks)
    }

    // -- K: pressing a control that declares no premise --------------------
    //
    // The mechanism behind J1's reversal. Nothing here is a wall-button
    // press at all: it is the moment the control notices it has no
    // premise to declare - no history and no assumption (cold start,
    // post-failure), or the bridge itself saying it will not promise a
    // direction - and reads rather than guesses.

    @Test
    fun `K1 - nothing known sends a read, never a pulse`() = runTest {
        val canvas = Recorder()
        val opener = Opener(Reply.Unreachable("should never be pulsed"), Reply.Ok(FakeBridge.closed()))

        val run = launch {
            pressing(opener, canvas, null, assumeClosed = false).interrupt()
        }
        advanceUntilIdle()
        run.join()

        // The fake answers with no delay, so the whole routine - grey,
        // then the read, then the announced outcome - runs inside one
        // scheduler step. The grey frame is still the FIRST thing drawn;
        // it is simply not the last, which is what a real round trip
        // through the bridge would also eventually overtake.
        assertEquals(
            "stays grey while it asks, before anything is known",
            R.color.polestar_disabled,
            canvas.shown.first().colour
        )
        assertEquals("no pulse is ever sent", 0, opener.asked.size)
        assertEquals("exactly one read", 1, opener.looks)
    }

    @Test
    fun `K2 - a read that fails flashes red, then settles grey and pressable`() = runTest {
        val canvas = Recorder()
        val opener = Opener(
            Reply.Unreachable("should never be pulsed"),
            Reply.Unreachable("Can't reach the garage. Press to try again")
        )

        val run = launch { pressing(opener, canvas, null, assumeClosed = false).interrupt() }
        runCurrent()

        assertEquals(R.color.polestar_fault, canvas.last().colour)
        assertEquals(Motion.BLINKING, canvas.last().motion)

        advanceTimeBy(BLOCK_PRESS_ON_WARN + 100)
        runCurrent()
        run.join()

        assertEquals(R.color.polestar_disabled, canvas.last().colour)
        assertTrue("pressing IS the retry", canvas.last().pressable)
    }

    @Test
    fun `K3 - a read that succeeds flashes the discovered state, then settles to it`() = runTest {
        // The user could not have anticipated this - that is the whole
        // reason the control read instead of guessing - so whatever it
        // discovers is, by definition, news.
        val canvas = Recorder()
        val opener = Opener(
            Reply.Unreachable("should never be pulsed"),
            Reply.Ok(FakeBridge.closed())
        )

        val run = launch { pressing(opener, canvas, null, assumeClosed = false).interrupt() }
        runCurrent()

        val flash = canvas.last()
        assertEquals("Closed", flash.caption)
        assertEquals(Motion.BLINKING, flash.motion)
        assertEquals(R.color.polestar_icon, flash.colour)

        advanceTimeBy(BLOCK_PRESS_ON_WARN + 100)
        runCurrent()
        run.join()

        assertEquals(Motion.STEADY, canvas.last().motion)
        assertEquals("Closed", canvas.last().caption)
    }
}

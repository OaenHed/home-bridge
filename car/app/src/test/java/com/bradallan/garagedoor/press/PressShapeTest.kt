package com.bradallan.garagedoor.press

import com.bradallan.garagedoor.MainDispatcherRule
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Rule
import org.junit.Test

/**
 * The shape, with no device and no network in it.
 *
 * What is pinned here is that the handler can be dumb - one line,
 * `current = current.interrupt()` - and that what ends up on screen does
 * not depend on which object the handler happens to be holding. If that
 * survives a routine interrupted halfway, it survives a door.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class PressShapeTest {

    @get:Rule
    val dispatcher = MainDispatcherRule()

    private val white = Appearance(colour = 1, caption = "Closed")
    private val orange = Appearance(colour = 2, motion = Motion.BREATHING, pressable = false)
    private val yellow = Appearance(colour = 3, motion = Motion.BLINKING, pressable = false)

    /** Records everything drawn, in order, so a whole routine is visible. */
    private class Recorder : Canvas {
        val shown = mutableListOf<Appearance>()
        override fun show(look: Appearance) {
            shown += look
        }

        fun colours(): List<Int> = shown.map { it.colour }
    }

    /**
     * A routine with a middle: says it is working, waits, then settles.
     * Stands in for "send it, wait for the answer, sit out the guard"
     * without needing either.
     */
    private class Working(
        private val canvas: Canvas,
        private val busy: Appearance,
        private val done: Appearance,
        private val takes: Long
    ) : Press {
        override suspend fun interrupt(): Press {
            canvas.show(busy)
            delay(takes)
            canvas.show(done)
            return AtRest(canvas, done, next = { error("not reached in this test") })
        }
    }

    @Test
    fun `the handler is one line and decides nothing`() = runTest {
        val canvas = Recorder()
        var current: Press = AtRest(canvas, white, next = { Working(canvas, orange, white, 1_000L) })

        val handled = launch { current = current.interrupt() }
        advanceTimeBy(1_100)
        runCurrent()
        handled.join()

        assertEquals("working, then settled", listOf(2, 1), canvas.colours())
    }

    @Test
    fun `the canvas shows the middle of a routine, not just its ends`() = runTest {
        val canvas = Recorder()
        val routine = Working(canvas, orange, white, 1_000L)

        val running = launch { routine.interrupt() }
        advanceTimeBy(500)
        runCurrent()

        assertEquals("busy while it works", listOf(2), canvas.colours())
        assertEquals(Motion.BREATHING, canvas.shown.last().motion)

        advanceTimeBy(600)
        runCurrent()
        running.join()

        assertEquals("settled at the end", listOf(2, 1), canvas.colours())
    }

    @Test
    fun `a press arriving mid-routine is what interrupt means`() = runTest {
        // The routine is still running when the second press lands. It
        // is not queued and the control is not deaf - the object decides
        // what to do and says so on the same canvas, which is why the
        // view never has to know a handover happened.
        val canvas = Recorder()
        val interrupted = object : Press {
            override suspend fun interrupt(): Press {
                canvas.show(yellow)
                return AtRest(canvas, white, next = { error("not reached") })
            }
        }
        val slow = object : Press {
            override suspend fun interrupt(): Press {
                canvas.show(orange)
                delay(10_000L)
                return AtRest(canvas, white, next = { error("not reached") })
            }
        }

        val first = launch { slow.interrupt() }
        advanceTimeBy(100)
        runCurrent()
        assertEquals("the slow routine is showing", listOf(2), canvas.colours())

        // Second press, while the first is still going.
        var current: Press? = null
        val second = launch { current = interrupted.interrupt() }
        runCurrent()
        second.join()

        assertEquals("answered immediately, on the same canvas", listOf(2, 3), canvas.colours())

        first.cancel()
    }

    @Test
    fun `a state never replaces itself once its routine is over`() = runTest {
        val canvas = Recorder()
        var current: Press = AtRest(canvas, white, next = { Working(canvas, orange, white, 100L) })

        val handled = launch { current = current.interrupt() }
        advanceTimeBy(200)
        runCurrent()
        handled.join()
        val settled = current

        // Nothing ticks it. Left alone, it stays exactly what it was,
        // waiting to be interrupted again.
        advanceTimeBy(60_000)
        runCurrent()

        assertSame("still the object the routine returned", settled, current)
        assertEquals("and nothing further was drawn", listOf(2, 1), canvas.colours())
    }

    @Test
    fun `the routine is rebuilt per press, never reused`() = runTest {
        val canvas = Recorder()
        var built = 0
        val rest = AtRest(canvas, white, next = {
            built++
            Working(canvas, orange, white, 10L)
        })

        val once = launch { rest.interrupt() }
        advanceTimeBy(50); runCurrent(); once.join()
        val twice = launch { rest.interrupt() }
        advanceTimeBy(50); runCurrent(); twice.join()

        // A Press accumulates what happened while it ran, so handing the
        // same instance out twice would replay one press into the next.
        assertEquals("a fresh routine each time", 2, built)
    }
}

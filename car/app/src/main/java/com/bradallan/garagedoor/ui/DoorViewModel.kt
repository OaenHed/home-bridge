package com.bradallan.garagedoor.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.bradallan.garagedoor.net.GarageBridge
import com.bradallan.garagedoor.net.BridgeResult
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.net.Interruption
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

/**
 * Everything the screen draws, in one value.
 *
 * [status] is passed through from the bridge untouched. [message] is only
 * ever about this app's own conversation with the bridge - it never
 * second-guesses what the door is doing.
 */
data class UiState(
    val status: DoorStatus? = null,
    val busy: Boolean = false,
    val message: String? = null,
    /** A press the bridge held back. Cleared when the hold expires. */
    val interruption: Interruption? = null,
    /** What to say once the hold expires, under the device's own name. */
    val toast: Toast? = null,
    /**
     * True while this app is sitting out a pause it asked the bridge
     * for. The tile greys and stops responding; see HomeDevice.isHolding.
     *
     * The duration is not asked of the bridge, because this app chose
     * it: it only ever requests a guard in the case where the bridge
     * would apply one, so acting on its own figure needs no second
     * source and cannot drift from one.
     */
    val holding: Boolean = false
) {
    val hasContact: Boolean get() = status != null

    /**
     * Whether the bridge is answering.
     *
     * The distinction that matters is between "not asked yet" and "asked
     * and failed". Before anything is attempted there is no status and no
     * message, and that is NOT a disconnection - it is the state a device
     * drawing its own assumption is entitled to sit in. Only a message
     * with no status means a real attempt came back empty handed.
     */
    val isReachable: Boolean get() = status != null || message == null
}

class DoorViewModel(
    private val bridge: GarageBridge,
    private val trace: Trace = Trace({ false })
) : ViewModel() {

    private val mutableState = MutableStateFlow(UiState())
    val state: StateFlow<UiState> = mutableState.asStateFlow()

    /**
     * Every change goes through here, so none can happen unrecorded.
     *
     * Assigning mutableState directly in a dozen places is what made the
     * tile's behaviour unanswerable: the transitions existed but nothing
     * saw them. One door in, and the trace cannot fall behind the code.
     */
    private fun update(reason: String, change: (UiState) -> UiState) {
        val before = mutableState.value
        val after = change(before)
        mutableState.value = after
        trace.change("$reason holding", before.holding, after.holding)
        trace.change("$reason interruption", before.interruption?.message, after.interruption?.message)
        trace.change("$reason position", before.status?.position, after.status?.position)
        trace.change("$reason toast", before.toast?.text, after.toast?.text)
        trace.change("$reason busy", before.busy, after.busy)
    }

    private var holdJob: Job? = null
    private var settleJob: Job? = null
    private var nudgeJob: Job? = null
    private var guardJob: Job? = null

    /** Whose press is in flight, so its name can go on what comes back. */
    private var pressed: String = GarageDoorDevice.ID

    /**
     * Read the door once, on demand.
     *
     * There is no polling, deliberately and at the owner's instruction. A
     * garage door is not a thing to be watched; it is a thing to be
     * operated, and a loop asking an MSG100 every two seconds for state
     * nobody is reading is traffic spent on an unreliable radio for
     * nothing.
     *
     * It also protects the safety check. The whole point of assuming the
     * door is closed is that the assumption is what the first press gets
     * checked against - a poll would quietly replace it with the truth,
     * the screen would offer "Close", and the habitual press would go
     * straight through.
     */
    fun refreshNow() {
        viewModelScope.launch {
            refreshOnce()
        }
    }

    private suspend fun refreshOnce() {
        trace.note("read")
        applyResult(bridge.readDoor())
    }

    /**
     * One pulse, carrying what it is for and what we last saw.
     *
     * [intent] comes from the device being pressed - it declares its own
     * purpose - and is the only thing sent. Nothing here tells the bridge
     * where it thinks the door is; the bridge reads the sensor itself.
     */
    /**
     * Every press goes to the bridge, including one made during the pause.
     *
     * It used to be short-circuited here: if this app believed a hold was
     * running, the press never left the device. That made the pause a
     * property of this screen rather than of the door, so a second phone
     * or the home-screen widget - which cannot hold a button at all -
     * pressed straight through a lockout this app was busy honouring.
     * Same bridge, same door, two different rules.
     *
     * So the decision belongs over there, and the only thing sent along
     * with the press is how long WE think the pause should be.
     */
    fun press(deviceId: String, press: Press) {
        pressed = deviceId
        trace.note(
            "press $deviceId intent=${press.intent} " +
                "hold=${press.holdSeconds}s guard=${press.openGuardSeconds}s"
        )
        sendCommand(press.openGuardSeconds) { bridge.press(press) }
    }

    /**
     * Sit out the pause this press asked for.
     *
     * Only after a press that WORKED. An interruption has its own
     * treatment - it flashes, because "you were wrong about this" is
     * worth noticing - while this is merely "not yet", and the honest
     * way to say that is a control that is visibly unavailable before it
     * is pressed rather than one that swallows the press.
     */
    private fun beginGuard(seconds: Double) {
        guardJob?.cancel()
        if (seconds <= 0.0) {
            return
        }
        update("guard $seconds" + "s") { it.copy(holding = true) }
        guardJob = viewModelScope.launch {
            delay((seconds * MILLIS_PER_SECOND).toLong())
            update("guard over") { it.copy(holding = false) }
        }
    }

    /**
     * Say that a press landed and was turned down.
     *
     * It must not do nothing, which is what it used to do - the tile was
     * simply unclickable, so a press during the flash produced no ripple,
     * no sound and no words, and a button that appears not to have
     * noticed is a button you press harder.
     */
    private fun sayItWasHeld(deviceId: String) {
        nudgeJob?.cancel()
        val nudge = Toast(deviceId, HOLDING, NUDGE_MILLIS)
        update("held") { it.copy(toast = nudge) }
        nudgeJob = viewModelScope.launch {
            delay(NUDGE_MILLIS)
            // Only if it is still ours. The pause ending replaces this
            // with the recovery offer, and that must stand.
            if (mutableState.value.toast === nudge) {
                update("nudge over") { it.copy(toast = null) }
            }
        }
    }

    /**
     * Look once, when the door should have finished travelling.
     *
     * This is NOT polling. It is a single read, scheduled for the moment
     * the operation is due to be over, and it exists because nothing else
     * tells the app the door arrived. Without it the tile sits on
     * "Opening..." indefinitely, and since the press declares what the
     * tile is offering, every press after that disagrees with the bridge
     * and gets held. That was the real fault behind "it interrupts every
     * time".
     *
     * Reading rather than advancing the state locally is deliberate: a
     * close that did not complete is indistinguishable from one that did
     * until somebody looks, and a tile that cheerfully showed "Closed"
     * over a door still standing open would be the worst lie available.
     */
    private fun scheduleSettle(status: DoorStatus?) {
        settleJob?.cancel()
        if (status == null || !status.moving) {
            return
        }
        settleJob = viewModelScope.launch {
            val due = (status.travelSeconds * 1000).toLong() + SETTLE_MARGIN_MILLIS
            trace.note("settle read in ${due}ms (travel ${status.travelSeconds}s)")
            delay(due)
            refreshOnce()
        }
    }

    /**
     * Flash for as long as the pause has left to run, then offer the way
     * forward.
     *
     * [millis] is normally our own HOLD_MILLIS, because the bridge was
     * told that number and is honouring it. It differs when the pause was
     * started by somebody else - another car, the widget - and this app
     * is learning about it from a refusal. Then the bridge says how much
     * is left and that is what gets flashed, because counting our own
     * three seconds from the moment we found out would run past the end.
     */
    private fun beginHold(millis: Long) {
        holdJob?.cancel()
        holdJob = viewModelScope.launch {
            delay(millis)
            val held = mutableState.value.interruption
            // The offer carries its own life, taken from the window the
            // bridge says it is good for.
            val offer = held?.let {
                Toast(pressed, it.recoveryLabel, it.standsForMillisAfter(HOLD_MILLIS))
            }
            update("hold over") { it.copy(interruption = null, toast = offer) }
            delay(offer?.millis ?: HOLD_MILLIS)
            if (mutableState.value.toast === offer) {
                update("offer over") { it.copy(toast = null) }
            }
        }
    }

    /**
     * [guardSeconds] belongs to THIS command and travels with it.
     *
     * It was briefly a field holding the last press, which was wrong in a
     * way worth remembering: readDoor() also answers with Ok, so every
     * read after an open - the settle read, and every resume afterwards -
     * re-applied that press's pause and greyed a tile over a door that
     * had been shut for minutes. A value that outlives the one operation
     * it describes will be applied to the next one.
     */
    private fun sendCommand(
        guardSeconds: Double = 0.0,
        command: suspend () -> BridgeResult
    ) {
        if (mutableState.value.busy) {
            return
        }
        update("sending") { it.copy(busy = true, message = null) }
        viewModelScope.launch {
            applyResult(command(), guardSeconds)
        }
    }

    private fun applyResult(result: BridgeResult, guardSeconds: Double = 0.0) {
        val current = mutableState.value
        val next = when (result) {
            // A successful read IS proof we can reach the bridge, so any
            // previous error is now false. Keeping it produced a screen that
            // said "Closed" and "Can't reach the garage" at the same time.
            is BridgeResult.Ok -> current.copy(
                status = result.status,
                busy = false,
                message = null
            )

            is BridgeResult.Refused -> current.copy(
                status = result.status ?: current.status,
                busy = false,
                message = result.reason
            )

            is BridgeResult.Unreachable -> current.copy(
                status = null,
                busy = false,
                message = result.message
            )

            // Nothing moved, and that is the success case. The status is
            // still updated, because the whole reason the press was held
            // is that the door was not what we thought - so what it
            // actually is, is the one thing worth showing.
            is BridgeResult.Interrupted -> current.copy(
                status = result.status,
                busy = false,
                message = null,
                interruption = result.interruption,
                toast = null
            )

            // Refused because the pause is still running. The door is
            // reported as it really is, same as any other answer - the
            // press did nothing, but the trip was not wasted.
            //
            // The interruption may be one this app never saw, if someone
            // else's press opened the pause. Falling back to the one we
            // already hold covers the ordinary case where it is ours.
            is BridgeResult.Held -> current.copy(
                status = result.status,
                busy = false,
                message = null,
                interruption = result.interruption ?: current.interruption
            )
        }
        update(result::class.simpleName ?: "result") { next }

        when (result) {
            // A press that worked and asked to be left alone afterwards.
            is BridgeResult.Ok -> beginGuard(guardSeconds)
            is BridgeResult.Interrupted -> beginHold(HOLD_MILLIS)
            is BridgeResult.Held -> {
                sayItWasHeld(pressed)
                // Track what is actually left rather than restarting our
                // own count. This is not the pause being extended - the
                // bridge discards a held press entirely, duration and
                // all - it is this screen catching up with it.
                beginHold((result.secondsRemaining * MILLIS_PER_SECOND).toLong())
            }
            else -> Unit
        }
        scheduleSettle(mutableState.value.status)
    }

    override fun onCleared() {
        holdJob?.cancel()
        settleJob?.cancel()
        nudgeJob?.cancel()
        guardJob?.cancel()
        super.onCleared()
    }

    /**
     * Built as a class rather than a lambda so the dependency is visible to
     * anyone reading the constructor.
     */
    class Factory(
        private val bridge: GarageBridge,
        private val trace: Trace = Trace({ false })
    ) : ViewModelProvider.Factory {
        @Suppress("UNCHECKED_CAST")
        override fun <T : ViewModel> create(modelClass: Class<T>): T {
            require(modelClass.isAssignableFrom(DoorViewModel::class.java)) {
                "Factory only builds DoorViewModel"
            }
            return DoorViewModel(bridge, trace) as T
        }
    }

    companion object {
        /**
         * The deliberate pause. Specified, not tuned.
         *
         * Lives here because it is this surface's decision - the glyph
         * flashes for exactly this long - and it is SENT to the bridge
         * with every press so the lock on the door and the flash on the
         * screen are one number rather than two obliged to agree.
         */
        private const val HOLD_MILLIS = 3_000L

        private const val MILLIS_PER_SECOND = 1000.0

        /** The same figure, in what the wire protocol speaks. */
        private const val HOLD_SECONDS = HOLD_MILLIS / MILLIS_PER_SECOND

        /**
         * Said when a press lands during the hold.
         *
         * It reports a condition rather than correcting the person. The
         * earlier wording told the driver to slow down, which was wrong
         * twice over: the press was perfectly reasonable when they made
         * it, and the hold may not be theirs at all - another car can
         * have caused it, or the door itself, two seconds into lifting
         * off the floor. Scolding somebody for another phone's press is
         * no way to explain a button that stopped working.
         *
         * No trailing stop, matching every other thing said on this line.
         */
        private const val HOLDING = "Holding. Wait for it to release"

        /** Just long enough to read, and gone before the offer arrives. */
        private const val NUDGE_MILLIS = 1_500L

        /** A little past the bridge's own estimate, so it has settled. */
        private const val SETTLE_MARGIN_MILLIS = 1_500L
    }
}

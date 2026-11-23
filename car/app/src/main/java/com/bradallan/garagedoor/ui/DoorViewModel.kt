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
    val toast: Toast? = null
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

class DoorViewModel(private val bridge: GarageBridge) : ViewModel() {

    private val mutableState = MutableStateFlow(UiState())
    val state: StateFlow<UiState> = mutableState.asStateFlow()

    private var holdJob: Job? = null
    private var settleJob: Job? = null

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
        applyResult(bridge.readDoor())
    }

    /**
     * One pulse, carrying what it is for and what we last saw.
     *
     * [intent] comes from the device being pressed - it declares its own
     * purpose - and is the only thing sent. Nothing here tells the bridge
     * where it thinks the door is; the bridge reads the sensor itself.
     */
    fun press(deviceId: String, intent: String?) {
        pressed = deviceId
        sendCommand { bridge.press(intent) }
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
            delay((status.travelSeconds * 1000).toLong() + SETTLE_MARGIN_MILLIS)
            refreshOnce()
        }
    }

    /**
     * Hold the button, then offer the way forward.
     *
     * Three seconds is long enough that a second press cannot be part of
     * the same reflex that caused the first - which is the entire point,
     * since the press being guarded against is a habitual one.
     */
    private fun beginHold() {
        holdJob?.cancel()
        holdJob = viewModelScope.launch {
            delay(HOLD_MILLIS)
            val held = mutableState.value.interruption
            val offer = held?.let { Toast(pressed, it.recoveryLabel) }
            mutableState.value = mutableState.value.copy(
                interruption = null,
                toast = offer
            )
            delay(TOAST_MILLIS)
            if (mutableState.value.toast === offer) {
                mutableState.value = mutableState.value.copy(toast = null)
            }
        }
    }

    private fun sendCommand(command: suspend () -> BridgeResult) {
        if (mutableState.value.busy) {
            return
        }
        mutableState.value = mutableState.value.copy(busy = true, message = null)
        viewModelScope.launch {
            applyResult(command())
        }
    }

    private fun applyResult(result: BridgeResult) {
        val current = mutableState.value
        mutableState.value = when (result) {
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
        }

        if (result is BridgeResult.Interrupted) {
            beginHold()
        }
        scheduleSettle(mutableState.value.status)
    }

    override fun onCleared() {
        holdJob?.cancel()
        settleJob?.cancel()
        super.onCleared()
    }

    /**
     * Built as a class rather than a lambda so the dependency is visible to
     * anyone reading the constructor.
     */
    class Factory(private val bridge: GarageBridge) : ViewModelProvider.Factory {
        @Suppress("UNCHECKED_CAST")
        override fun <T : ViewModel> create(modelClass: Class<T>): T {
            require(modelClass.isAssignableFrom(DoorViewModel::class.java)) {
                "Factory only builds DoorViewModel"
            }
            return DoorViewModel(bridge) as T
        }
    }

    companion object {
        /** The deliberate pause. Specified, not tuned. */
        private const val HOLD_MILLIS = 3_000L

        /** Long enough to read "Push again to close" and act on it. */
        private const val TOAST_MILLIS = 6_000L

        /** A little past the bridge's own estimate, so it has settled. */
        private const val SETTLE_MARGIN_MILLIS = 1_500L
    }
}

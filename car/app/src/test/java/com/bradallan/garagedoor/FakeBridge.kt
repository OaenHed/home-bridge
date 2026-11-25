package com.bradallan.garagedoor

import com.bradallan.garagedoor.net.BridgeResult
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.net.GarageBridge
import com.bradallan.garagedoor.ui.Press

/** A bridge whose answers the test chooses, and which counts what it was asked. */
class FakeBridge : GarageBridge {

    var nextRead: BridgeResult = ok(closed())
    var nextCommand: BridgeResult = ok(opening())

    var reads = 0
        private set
    var presses = 0
        private set

    /** What the last press declared, so a test can check it declared it. */
    var lastIntent: String? = null
        private set

    override suspend fun readDoor(): BridgeResult {
        reads++
        return nextRead
    }

    /** The whole of the last press, pauses included. */
    var lastPress: Press? = null
        private set

    override suspend fun press(press: Press?): BridgeResult {
        presses++
        lastPress = press
        lastIntent = press?.intent
        return nextCommand
    }

    companion object {
        fun ok(status: DoorStatus, result: String = "read"): BridgeResult {
            return BridgeResult.Ok(status, result)
        }

        fun closed(): DoorStatus {
            return DoorStatus(
                position = "closed", moving = false, nextAction = "open",
                direction = "down", online = true, sensorClosed = true,
                label = "Closed", actionLabel = "Open", canPress = true,
                closeFailed = false, secondsInPosition = 3.0
            )
        }

        fun open(): DoorStatus {
            return DoorStatus(
                position = "open", moving = false, nextAction = "close",
                direction = "up", online = true, sensorClosed = false,
                label = "Open", actionLabel = "Close", canPress = true,
                closeFailed = false, secondsInPosition = 40.0
            )
        }

        fun opening(): DoorStatus {
            return DoorStatus(
                position = "opening", moving = true, nextAction = "stop",
                direction = "up", online = true, sensorClosed = false,
                label = "Opening...", actionLabel = "Stop", canPress = true,
                closeFailed = false, secondsInPosition = 0.0
            )
        }
    }
}

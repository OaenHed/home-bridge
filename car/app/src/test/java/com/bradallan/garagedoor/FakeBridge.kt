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

    /** Which door the last call named, so a test can check it named one. */
    var lastDeviceId: String? = null
        private set

    override suspend fun readDoor(deviceId: String): BridgeResult {
        reads++
        lastDeviceId = deviceId
        return nextRead
    }

    /** The whole of the last press, pauses included. */
    var lastPress: Press? = null
        private set

    override suspend fun press(deviceId: String, press: Press?): BridgeResult {
        presses++
        lastDeviceId = deviceId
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
                closeFailed = false, secondsInPosition = 0.0, travelSeconds = 12.0
            )
        }

        fun closing(): DoorStatus {
            return DoorStatus(
                position = "closing", moving = true, nextAction = "stop",
                direction = "down", online = true, sensorClosed = false,
                label = "Closing...", actionLabel = "Stop", canPress = true,
                closeFailed = false, secondsInPosition = 0.0, travelSeconds = 11.0
            )
        }

        /**
         * Pulsed from a stationary state whose last direction was unknown
         * (for example closeFailed). Moving, with neither open nor closed
         * promised; pressing it stops it.
         */
        fun moving(): DoorStatus {
            return DoorStatus(
                position = "moving", moving = true, nextAction = "stop",
                direction = "none", online = true, sensorClosed = false,
                label = "Moving...", actionLabel = "Stop", canPress = true,
                closeFailed = false, secondsInPosition = 0.0, travelSeconds = 12.0
            )
        }

        /**
         * Interrupted mid-travel. [wasOpening] decides which way the next
         * press goes: the opener alternates, so a door stopped on the way
         * up closes next.
         */
        fun stopped(wasOpening: Boolean = true): DoorStatus {
            return DoorStatus(
                position = "stopped", moving = false,
                nextAction = if (wasOpening) "close" else "open",
                direction = if (wasOpening) "up" else "down",
                online = true, sensorClosed = false,
                label = "Stopped partway",
                actionLabel = if (wasOpening) "Close" else "Open",
                canPress = true, closeFailed = false, secondsInPosition = 2.0,
                travelSeconds = 6.0
            )
        }

        /** Found not-closed with no history. Offers Close without claiming to know. */
        fun notClosed(): DoorStatus {
            return DoorStatus(
                position = "not_closed", moving = false, nextAction = "close",
                direction = "up", online = true, sensorClosed = false,
                label = "Not closed", actionLabel = "Close", canPress = true,
                closeFailed = false, secondsInPosition = 5.0
            )
        }

        /**
         * Asked to shut; the switch never closed. The bridge makes no
         * promise about which way the next press goes, so nextAction is
         * unknown and the button just says Press.
         */
        fun closeFailed(): DoorStatus {
            return DoorStatus(
                position = "not_closed", moving = false, nextAction = "unknown",
                direction = "none", online = true, sensorClosed = false,
                label = "Close did not complete", actionLabel = "Press",
                canPress = true, closeFailed = true, secondsInPosition = 20.0
            )
        }

        /**
         * The bridge is answering; the opener is not. Distinct from the
         * bridge itself being unreachable, which produces no status at all.
         */
        fun offline(): DoorStatus {
            return DoorStatus(
                position = "unknown", moving = false, nextAction = "unknown",
                direction = "none", online = false, sensorClosed = false,
                label = "Can't reach the garage", actionLabel = "Press",
                canPress = true, closeFailed = false, secondsInPosition = 0.0
            )
        }
    }
}

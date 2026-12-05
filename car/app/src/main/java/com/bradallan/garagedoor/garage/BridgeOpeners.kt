package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.config.Openers
import com.bradallan.garagedoor.diag.Trace
import com.bradallan.garagedoor.net.GarageBridge
import com.bradallan.garagedoor.net.KnownDevice

/**
 * One opener per door, all of them dialling the same bridge.
 *
 * The client is shared and the opener is not, which is the split that
 * matters: the client holds which ADDRESS is currently answering - a
 * fact about the Pi, learned once and worth sharing - while an opener
 * holds which DOOR it speaks for, which is the whole of its identity.
 *
 * Nothing above here changed when the bridge learned to hold more than
 * one door, because nothing above here ever asked which door it was
 * talking to. It asked its controller.
 */
class BridgeOpeners(
    private val bridge: GarageBridge,
    private val trace: Trace? = null
) : Openers {

    override fun forDevice(known: KnownDevice): OpenerController {
        return BridgeOpener(
            bridge = bridge,
            deviceId = known.id,
            // What the traces call it. The bridge's name, so a line in
            // the car's log and a line in the bridge's say the same word
            // about the same door.
            name = known.name.ifBlank { known.id },
            trace = trace
        )
    }
}

package com.bradallan.garagedoor

import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.ui.GarageDoorDevice
import com.bradallan.garagedoor.ui.ParkedVehicle
import com.bradallan.garagedoor.ui.Press
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * What a tile looks like while the door is sitting out a pause it asked
 * for.
 *
 * Never let somebody do a thing they are not allowed to do. The first
 * version of the pause left the tile looking perfectly live and then
 * swallowed the press, which reads as a broken button - the cure for
 * which is pressing it harder. Grey says "not yet" BEFORE the press.
 *
 * Deliberately different from an interruption, which flashes yellow and
 * does take the press in order to answer it. That one means "you were
 * wrong about this" and is worth noticing. This one means "not yet".
 */
class HoldingTileTest {

    private fun door(holding: Boolean, status: DoorStatus?): GarageDoorDevice {
        return GarageDoorDevice(
            status = status,
            name = "Garage",
            glyph = 0,
            interruption = null,
            isBusy = false,
            isHolding = holding,
            isReachable = true,
            assumeClosedOnStart = true,
            vehicle = ParkedVehicle(),
            onActivate = { }
        )
    }

    @Test
    fun `a holding tile is grey`() {
        // Not orange, even though the door is opening underneath. What
        // this control is saying for these two seconds is "not yet", and
        // that is the more useful of the two things it could say.
        val opening = door(holding = true, status = FakeBridge.opening())
        assertEquals(R.color.polestar_disabled, opening.glyphColour())
    }

    @Test
    fun `a holding tile cannot be activated`() {
        assertFalse(door(holding = true, status = FakeBridge.opening()).canActivate)
    }

    @Test
    fun `a holding tile does not even take the press`() {
        // The grey has already explained itself. Taking a press in order
        // to answer it is for the interrupt, where the driver pressed on
        // purpose against something they believed.
        assertFalse(door(holding = true, status = FakeBridge.opening()).acceptsPress)
    }

    @Test
    fun `the same tile is live again once the pause ends`() {
        val free = door(holding = false, status = FakeBridge.opening())
        assertTrue(free.canActivate)
        assertTrue(free.acceptsPress)
        assertEquals(R.color.polestar_accent, free.glyphColour())
    }
}

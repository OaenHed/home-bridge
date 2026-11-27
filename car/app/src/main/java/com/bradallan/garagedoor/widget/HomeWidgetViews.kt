package com.bradallan.garagedoor.widget

import android.app.PendingIntent
import android.content.Context
import android.os.Build
import android.util.SizeF
import android.widget.RemoteViews
import androidx.core.content.ContextCompat
import com.bradallan.garagedoor.R

/**
 * What the widget looks like, decided in exactly one place.
 *
 * Two sizes, one provider. Small, it is the single device you actually press
 * - which is what a phone home screen wants while eight of the nine slots
 * are still empty. Large, it is the whole Home section, which is what the
 * Polestar's home-view quadrant holds. The platform picks by the size the
 * host gives it, so nobody has to choose.
 *
 * It renders Appearances and interprets none of them: the colour a door
 * shows here is not a second rule that happens to agree with the app's, it
 * is the very same Appearance, built by the same DoorLook the in-app tile
 * draws from. This class decides which view each answer lands in and
 * nothing else.
 *
 * What it cannot honour is MOTION. RemoteViews has no animation, so a
 * breathing or blinking glyph arrives here as a still one - which is why
 * the routine feeding it draws a caption carrying in words what the app
 * says with movement. See SinglePress.
 *
 * The live widget and the debug preview both render from here, so the
 * preview cannot drift from what the car will draw.
 */
class HomeWidgetViews(private val context: Context) {

    /**
     * Both sizes, for the host to choose between.
     *
     * The size map is API 31; below that the compact form is the only one
     * offered, which is the safe direction to fail - a single working
     * control rather than a grid squeezed into two cells.
     */
    fun render(
        title: String,
        slots: List<WidgetSlot>,
        onPress: PendingIntent?
    ): RemoteViews {
        val compact = renderCompact(slots, onPress)
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S) {
            return compact
        }
        return RemoteViews(
            mapOf(
                SizeF(COMPACT_WIDTH_DP, COMPACT_HEIGHT_DP) to compact,
                SizeF(GRID_WIDTH_DP, GRID_HEIGHT_DP) to renderGrid(title, slots, onPress)
            )
        )
    }

    /** One device and its name. What a small host gets. */
    fun renderCompact(slots: List<WidgetSlot>, onPress: PendingIntent?): RemoteViews {
        val slot = slots.firstOrNull()
        return RemoteViews(context.packageName, R.layout.widget_garage).apply {
            setTextViewText(R.id.widget_state, caption(slot))
            if (slot == null) {
                return@apply
            }
            setTextViewText(R.id.widget_title, slot.name)
            // The house badge, the same fixed one the in-app tile draws.
            setImageViewResource(R.id.widget_badge, R.drawable.ic_house_badge)
            setImageViewResource(R.id.widget_press, slot.glyph)
            setInt(R.id.widget_press, "setColorFilter", colour(slot.look.colour))
            // Unpressable means unpressable here too. A tile cannot
            // grey itself convincingly, but it can decline to carry
            // the tap - and a press that silently does nothing is
            // exactly the thing that gets hammered.
            if (onPress != null && slot.look.pressable) {
                setOnClickPendingIntent(R.id.widget_press, onPress)
            }
        }
    }

    /** The whole section, nine slots. What the car quadrant gets. */
    fun renderGrid(
        title: String,
        slots: List<WidgetSlot>,
        onPress: PendingIntent?
    ): RemoteViews {
        return RemoteViews(context.packageName, R.layout.widget_home).apply {
            setTextViewText(R.id.widget_title, title)
            setTextViewText(R.id.widget_state, caption(slots.firstOrNull()))
            SLOT_IDS.forEachIndexed { index, slotId ->
                paintSlot(this, slotId, slots.getOrNull(index), onPress)
            }
        }
    }

    /**
     * The same words the in-app tile shows, because they come from the same
     * place. The widget does not fade it - a launcher tile has no idea when
     * it was last looked at, so there is no moment at which hiding it would
     * be right.
     */
    private fun caption(slot: WidgetSlot?): String {
        return slot?.look?.caption ?: context.getString(R.string.contacting_bridge)
    }

    /**
     * A slot holds a device or it holds the room for one.
     *
     * The empty form is drawn rather than hidden so the section reads as
     * having space, which it does - the same decision the in-app tile makes.
     */
    private fun paintSlot(
        views: RemoteViews,
        slotId: Int,
        slot: WidgetSlot?,
        onPress: PendingIntent?
    ) {
        if (slot == null) {
            views.setImageViewResource(slotId, 0)
            views.setInt(slotId, "setBackgroundResource", R.drawable.widget_slot_empty)
            return
        }
        views.setInt(slotId, "setBackgroundResource", 0)
        views.setImageViewResource(slotId, slot.glyph)
        views.setInt(slotId, "setColorFilter", colour(slot.look.colour))
        if (onPress != null && slot.look.pressable) {
            views.setOnClickPendingIntent(slotId, onPress)
        }
    }

    /** The waiting state, before the bridge has answered at all. */
    fun renderPending(): RemoteViews {
        return RemoteViews(context.packageName, R.layout.widget_garage).apply {
            setTextViewText(R.id.widget_state, context.getString(R.string.contacting_bridge))
            setInt(R.id.widget_press, "setColorFilter", colour(R.color.polestar_subtitle))
        }
    }

    private fun colour(id: Int): Int {
        return ContextCompat.getColor(context, id)
    }

    companion object {
        /** Roughly two cells: one control and its caption. */
        private const val COMPACT_WIDTH_DP = 180f
        private const val COMPACT_HEIGHT_DP = 110f

        /** Enough for three slots across with the header and status line. */
        private const val GRID_WIDTH_DP = 260f
        private const val GRID_HEIGHT_DP = 280f

        /**
         * RemoteViews cannot build views in a loop, so the nine slots are
         * declared in widget_home.xml and addressed by index from here. The
         * order is the grid order: left to right, top to bottom.
         */
        private val SLOT_IDS = intArrayOf(
            R.id.widget_slot_0, R.id.widget_slot_1, R.id.widget_slot_2,
            R.id.widget_slot_3, R.id.widget_slot_4, R.id.widget_slot_5,
            R.id.widget_slot_6, R.id.widget_slot_7, R.id.widget_slot_8
        ).toList()
    }
}

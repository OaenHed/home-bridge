package com.bradallan.garagedoor.widget

import android.app.PendingIntent
import android.content.Context
import android.os.Build
import android.util.SizeF
import android.widget.RemoteViews
import androidx.core.content.ContextCompat
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.BridgeResult
import com.bradallan.garagedoor.ui.HomeDevice
import com.bradallan.garagedoor.ui.HomeSection

/**
 * What the widget looks like, decided in exactly one place.
 *
 * Two sizes, one provider. Small, it is the single device you actually press
 * - which is what a phone home screen wants while eight of the nine slots
 * are still empty. Large, it is the whole Home section, which is what the
 * Polestar's home-view quadrant holds. The platform picks by the size the
 * host gives it, so nobody has to choose.
 *
 * It renders HomeDevices and interprets none of them: the colour a door
 * shows here is not a second rule that happens to agree with the app's, it
 * is the same rule asked of the same object. This class decides which view
 * each answer lands in and nothing else.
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
    fun render(section: HomeSection, notice: String?, onPress: PendingIntent?): RemoteViews {
        val compact = renderCompact(section, notice, onPress)
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S) {
            return compact
        }
        return RemoteViews(
            mapOf(
                SizeF(COMPACT_WIDTH_DP, COMPACT_HEIGHT_DP) to compact,
                SizeF(GRID_WIDTH_DP, GRID_HEIGHT_DP) to renderGrid(section, notice, onPress)
            )
        )
    }

    /** One device, its own badge and name. What a small host gets. */
    fun renderCompact(section: HomeSection, notice: String?, onPress: PendingIntent?): RemoteViews {
        val device = section.devices.firstOrNull()
        return RemoteViews(context.packageName, R.layout.widget_garage).apply {
            setTextViewText(R.id.widget_state, caption(section, notice))
            if (device == null) {
                return@apply
            }
            setTextViewText(R.id.widget_title, device.name)
            setImageViewResource(R.id.widget_badge, device.badge)
            setImageViewResource(R.id.widget_press, device.glyph)
            setInt(R.id.widget_press, "setColorFilter", colour(device.glyphColour()))
            if (onPress != null && device.canActivate) {
                setOnClickPendingIntent(R.id.widget_press, onPress)
            }
        }
    }

    /** The whole section, nine slots. What the car quadrant gets. */
    fun renderGrid(section: HomeSection, notice: String?, onPress: PendingIntent?): RemoteViews {
        val devices = section.devices
        return RemoteViews(context.packageName, R.layout.widget_home).apply {
            setTextViewText(R.id.widget_title, section.title)
            setTextViewText(R.id.widget_state, caption(section, notice))
            SLOT_IDS.forEachIndexed { index, slotId ->
                paintSlot(this, slotId, devices.getOrNull(index), onPress)
            }
        }
    }

    /**
     * The same words the in-app tile shows, because they come from the same
     * place. The widget does not fade it - a launcher tile has no idea when
     * it was last looked at, so there is no moment at which hiding it would
     * be right.
     */
    private fun caption(section: HomeSection, notice: String?): String {
        return section.statusLine(notice) ?: context.getString(R.string.contacting_bridge)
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
        device: HomeDevice?,
        onPress: PendingIntent?
    ) {
        if (device == null) {
            views.setImageViewResource(slotId, 0)
            views.setInt(slotId, "setBackgroundResource", R.drawable.widget_slot_empty)
            return
        }
        views.setInt(slotId, "setBackgroundResource", 0)
        views.setImageViewResource(slotId, device.glyph)
        views.setInt(slotId, "setColorFilter", colour(device.glyphColour()))
        if (onPress != null && device.canActivate) {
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

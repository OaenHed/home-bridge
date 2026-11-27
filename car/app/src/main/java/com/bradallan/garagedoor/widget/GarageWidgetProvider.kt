package com.bradallan.garagedoor.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.util.Log
import com.bradallan.garagedoor.config.GarageDoorConfig
import com.bradallan.garagedoor.config.HomeConfig
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Canvas
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

/**
 * The garage as a home-view tile.
 *
 * This is the piece that can actually live in the Polestar's widget grid -
 * the four tiles on the right of the home view host live app content through
 * RemoteViews, which is exactly what an App Widget is. A launcher icon
 * cannot go there; this can.
 *
 * It is the same wall button as everywhere else, and since the port it is
 * the same OBJECTS too: the pause policy comes from Pulses and every
 * colour and caption from DoorLook, so the tile and the in-app screen
 * cannot drift into describing one door two ways. This file used to hold
 * its own mapping from bridge outcome to wording - a second opinion with
 * nothing obliging it to agree with the first - and that is what has gone.
 *
 * What it does NOT share is continuity. A Control owns the object that
 * currently speaks for its device; this provider is constructed fresh per
 * broadcast, in a process that may not exist a second later, so there is
 * nothing for such an object to live in. Hence SinglePress: the same
 * decisions, one frame, no waiting.
 *
 * RemoteViews means no Compose and no custom views - the launcher process
 * inflates this layout, so it is plain TextView and Button only, and
 * motion is not available at all.
 */
class GarageWidgetProvider : AppWidgetProvider() {

    override fun onUpdate(
        context: Context,
        appWidgetManager: AppWidgetManager,
        appWidgetIds: IntArray
    ) {
        refreshState(context)
    }

    override fun onReceive(context: Context, intent: Intent) {
        super.onReceive(context, intent)
        if (intent.action == ACTION_PRESS) {
            pressOnce(context)
        }
    }

    /** Looks once and repaints every instance of the tile. */
    private fun refreshState(context: Context) {
        val pending = goAsync()
        scope.launch {
            try {
                val config = HomeConfig(context)
                val garage = config.garage()
                if (garage == null) {
                    paint(context, config, emptyList())
                    return@launch
                }
                val canvas = Collecting()
                val look = garage.singlePress(canvas).glance()
                paint(context, config, listOf(WidgetSlot(garage.name, garage.glyph, look)))
            } catch (error: Exception) {
                Log.w(TAG, "widget refresh failed", error)
            } finally {
                pending.finish()
            }
        }
    }

    /**
     * Pulses, and paints what the bridge said about that pulse.
     *
     * It does not follow the door afterwards. Nothing polls the garage
     * door, by instruction, and a tile that repainted itself six times
     * after one tap was the largest remaining source of it. The
     * consequence is honest rather than hidden: the tile shows the door
     * as it was when the press landed.
     *
     * It does NOT read first either, for the same reason nothing else
     * does - the bridge reads the sensor itself before acting, so a read
     * here would be one more call to an unreliable radio for an answer
     * nobody uses.
     */
    private fun pressOnce(context: Context) {
        val pending = goAsync()
        scope.launch {
            try {
                val config = HomeConfig(context)
                val garage = config.garage() ?: return@launch
                val canvas = Collecting()
                // The routine draws through the canvas, exactly as it
                // does on the in-app tile. The only difference is where
                // the frame ends up.
                garage.singlePress(canvas).interrupt()
                val look = canvas.last ?: return@launch
                paint(context, config, listOf(WidgetSlot(garage.name, garage.glyph, look)))
            } catch (error: Exception) {
                Log.w(TAG, "widget press failed", error)
            } finally {
                pending.finish()
            }
        }
    }

    /**
     * A canvas for a surface that is handed one finished picture.
     *
     * The routine draws several times; a launcher tile can only be given
     * the last one, because every push costs an IPC to the host process
     * and the intermediate frames of a press nobody is watching are not
     * worth that. The frames still HAPPEN - and the trace still records
     * every one of them, which is how this surface stays diagnosable
     * despite showing only the end.
     */
    private class Collecting : Canvas {
        var last: Appearance? = null
        override fun show(look: Appearance) {
            last = look
        }
    }

    private fun paint(context: Context, config: HomeConfig, slots: List<WidgetSlot>) {
        val views = HomeWidgetViews(context)
            .render(config.section.title, slots, pressIntent(context))
        val manager = AppWidgetManager.getInstance(context)
        val ids = manager.getAppWidgetIds(ComponentName(context, GarageWidgetProvider::class.java))
        manager.updateAppWidget(ids, views)
    }

    private fun pressIntent(context: Context): PendingIntent {
        val intent = Intent(context, GarageWidgetProvider::class.java).setAction(ACTION_PRESS)
        return PendingIntent.getBroadcast(
            context,
            0,
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
    }

    companion object {
        private const val TAG = "GarageWidget"
        const val ACTION_PRESS = "com.bradallan.garagedoor.widget.PRESS"

        // The framework constructs a fresh provider per broadcast, so there
        // is no instance to hang this on. Not shared mutable state - just a
        // scope for work that must outlive one onReceive.
        private val scope = CoroutineScope(SupervisorJob())
    }
}

/**
 * The garage, if it is switched on.
 *
 * Asked of the configuration rather than assumed to be first in the list:
 * the owner can reorder the slots, and a widget that pressed "whatever is
 * in slot one" would one day press a door lock.
 */
private fun HomeConfig.garage(): GarageDoorConfig? {
    return enabledDevices.filterIsInstance<GarageDoorConfig>().firstOrNull()
}

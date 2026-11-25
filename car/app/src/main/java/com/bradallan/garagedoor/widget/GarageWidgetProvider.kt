package com.bradallan.garagedoor.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.util.Log
import com.bradallan.garagedoor.config.HomeConfig
import com.bradallan.garagedoor.config.HomeSnapshot
import com.bradallan.garagedoor.net.BridgeClient
import com.bradallan.garagedoor.net.BridgeResult
import com.bradallan.garagedoor.ui.HomeSection
import com.bradallan.garagedoor.ui.ParkedVehicle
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
 * It is the same wall button as everywhere else: the tile's button pulses
 * the door, and its caption says what the next press will do, straight from
 * the bridge.
 *
 * RemoteViews means no Compose and no custom views - the launcher process
 * inflates this layout, so it is plain TextView and Button only.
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
            pressAndFollow(context)
        }
    }

    /** Reads the door and repaints every instance of the tile. */
    private fun refreshState(context: Context) {
        val pending = goAsync()
        scope.launch {
            try {
                paint(context, client(context).readDoor())
            } finally {
                pending.finish()
            }
        }
    }

    /**
     * Pulses, and paints what the bridge said about that pulse.
     *
     * It used to follow the door for half a minute afterwards so the tile
     * showed it arriving. That is gone: nothing polls the garage door, by
     * instruction, and a tile that repaints itself six times after one tap
     * was the largest remaining source of it.
     *
     * The consequence is honest rather than hidden - the tile shows the
     * door as it was when the press landed, and does not watch it travel.
     */
    private fun pressAndFollow(context: Context) {
        val pending = goAsync()
        scope.launch {
            try {
                paint(context, press(context))
            } catch (error: Exception) {
                Log.w(TAG, "widget press failed", error)
            } finally {
                pending.finish()
            }
        }
    }

    /**
     * What a tile says when the door is in its pause.
     *
     * The reason comes first, because this widget may never have been
     * told it: the pause belongs to the door, so the press that opened it
     * can easily have come from the app or from another phone entirely.
     * Without the reason a tile that simply said "wait" would be a button
     * that stopped working for no visible cause.
     */
    private fun heldNotice(result: BridgeResult.Held): String {
        val reason = result.interruption?.message
        val wait = "Holding " + Math.ceil(result.secondsRemaining).toInt() + "s"
        return if (reason == null) wait else "$reason. $wait"
    }

    private fun paint(context: Context, result: BridgeResult) {
        val config = HomeConfig(context)
        val status = when (result) {
            is BridgeResult.Ok -> result.status
            is BridgeResult.Refused -> result.status
            is BridgeResult.Interrupted -> result.status
            is BridgeResult.Held -> result.status
            is BridgeResult.Unreachable -> null
        }
        // Only the app's own trouble. Once the bridge answers, the door
        // speaks for itself and a stale transport message beside a live
        // reading is the contradiction worth avoiding.
        val notice = when (result) {
            is BridgeResult.Unreachable -> result.message
            is BridgeResult.Refused -> if (result.status == null) result.reason else null
            is BridgeResult.Ok -> null
            // A launcher tile cannot blink or hold a button, so it says the
            // two things in one line instead: what the door really is, and
            // what pressing again will do.
            is BridgeResult.Interrupted ->
                result.interruption.message + ". " + result.interruption.recoveryLabel
            // The tile used to be the hole in the pause: it cannot blink
            // or disable itself, so it pressed straight through a lockout
            // the app was honouring. The bridge refuses it now, and all
            // this has to do is say so - in words, since that is the only
            // thing a tile can do.
            is BridgeResult.Held -> heldNotice(result)
        }

        // A widget is handed a PendingIntent, never a callback, so the
        // section is built with an activate that does nothing and the press
        // is wired separately.
        val section = HomeSection(config, HomeSnapshot(status), ParkedVehicle()) { _, _ -> }

        // Appearance belongs to HomeWidgetViews, so the debug preview
        // renders the identical thing and cannot drift from the car.
        val views = HomeWidgetViews(context).render(section, notice, pressIntent(context))
        val manager = AppWidgetManager.getInstance(context)
        val ids = manager.getAppWidgetIds(ComponentName(context, GarageWidgetProvider::class.java))
        manager.updateAppWidget(ids, views)
    }

    /**
     * The widget presses with the purpose its own device declares.
     *
     * It does NOT read the door first, for the same reason nothing else
     * does: the bridge reads the sensor itself before acting, so a read
     * here would be one more call to an unreliable radio for an answer
     * nobody uses.
     */
    private suspend fun press(context: Context): BridgeResult {
        val config = HomeConfig(context)
        val section = HomeSection(config, HomeSnapshot(null), ParkedVehicle()) { _, _ -> }
        val device = section.devices.firstOrNull()
        // The device's own press, pauses and all. A tile cannot hold a
        // button, but it can ask the bridge to hold the door - which is
        // what closed the hole this surface used to be.
        return client(context).press(device?.press())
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

    /**
     * Rebuilt per broadcast from the owner's settings, not from BuildConfig.
     * The widget outlives any one run of the app, so it reads the store
     * every time rather than caching an address that Settings may have
     * changed since.
     */
    private fun client(context: Context): BridgeClient {
        val section = HomeConfig(context).section
        return BridgeClient(baseUrl = section.baseUrl, token = section.token)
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

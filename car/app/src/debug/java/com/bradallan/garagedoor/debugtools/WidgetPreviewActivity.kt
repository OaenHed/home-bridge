package com.bradallan.garagedoor.debugtools

import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.lifecycle.lifecycleScope
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.BridgeClient
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.config.HomeConfig
import com.bradallan.garagedoor.config.HomeSnapshot
import com.bradallan.garagedoor.ui.HomeSection
import com.bradallan.garagedoor.ui.ParkedVehicle
import com.bradallan.garagedoor.net.BridgeResult as Result
import com.bradallan.garagedoor.widget.HomeWidgetViews
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import com.bradallan.garagedoor.ui.Press

/**
 * Debug-only: look at the home-view tile without a launcher that hosts widgets.
 *
 * The AAOS emulator's launcher will not host an App Widget, so there is
 * otherwise no way to see the thing before it reaches the car. This mocks
 * the Polestar 4 home view - map left, four tiles right - and puts the REAL
 * widget RemoteViews in the upper right quadrant, where the Shortcuts widget
 * lives by default.
 *
 * It renders through HomeWidgetViews, the same class the live widget uses, so
 * the preview cannot quietly diverge from what the car will draw. Only the
 * click wiring differs: the widget dispatches a PendingIntent to its
 * provider, while here the button is wired directly, because a preview has
 * no AppWidget host to route through.
 */
class WidgetPreviewActivity : ComponentActivity() {

    private lateinit var config: HomeConfig
    private lateinit var client: BridgeClient

    private lateinit var tile: HomeWidgetViews
    private lateinit var slot: FrameLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_widget_preview)

        config = HomeConfig(this)
        client = BridgeClient(config.section.baseUrl, config.section.token)
        tile = HomeWidgetViews(this)
        slot = findViewById(R.id.tile_top_right)

        // Stand-ins drawn like the real neighbours, so the garage tile is
        // judged against what will actually sit beside it.
        fillPlaceholder(findViewById(R.id.tile_top_left), "Chime", "#1DB954")
        fillPlaceholder(findViewById(R.id.tile_bottom_left), "Anna's phone", "#F07300")
        fillPlaceholder(findViewById(R.id.tile_bottom_right), "Ambience", "#FAEF45")

        draw(tile.renderPending())
        watchDoor()
    }

    /** Keeps the tile live, so the preview shows the door actually travelling. */
    private fun watchDoor() {
        lifecycleScope.launch {
            while (true) {
                draw(grid(client.readDoor()))
                delay(POLL_MILLIS)
            }
        }
    }

    private fun draw(views: android.widget.RemoteViews) {
        slot.removeAllViews()
        val rendered = views.apply(applicationContext, slot)
        slot.addView(
            rendered,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        )
        // A real host routes the button through a PendingIntent. There is no
        // host here, so wire it straight to the bridge.
        rendered.findViewById<View>(R.id.widget_slot_0)?.setOnClickListener {
            lifecycleScope.launch {
                // The same Press the real tile sends - intent plus both
                // pauses - so the preview cannot flatter the widget by
                // asking for something gentler than the car does.
                draw(grid(client.press(Press(DoorStatus.ACTION_OPEN, 3.0, 2.0))))
            }
        }
    }

    /**
     * The car quadrant is large, so it is the GRID size that belongs here -
     * asked for explicitly rather than left to RemoteViews to choose, since
     * there is no widget host to measure anything.
     */
    private fun grid(result: Result): android.widget.RemoteViews {
        val status = when (result) {
            is Result.Ok -> result.status
            is Result.Refused -> result.status
            is Result.Interrupted -> result.status
            is Result.Held -> result.status
            is Result.Unreachable -> null
        }
        val notice = when (result) {
            is Result.Unreachable -> result.message
            is Result.Refused -> if (result.status == null) result.reason else null
            is Result.Ok -> null
            is Result.Interrupted ->
                result.interruption.message + ". " + result.interruption.recoveryLabel
            is Result.Held -> result.interruption?.message ?: "Held"
        }
        val section = HomeSection(config, HomeSnapshot(status), ParkedVehicle()) { _, _ -> }
        return tile.renderGrid(section, notice, onPress = null)
    }

    private fun fillPlaceholder(container: FrameLayout, caption: String, badgeHex: String) {
        container.background = GradientDrawable().apply {
            cornerRadius = 12f
            setColor(Color.parseColor("#17191B"))
        }

        val badge = View(this).apply {
            background = GradientDrawable().apply {
                cornerRadius = 6f
                setColor(Color.parseColor(badgeHex))
            }
        }
        val title = TextView(this).apply {
            text = caption
            textSize = 20f
            setTextColor(Color.parseColor("#EEEEF0"))
        }

        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(48, 48, 48, 48)
            addView(badge, LinearLayout.LayoutParams(84, 84))
            addView(
                title,
                LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT
                ).also { it.marginStart = 28 }
            )
        }

        container.addView(
            row,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            ).also { it.gravity = Gravity.TOP }
        )
        container.visibility = View.VISIBLE
    }

    companion object {
        private const val POLL_MILLIS = 1_500L
    }
}

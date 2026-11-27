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
import com.bradallan.garagedoor.config.GarageDoorConfig
import com.bradallan.garagedoor.config.HomeConfig
import com.bradallan.garagedoor.garage.SinglePress
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.widget.HomeWidgetViews
import com.bradallan.garagedoor.widget.WidgetSlot
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Debug-only: look at the home-view tile without a launcher that hosts widgets.
 *
 * The AAOS emulator's launcher will not host an App Widget, so there is
 * otherwise no way to see the thing before it reaches the car. This mocks
 * the Polestar 4 home view - map left, four tiles right - and puts the REAL
 * widget RemoteViews in the upper right quadrant, where the Shortcuts widget
 * lives by default.
 *
 * It renders through HomeWidgetViews and presses through SinglePress - the
 * same class and the same routine the live widget uses - so the preview
 * cannot quietly diverge from what the car will draw. It used to hold its
 * own copy of the mapping from bridge outcome to wording, which made three
 * copies in the codebase and no reason for any two to agree.
 *
 * Only the click wiring differs: the widget dispatches a PendingIntent to
 * its provider, while here the button is wired directly, because a preview
 * has no AppWidget host to route through.
 */
class WidgetPreviewActivity : ComponentActivity() {

    private lateinit var config: HomeConfig
    private var garage: GarageDoorConfig? = null

    private lateinit var tile: HomeWidgetViews
    private lateinit var slot: FrameLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_widget_preview)

        config = HomeConfig(this)
        garage = config.enabledDevices.filterIsInstance<GarageDoorConfig>().firstOrNull()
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

    /**
     * Keeps the tile live, so the preview shows the door travelling.
     *
     * This loop is a DEBUG TOOL and is the one place a repeated read is
     * wanted: the point of the preview is to watch the tile change
     * without a widget host to refresh it. Nothing in the shipped app
     * polls the door, and this file is not in the shipped app.
     */
    private fun watchDoor() {
        val device = garage ?: return
        lifecycleScope.launch {
            while (true) {
                val canvas = Collecting()
                val look = device.singlePress(canvas).glance()
                draw(grid(device, look))
                delay(POLL_MILLIS)
            }
        }
    }

    /** The same one-frame canvas the live widget collects into. */
    private class Collecting : Canvas {
        var last: Appearance? = null
        override fun show(look: Appearance) {
            last = look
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
            val device = garage ?: return@setOnClickListener
            lifecycleScope.launch {
                // The real routine, not a hand-built imitation of it.
                // The preview cannot flatter the widget by asking for
                // something gentler than the car does, because it is
                // no longer able to ask for anything of its own.
                val canvas = Collecting()
                device.singlePress(canvas).interrupt()
                canvas.last?.let { draw(grid(device, it)) }
            }
        }
    }

    /**
     * The car quadrant is large, so it is the GRID size that belongs here -
     * asked for explicitly rather than left to RemoteViews to choose, since
     * there is no widget host to measure anything.
     */
    private fun grid(
        device: GarageDoorConfig,
        look: Appearance
    ): android.widget.RemoteViews {
        return tile.renderGrid(
            title = config.section.title,
            slots = listOf(WidgetSlot(device.name, device.glyph, look)),
            onPress = null
        )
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

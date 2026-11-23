package com.bradallan.garagedoor.ui

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.lifecycleScope
import com.bradallan.garagedoor.config.HomeConfig
import com.bradallan.garagedoor.net.BridgeClient
import com.bradallan.garagedoor.net.BridgeResult
import com.bradallan.garagedoor.net.DoorStatus
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * One tap from the home screen: press, confirm, get out of the way.
 *
 * This exists because Polestar's *Favourite shortcuts* widget is their own
 * curated list of car functions and takes nothing from third parties. The
 * *Favourite apps* widget does take us - but a normal app entry costs two
 * taps, open then press, which is two too many at the end of a driveway.
 *
 * So this is a second launcher entry. It pulses immediately on launch,
 * shows what happened for a moment, and finishes. The full app is still
 * there for anyone who wants to watch the door travel.
 *
 * No confirmation prompt, deliberately: this is the wall button, and the
 * remote clipped to the visor does not ask either.
 */
class PressActivity : ComponentActivity() {

    /**
     * Built from the owner's settings, like everything else. Held as a
     * field because this activity does one thing and then closes.
     */
    private val client: BridgeClient by lazy {
        val section = HomeConfig(this).section
        BridgeClient(baseUrl = section.baseUrl, token = section.token)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        setContent {
            GarageDoorTheme {
                var outcome by remember { mutableStateOf<String?>(null) }
                var failed by remember { mutableStateOf(false) }
                var held by remember { mutableStateOf(false) }

                LaunchedPress { result ->
                    when (result) {
                        is BridgeResult.Ok -> outcome = result.status.label
                        is BridgeResult.Refused -> {
                            outcome = result.reason
                            failed = true
                        }
                        is BridgeResult.Unreachable -> {
                            outcome = result.message
                            failed = true
                        }
                        // The press was held back and nothing moved. This
                        // is the surface that needs it most - one tap, no
                        // screen read beforehand, pure habit - so it says
                        // both halves and lingers long enough to be read.
                        is BridgeResult.Interrupted -> {
                            outcome = result.interruption.message +
                                System.lineSeparator() +
                                result.interruption.recoveryLabel
                            failed = true
                            held = true
                        }
                    }
                }

                PressOverlay(outcome, failed, held)
            }
        }
    }

    /**
     * Fires the pulse once, hands back the result, then closes the window.
     * Written as a named member rather than a lambda in the setContent block
     * so the sequence is readable in one place.
     */
    @Composable
    private fun LaunchedPress(onResult: (BridgeResult) -> Unit) {
        androidx.compose.runtime.LaunchedEffect(Unit) {
            lifecycleScope.launch {
                val result = pressOnce()
                onResult(result)
                val linger = if (result is BridgeResult.Interrupted) {
                    HELD_LINGER_MILLIS
                } else {
                    LINGER_MILLIS
                }
                delay(linger)
                finish()
            }
        }
    }

    /**
     * One press, declaring what it is for and nothing else.
     *
     * It does not read the door first. There is nothing useful to do with
     * the answer: the bridge reads the sensor itself before acting, and
     * this window shows the result rather than the before.
     */
    private suspend fun pressOnce(): BridgeResult {
        return client.press(DoorStatus.ACTION_OPEN)
    }

    companion object {
        /** Long enough to read, short enough not to block the screen. */
        private const val LINGER_MILLIS = 1_800L

        /** A held press has two lines and a decision in it. */
        private const val HELD_LINGER_MILLIS = 4_500L
    }
}

@Composable
private fun PressOverlay(outcome: String?, failed: Boolean, held: Boolean = false) {
    Box(
        modifier = Modifier.fillMaxSize(),
        contentAlignment = Alignment.Center
    ) {
        Surface(
            color = MaterialTheme.colorScheme.surface,
            shape = MaterialTheme.shapes.extraLarge,
            modifier = Modifier.widthIn(max = 760.dp)
        ) {
            Column(
                modifier = Modifier.padding(horizontal = 64.dp, vertical = 48.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.Center
            ) {
                if (outcome == null) {
                    CircularProgressIndicator(modifier = Modifier.size(64.dp))
                    Spacer(Modifier.height(24.dp))
                }
                Text(
                    text = outcome ?: "Garage",
                    fontSize = 40.sp,
                    fontWeight = FontWeight.SemiBold,
                    textAlign = TextAlign.Center,
                    color = if (failed) {
                        MaterialTheme.colorScheme.error
                    } else {
                        MaterialTheme.colorScheme.onSurface
                    }
                )
            }
        }
    }
}

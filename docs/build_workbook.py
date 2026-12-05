"""Rebuild DoorExpectation.xlsx: corrected, expanded, with the originals kept."""

import os
import re
import zipfile
import xml.etree.ElementTree as ET

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

SRC = (
    r"C:\Users\brada\AppData\Local\Temp\ClaudeCodeVS_Session"
    r"\600454b1-009c-4053-9b4b-b53bf007ed14\DoorExpectation.xlsx"
)
OUT = r"D:\SourceCode\GarageDoorOpener\GarageDoorOpener\docs\DoorExpectation.xlsx"

HEAD = Font(bold=True, color="FFFFFF")
HFILL = PatternFill("solid", fgColor="2F4858")
GROUP = Font(bold=True)
GFILL = PatternFill("solid", fgColor="DCE6F1")
WARN = PatternFill("solid", fgColor="FFF2CC")
ADDED = PatternFill("solid", fgColor="E2EFDA")
TOP = Alignment(vertical="top", wrap_text=True)
THIN = Border(bottom=Side(style="thin", color="BFBFBF"))

CANT_REACH = "Can" + chr(39) + "t reach the garage"
CANT_REACH_RETRY = CANT_REACH + ". Press to try again"
TOKEN_REJECTED = "Bridge rejected this app" + chr(39) + "s token"
BRIDGE_OWNS = "client, from the bridge" + chr(39) + "s secondsRemaining"

wb = Workbook()


def header(ws, cols):
    ws.append([c[0] for c in cols])
    for i, (_, w) in enumerate(cols, start=1):
        ws.column_dimensions[chr(64 + i)].width = w
        cell = ws.cell(row=1, column=i)
        cell.font = HEAD
        cell.fill = HFILL
        cell.alignment = TOP
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "A2"


def body(ws, width):
    for r in range(2, ws.max_row + 1):
        for c in range(1, width + 1):
            ws.cell(row=r, column=c).alignment = TOP


# --------------------------------------------------------------- sheet 1
ws = wb.active
ws.title = "Press Response"
COLS = [
    ("#", 5),
    ("Client believes", 17),
    ("Sensor says", 14),
    ("Bridge believes (after its own read)", 22),
    ("Button says", 11),
    ("Intent sent", 11),
    ("Bridge outcome", 14),
    ("Door action", 12),
    ("Animation sequence", 44),
    ("Status message shown", 36),
    ("Total duration", 26),
    ("Colour after settling", 14),
    ("Notes", 56),
]
header(ws, COLS)
ws.freeze_panes = "C2"
N = len(COLS)


def group(title):
    r = ws.max_row + 1
    ws.cell(row=r, column=1, value=title).font = GROUP
    for c in range(1, N + 1):
        ws.cell(row=r, column=c).fill = GFILL
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=N)


def row(vals, fill=None):
    ws.append(vals)
    r = ws.max_row
    for c in range(1, N + 1):
        cell = ws.cell(row=r, column=c)
        cell.alignment = TOP
        cell.border = THIN
        if fill is not None:
            cell.fill = fill


group("A - CLIENT AND BRIDGE AGREE, DOOR AT REST (the everyday cases)")
row([
    "A1", "Closed", "Closed", "Closed", "Open", "open", "Moved", "Open (up)",
    "Grey steady for BLOCK_PRESS_ON_OPEN, then Orange breathing for the travel estimate",
    "Silent for the round trip, then Opening...",
    "BLOCK_PRESS_ON_OPEN + travel + SETTLE_MARGIN", "Orange",
    "The normal open, and the ONLY case that gets the guard - lifting from shut. "
    "Grey from the very first frame: the client is what asked for the guard, so it "
    "knows before it sends. Silent until the bridge replies because the words are "
    "the bridge's to own.",
])
row([
    "A2", "Open", "Not closed", "Open", "Close", "close", "Moved", "Close (down)",
    "White breathing for the travel estimate", "Closing...",
    "travel + SETTLE_MARGIN", "White",
    "No guard - the door is already off the floor.",
])

group("B - CLIENT IS STALE, THE BRIDGE CORRECTS IT (the premise check)")
row([
    "B1", "Closed", "Not closed", "Open", "Close", "open", "Interrupted", "None",
    "Yellow BLINKING for BLOCK_PRESS_ON_WARN, then Orange steady",
    "Already open, then Push again to close",
    "BLOCK_PRESS_ON_WARN", "Orange",
    "Nothing moved. A hard blink because it has to be caught by somebody who has "
    "already looked away and is reaching for the door handle.",
])
row([
    "B2", "Open", "Closed", "Closed", "Open", "close", "Interrupted", "None",
    "Yellow BLINKING for BLOCK_PRESS_ON_WARN, then White steady",
    "Already closed, then Push again to open",
    "BLOCK_PRESS_ON_WARN", "White",
    "The same correction the other way round.",
])
row([
    "B3", "Open (corrected by B1)", "Not closed", "Open", "Close", "close",
    "Moved", "Close (down)",
    "White breathing for the travel estimate", "Closing...",
    "travel + SETTLE_MARGIN", "White",
    "The push-again going through. The offer stands for CONFIRM_WINDOW on the "
    "bridge, far longer than the words stay on screen - deliberately two different "
    "numbers, because a message that outstays its welcome reads as a frozen screen.",
])

group("C - PRESSED WHILE THE DOOR IS MOVING")
row([
    "C1", "Opening", "Not closed", "Opening - still believes it", "Stop", "stop",
    "Moved", "Stop",
    "Yellow steady", "Stopped partway", "immediate - nothing is travelling", "Yellow",
    "The everyday stop. The press matches what the bridge offers, so it goes "
    "through. RESOLVED 2026-11-27: your sheet said no action; a press while moving "
    "stops it.",
])
row([
    "C2", "Closing", "Not closed", "Closing - still believes it", "Stop", "stop",
    "Moved", "Stop",
    "Yellow steady", "Stopped partway", "immediate", "Yellow",
    "As C1, and the one that matters most: stopping a closing door is what you do "
    "when something is underneath it.",
])
row([
    "C3", "Opening - animation overran", "Not closed",
    "Open - the bridge has already settled", "Close", "stop", "Interrupted", "None",
    "Yellow BLINKING for BLOCK_PRESS_ON_WARN, then Orange steady",
    "Already open, then Push again to close",
    "BLOCK_PRESS_ON_WARN", "Orange",
    "YOUR QUESTION: the user expected a stop, but it had already finished. Nothing "
    "moves - they did not ask to close. The premise check catches it and the offer "
    "says what a second press would really do. So no DOOR action, as your sheet "
    "said, but never silence.",
])
row([
    "C4", "Closing - animation overran", "Closed", "Closed - the switch settled it",
    "Open", "stop", "Interrupted", "None",
    "Yellow BLINKING for BLOCK_PRESS_ON_WARN, then White steady",
    "Already closed, then Push again to open",
    "BLOCK_PRESS_ON_WARN", "White",
    "The same, the other way round. Here the reed switch settles it outright.",
])
row([
    "C5", "Opening", "Not closed",
    "Opening - but the door has ACTUALLY finished", "Stop", "stop", "Moved",
    "The pulse starts it CLOSING",
    "White breathing for the travel estimate", "Closing...",
    "travel + SETTLE_MARGIN", "White",
    "NAMED HAZARD. The estimate has not elapsed but the door is already open, so a "
    "press meant to STOP becomes a CLOSE. Mitigated, not eliminated: open_seconds "
    "leans LOW on purpose - guessing short stops a door that is still moving, which "
    "is harmless; guessing long closes one that has finished, which is not. Widening "
    "UP makes this MORE likely, not less.",
], WARN)

group("D - STOPPED PARTWAY   *** ADDED ***")
row([
    "D1", "Stopped (was opening)", "Not closed", "Stopped, last direction UP",
    "Close", "close", "Moved", "Close (down)",
    "White breathing for the REMAINING travel", "Closing...",
    "remaining travel + SETTLE_MARGIN", "White",
    "The opener alternates: stopped on the way up, so the next press closes.",
], ADDED)
row([
    "D2", "Stopped (was closing)", "Not closed", "Stopped, last direction DOWN",
    "Open", "open", "Moved", "Open (up)",
    "Orange breathing for the REMAINING travel - NO grey window", "Opening...",
    "remaining travel + SETTLE_MARGIN", "Orange",
    "NO GUARD. Already off the floor, so the reversal-into-concrete hazard does not "
    "exist. This is the exception you specified, and it is why the guard keys off "
    "believed-shut rather than off the word open.",
], ADDED)
row([
    "D3", "Stopped", "Not closed", "Stopped, direction NONE", "Press", "(none)",
    "Moved", "Pulse",
    "Whatever colour comes back", "per the door", "per the door", "per the door",
    "Direction genuinely unknown, so no premise is declared, the check is skipped, "
    "and the pulse always goes through.",
], ADDED)

group("E - SOMEBODY ELSE IS MID-PRESS   *** ADDED ***")
row([
    "E1", "anything", "anything", "holding", "-", "as believed", "Held", "None",
    "FLASH grey for BLOCK_PRESS_ON_WARN, then grey steady for the seconds the "
    "bridge says are left",
    "Already open. Holding 2s - the reason first, then the wait",
    "BLOCK_PRESS_ON_WARN, then whatever the bridge reports as remaining",
    "colour of the door the bridge reports",
    "Another phone, or the wall button, pressed moments ago. The user could not "
    "have known, so by the unexpected rule it flashes. The reason leads for the "
    "same reason: a bare wait reads as a button that stopped working for no "
    "visible cause.",
], ADDED)

group("F - THE CLOSE DID NOT COMPLETE   *** ADDED ***")
row([
    "F1", "Closing", "Still not closed, DOWN + CLOSE_GRACE after the pulse",
    "Not closed, closeFailed, direction NONE", "Press", "(none)", "Moved", "Pulse",
    "FLASH red for BLOCK_PRESS_ON_WARN, then red steady",
    "Close did not complete", "BLOCK_PRESS_ON_WARN", "Red",
    "An obstruction, or it reversed off something. Nothing observable tells those "
    "apart, so the bridge promises nothing about direction. Red because this is the "
    "door reporting a fault about itself, not a link we cannot reach.",
], ADDED)
row([
    "F2", "Close did not complete (red, closeFailed)", "Not closed",
    "Not closed, closeFailed, direction NONE", "Press", "(none)", "Moved", "Pulse",
    "Yellow breathing for the traverse, then FLASH discovered state for "
    "BLOCK_PRESS_ON_WARN, then steady",
    "Moving..., then Closed or Not closed",
    "max(UP, DOWN) + SETTLE_MARGIN + BLOCK_PRESS_ON_WARN",
    "White (if closed) or Orange (if not closed)",
    "ADDED 2026-12-05: pressing a reported fault pulses with no intent declared "
    "and no open guard. Unlike grey (K1), the fault is shown in red so the owner "
    "is responding to it rather than acting out of habit, and a GET on closeFailed "
    "would re-read closeFailed forever. Neither bridge nor driver knows whether the "
    "opener stopped or reversed, so it breathes yellow while moving and flashes "
    "whichever state the settle read discovers.",
], ADDED)

group("G - THE OPENER IS UNREACHABLE, BUT THE BRIDGE ANSWERS   *** ADDED ***")
row([
    "G1", "anything", "cannot be read", "Position unknown, online = false", "Press",
    "(none)", "Refused (503)", "None",
    "Stays GREY while it asks. Still unreachable: flash RED for BLOCK_PRESS_ON_WARN, then back to grey",
    CANT_REACH, "BLOCK_PRESS_ON_WARN", "Grey",
    "The BRIDGE is fine; the MSG100 is not. RESOLVED 2026-11-27: grey, not red. Grey means we do not know, whoever it is we cannot reach. Red is kept for a fault being REPORTED, plus the flash that says your press failed.",
], ADDED)

group("H - THE BRIDGE ITSELF IS UNREACHABLE   *** ADDED ***")
row([
    "H1", "anything", "-", "-", "-", "as believed", "Unreachable", "None",
    "Grey and unpressable for BLOCK_PRESS_ON_WARN, then Grey and pressable again",
    CANT_REACH_RETRY, "BLOCK_PRESS_ON_WARN", "Grey",
    "Nothing answered, so we know nothing. It must STOP drawing what it last "
    "believed - a door rendered shut because the link died is the worst lie "
    "available. Pressable afterwards because pressing IS the retry; nothing polls.",
], ADDED)

group("I - COLD START, NOTHING KNOWN YET   *** ADDED ***")
row([
    "I1", "nothing (assume-closed ON)", "not asked", "not asked", "-", "-", "-",
    "None", "White steady", "(none)", "0", "White",
    "The default, and it makes no network call at all until somebody presses. Safe "
    "because the press declares open and the bridge checks that against the door it "
    "reads itself.",
], ADDED)
row([
    "I2", "nothing (assume-closed OFF)", "-", "-", "-", "-", "startup read failed",
    "None",
    "Grey and unpressable for BLOCK_PRESS_ON_WARN, then Grey and pressable",
    CANT_REACH_RETRY, "BLOCK_PRESS_ON_WARN", "Grey",
    "Bringing the app to the foreground re-reads and clears this. That is a retry on "
    "a user action, not a poll.",
], ADDED)

group("J - A PRESS THAT DECLARES NOTHING   *** NARROWED 2026-12-05 - see F2 and K1-K3 ***")
row([
    "J1", "non-fault with unknown action", "anything", "anything", "Press", "(none)",
    "a read, never a pulse", "None",
    "Stays grey while it asks, per K1", "per K2 or K3", "per K2 or K3",
    "per K2 or K3",
    "NARROWED 2026-12-05. On 2026-11-27 all ACTION_UNKNOWN states were routed to a "
    "GET (K1-K3). In practice that trapped closeFailed in a permanent read loop, "
    "leaving the door only closable from the wall button. A reported fault (red, "
    "closeFailed) now pulses with no intent declared (see F2); every non-fault "
    "unknown state (unread, offline, or non-fault ACTION_UNKNOWN) still reads "
    "rather than pulses.",
])

group("K - PRESSING A CONTROL THAT KNOWS NOTHING   *** ADDED AND IMPLEMENTED 2026-11-27 ***")
row([
    "K1", "nothing (grey)", "-", "-", "-", "NO PRESS IS SENT - it reads instead",
    "a read", "None",
    "Stays grey while it asks - it promises nothing it cannot keep",
    "unchanged while asking", "until the answer arrives", "per K2 or K3",
    "THE RULE: a press on grey buys information, never movement. The control cannot "
    "know what a pulse would do, so it finds out first. IMPLEMENTED: Pulsing.interrupt() "
    "checks pulse.intent == null before doing anything else and routes to reading() "
    "- opener.pulse() is never called on that path. Previously a client that "
    "believed nothing declared no intent and the bridge treated that as an ordinary "
    "wall-button press, moving the door.",
], ADDED)
row([
    "K2", "nothing (grey)", "still unreachable", "-", "-", "(the read failed)",
    "Unreachable", "None",
    "Flash RED for BLOCK_PRESS_ON_WARN, then back to Grey",
    CANT_REACH_RETRY, "BLOCK_PRESS_ON_WARN", "Grey",
    "The press definitively failed, and red is the loudest thing available. It "
    "returns to grey rather than staying red: red is a claim about the door, and we "
    "still know nothing about the door.",
], ADDED)
row([
    "K3", "nothing (grey)", "answered - say closed", "Closed", "Open",
    "(the read succeeded)", "Ok", "None",
    "FLASH the discovered state for BLOCK_PRESS_ON_WARN, then settle to it steady",
    "Closed", "BLOCK_PRESS_ON_WARN, then CAPTION_LIFE", "White",
    "RESOLVED 2026-11-27, and it overrode my recommendation. Flashing does not mean "
    "something is WRONG - alarm() fires on Already open, where nothing is wrong at "
    "all. It means UNEXPECTED. A grey control has said outright that it does not "
    "know, so the user cannot have held a correct expectation: this is the most "
    "unexpected case in the table. The blink carries this is news; the COLOUR "
    "carries what it is. Nothing moves either way.",
], ADDED)

# --------------------------------------------------------------- sheet 2
ws2 = wb.create_sheet("Configured Durations")
header(ws2, [("Name", 24), ("Seconds", 10), ("Where it lives", 44), ("What it governs", 78)])
for r in [
    ("UP", 12, "bridge config: open_seconds",
     "A full open traverse, and the basis for the REMAINING-travel estimate."),
    ("DOWN", 11, "bridge config: close_seconds", "A full close traverse."),
    ("BLOCK_PRESS_ON_OPEN", 2, "client Pulses.guardSeconds - sent WITH the press",
     "The grey window when lifting from shut, AND what the bridge is asked to hold "
     "for. One number, so the screen and the door cannot disagree."),
    ("BLOCK_PRESS_ON_WARN", 3, "client Pulses.holdSeconds - sent WITH the press",
     "The yellow flash after an interruption, AND what the bridge is asked to hold for."),
    ("BLOCK_PRESS_ON_FAIL", "RETIRED", "was client REMARK_MILLIS, 6 seconds",
     "RETIRED 2026-11-27. Was how long a failure explanation held the control "
     "unpressable. Folded into BLOCK_PRESS_ON_WARN - see Decisions Needed #5."),
    ("SETTLE_MARGIN", 1.5, "client Pulsing.SETTLE_MARGIN_MILLIS",
     "Added to the travel estimate before the ONE settle read, so the door has "
     "finished before anybody looks."),
    ("CLOSE_GRACE", 5, "bridge config: close_grace_seconds",
     "How far past the estimate before a close is declared failed."),
    ("CONFIRM_WINDOW", 120, "bridge Interruption.confirm_seconds",
     "How long push-again stays valid ON THE BRIDGE. Deliberately much longer than "
     "the words stay on screen."),
    ("CAPTION_LIFE", 4, "client HomeSurface.remarkMillis",
     "How long a status message shows before fading. The surface decides; nothing "
     "downstream can ask for longer."),
    ("MAX_HOLD", 10, "bridge api MAX_HOLD_SECONDS",
     "Ceiling on any hold a client may request. A malformed number must not be able "
     "to wedge the door shut."),
]:
    ws2.append(list(r))
body(ws2, 4)
r = ws2.max_row + 2
ws2.cell(row=r, column=1, value="IMPORTANT: UP and DOWN are NOT the animation length.").font = GROUP
note = (
    "The client animates travelSeconds as sent by the bridge, which is the REMAINING "
    "travel rather than a full traverse. Opening a door stopped at 40% animates about "
    "seven seconds, not twelve. Hard-coding UP/DOWN on the client would undo that and "
    "put the tile back to disagreeing with the door."
)
ws2.cell(row=r + 1, column=1, value=note).alignment = TOP
ws2.merge_cells(start_row=r + 1, start_column=1, end_row=r + 1, end_column=4)

# --------------------------------------------------------------- sheet 3
ws3 = wb.create_sheet("Status Messages")
header(ws3, [("Message", 54), ("Shown when", 78), ("Who owns the wording", 40)])
for r in [
    ("Closed", "The reed switch reads closed. The only thing ever directly sensed.",
     "bridge - DoorStatus.label"),
    ("Opening...", "A pulse went out from closed and the estimate has not elapsed.",
     "bridge - DoorStatus.label"),
    ("Open", "An opening traverse completed, by dead reckoning.",
     "bridge - DoorStatus.label"),
    ("Closing...", "A pulse went out to close and the switch has not closed yet.",
     "bridge - DoorStatus.label"),
    ("Moving...",
     "A pulse went out from a stationary state whose last direction was unknown "
     "(such as closeFailed), so the door is travelling in an unpromised direction.",
     "bridge - DoorStatus.label"),
    ("Stopped partway", "A pulse interrupted a traverse.", "bridge - DoorStatus.label"),
    ("Not closed", "The switch says not closed and there is no history to infer more.",
     "bridge - DoorStatus.label"),
    ("Position unknown", "No usable belief at all.", "bridge - DoorStatus.label"),
    ("Close did not complete",
     "Asked to close; the switch never closed within DOWN + CLOSE_GRACE. "
     "OVERRIDES the position label.", "bridge - DoorStatus.label"),
    (CANT_REACH,
     "online = false. The bridge is answering; the opener is not. OVERRIDES everything.",
     "bridge - DoorStatus.label"),
    ("Open / Stop / Close / Press",
     "What the button itself says a press will do. Press whenever no promise can be made.",
     "bridge - DoorStatus.action_label"),
    ("Already closed / Already opening / Already open / Already closing / Already moving",
     "The press declared a premise the bridge could see was wrong. Phrased as the "
     "correction rather than the state, because the point is that it is not what you thought.",
     "bridge - interruption message"),
    ("Stopped partway / Position unknown",
     "The same correction, for those two positions.", "bridge - interruption message"),
    ("FLASHING, as a rule",
     "Flashing means UNEXPECTED - not wrong, and not bad. alarm() fires on Already "
     "open, where nothing is broken. It fires whenever the user is told something "
     "they were not in a position to anticipate, in response to their own press. The "
     "colour says WHAT; the blinking says this is news.",
     "the rule behind yellow blink, the red failure flash and K3"),
    ("Push again to open / stop / close",
     "Offered once the flash ends, saying what a SECOND press would really do.",
     "bridge - Interruption.recovery_label"),
    ("Already open. Holding 2s",
     "A press arrived during a hold. The reason leads because this client may never "
     "have been told about the pause.", BRIDGE_OWNS),
    (CANT_REACH_RETRY,
     "Nothing answered at all. NOT the same as the bridge reporting the opener "
     "unreachable - that one is red and comes with a position.", "client - BridgeClient"),
    (TOKEN_REJECTED,
     "A 401. The credential is wrong, and it will be wrong at every address, so "
     "failover does not retry it.", "client - BridgeClient"),
    ("No garage address configured", "Nothing has been set up yet.",
     "client - BridgeClient"),
]:
    ws3.append(list(r))
body(ws3, 3)

# --------------------------------------------------------------- sheet 4
ws4 = wb.create_sheet("Impossible Combinations")
header(ws4, [("Combination", 58), ("Why it cannot happen", 106)])
for r in [
    ("Sensor CLOSED + bridge believes anything but Closed",
     "refresh() reads the switch at the top of every request, and the first branch "
     "moves the position to CLOSED whenever it reads closed - before any decision is "
     "taken. The bridge cannot carry a stale not-closed belief through a press."),
    ("Sensor NOT CLOSED + bridge believes Closed",
     "The same read, the other way round. Six rows of the original grid sat here."),
    ("Actual = Open, as something distinct from partway",
     "Nothing observes it. The reed switch reports exactly one bit. OPEN, OPENING, "
     "CLOSING and STOPPED are all inference layered on not-closed - DoorPosition says "
     "exactly that in its own docstring."),
    ("Bridge believes OPEN on first sight of a not-closed door",
     "With no history it says NOT_CLOSED and offers Close. It assumes the common case "
     "for the BUTTON without claiming to know the POSITION."),
    ("The client being wrong in a way that matters",
     "It cannot be. The client declares a premise; the bridge reads the real door and "
     "refuses when they disagree. Client belief drives the screen and the offer - "
     "never the outcome."),
]:
    ws4.append(list(r))
body(ws4, 2)

# --------------------------------------------------------------- sheet 5
ws5 = wb.create_sheet("Decisions Needed")
header(ws5, [("#", 5), ("Question", 54), ("Why it matters", 76), ("My recommendation", 76)])
for r in [
    (1, "RESOLVED - a press while moving stops the door",
     "Your sheet had no action for every moving row, which would make the button "
     "dead during a traverse.",
     "SETTLED 2026-11-27: it stops (C1/C2). And where the animation had overrun and "
     "the door had already settled, the premise check catches it - no movement, but a "
     "correction and an offer rather than silence (C3/C4)."),
    (2, "RESOLVED - an unreachable connector is GREY",
     "Reading it painted red, pressing it painted grey. One condition, two colours.",
     "SETTLED 2026-11-27: grey for both, whoever it is we cannot reach. Red narrows "
     "to a fault being REPORTED - a close that did not complete - plus the flash that "
     "says a press failed."),
    (3, "RESOLVED - an open settles ORANGE, a close settles WHITE",
     "Your sheet had them the other way round on the four action rows, while every "
     "non-action row was consistent.",
     "SETTLED 2026-11-27: the correction stands. A fill error rather than a "
     "decision - the colour had been taken from the state at press time."),
    (4, "NARROWED 2026-12-05 - non-fault unknown reads; a reported fault pulses (F2)",
     "After a failed close, or a stop with no known direction, the button says "
     "Press and the bridge offers ACTION_UNKNOWN. Routing ALL of those to GET "
     "left closeFailed un-clearable from the app, because GET only re-read the "
     "same closeFailed state forever.",
     "SETTLED 2026-12-05: a non-fault unknown state (unread, unreachable, or "
     "non-fault ACTION_UNKNOWN) reads and never pulses (J1, K1-K3). A reported "
     "fault (closeFailed, red tile) pulses with no intent declared (F2): the "
     "owner is acting on a red fault already on screen rather than pressing out "
     "of habit, and the settle read flashes whichever state the door lands in."),
    (5, "RESOLVED - one attention beat, BLOCK_PRESS_ON_WARN",
     "A failure held the control for six seconds while a warning flashed for three.",
     "SETTLED 2026-11-27: the six-second hold is retired and everything uses the "
     "one three-second beat. Two numbers three seconds apart is a distinction "
     "nobody perceives, and fewer numbers is fewer things that can disagree."),
    (6, "RESOLVED - on recovery, FLASH the discovered state",
     "I argued for settling quietly, on the grounds that flashing good news dilutes "
     "the signal. That rested on flashing meaning something is WRONG, which it does "
     "not: alarm() fires on Already open, where nothing is wrong.",
     "SETTLED 2026-11-27, against my recommendation and correctly. Flashing means "
     "UNEXPECTED. A grey control has said it does not know, so the user cannot have "
     "had a correct expectation - this is the most unexpected case there is. Flash "
     "the discovered state for BLOCK_PRESS_ON_WARN, then settle. Still nothing moves."),
    (8, "RESOLVED - E1 and F1 flash as well",
     "If flashing means unexpected, it is not only K3: a hold opened by another "
     "device, and a close that did not complete, are both things the user had no "
     "way to anticipate.",
     "SETTLED 2026-11-27: both flash, in their own colours, for "
     "BLOCK_PRESS_ON_WARN before settling. This keeps the rule whole rather than "
     "half-kept - and half-kept rules are how the appearance table started growing "
     "a row per situation in the first place."),
    (7, "RESOLVED - a press on grey reads, it does not pulse",
     "outOfTouch was pressable precisely because pressing IS the retry, nothing "
     "polls. Under K1 the press still retries - it retries the READ.",
     "SETTLED 2026-11-27: accepted. From the car it costs one extra press when out "
     "of touch - press to learn, press to act - and it removes the case where "
     "somebody moves a door whose state they could not see."),
    (9, "THE PRINCIPLE BEHIND ALL OF THE ABOVE",
     "Nine rulings were made across two sittings. They are not nine rules.",
     "A CONTROL NEVER ACTS ON SOMETHING THE USER COULD NOT HAVE ANTICIPATED, AND "
     "SAYS SO WHENEVER SOMETHING UNANTICIPATED HAPPENS. Everything here derives "
     "from it: a press on grey reads first (K1); a wrong premise is refused and "
     "corrected (B, C3, C4); a direction nobody can predict still pulses, because "
     "the state WAS shown and the wall button is no better informed (#4); and "
     "anything the user could not have seen coming flashes (E1, F1, K2, K3). When a "
     "new case turns up, derive it from this rather than adding a row."),
]:
    ws5.append(list(r))
body(ws5, 4)

# --------------------------------------------------------------- sheet 6
#
# A point-in-time reference - Brad's draft, exactly as submitted, kept so
# the corrected sheet can be diffed against it. SRC is a session temp path
# and does not survive past the session that attached it, so once it is
# gone this is rebuilt from the OUTPUT file's own copy of the sheet rather
# than lost - the reference only needs to be captured once, not re-read
# from the original every time this regenerates.
ws6 = wb.create_sheet("Original (as submitted)")
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def colnum(ref):
    n = 0
    for ch in re.match(r"([A-Z]+)", ref).group(1):
        n = n * 26 + ord(ch) - 64
    return n


if os.path.exists(SRC):
    z = zipfile.ZipFile(SRC)
    shared = []
    for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(NS + "si"):
        shared.append("".join(t.text or "" for t in si.iter(NS + "t")))
    for rowel in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).iter(NS + "row"):
        cells = {}
        maxc = 0
        for c in rowel.findall(NS + "c"):
            cn = colnum(c.get("r"))
            maxc = max(maxc, cn)
            v = c.find(NS + "v")
            if c.get("t") == "s" and v is not None:
                cells[cn] = shared[int(v.text)]
            elif v is not None:
                cells[cn] = v.text
        ws6.append([cells.get(i, "") for i in range(1, maxc + 1)])
elif os.path.exists(OUT):
    from openpyxl import load_workbook

    old = load_workbook(OUT)["Original (as submitted)"]
    for rowel in old.iter_rows(values_only=True):
        ws6.append(list(rowel))
else:
    ws6.append(["SRC is gone and there is no prior OUT to carry forward from."])

for i in range(1, 11):
    ws6.column_dimensions[chr(64 + i)].width = 24
for c in range(1, 11):
    ws6.cell(row=1, column=c).font = HEAD
    ws6.cell(row=1, column=c).fill = HFILL
ws6.freeze_panes = "A2"
body(ws6, 10)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
wb.save(OUT)
print("wrote", OUT)
print("sheets:", wb.sheetnames)
print("press-response rows:", ws.max_row)

"""Keyboard for UI tests: names (RIGHT, ENTER...), +seconds pauses, and
'text:...' to type characters (lowercase, digits, - . : / , space)."""
import sys
import time

from evdev import UInput
from evdev import ecodes as e

CH = {c: getattr(e, "KEY_" + c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"}
CH.update({"-": e.KEY_MINUS, ".": e.KEY_DOT, "/": e.KEY_SLASH, ",": e.KEY_COMMA, " ": e.KEY_SPACE})
NAMED = ["RIGHT", "LEFT", "UP", "DOWN", "ENTER", "ESC", "PAGEDOWN", "PAGEUP", "MENU", "COMPOSE", "BACKSPACE", "TAB", "F1", "F2", "F3"]
ui = UInput({e.EV_KEY: list(set(CH.values()) | {getattr(e, "KEY_" + k) for k in NAMED} | {e.KEY_LEFTSHIFT, e.KEY_SEMICOLON})},
            name="bf-test-typer")
time.sleep(1.0)
def tap(c, shift=False):
    if shift: ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 1)
    ui.write(e.EV_KEY, c, 1); ui.syn(); time.sleep(0.03); ui.write(e.EV_KEY, c, 0)
    if shift: ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 0)
    ui.syn(); time.sleep(0.12)
for a in sys.argv[1:]:
    if a.startswith("+"): time.sleep(float(a[1:])); continue
    if a.startswith("text:"):
        for ch in a[5:]:
            if ch == ":": tap(e.KEY_SEMICOLON, True)
            else: tap(CH[ch])
        continue
    tap(getattr(e, "KEY_" + a)); time.sleep(0.35)
time.sleep(0.5); ui.close()

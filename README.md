# mfbar
a bar I made
padding	Overrides the inner padding for this module.
tray	Name of a [trays.NAME] to open when the module is clicked.
on_click, on_middle, on_right	Shell command for a left, middle or right click.
on_scroll_up, on_scroll_down	Shell command for the scroll wheel while the mouse is over the module.

Built-in types
Type	Options	Default interval
clock	fmt: a strftime pattern, default "%a %d %b  %H:%M"	1
cpu	none	2
ram	none	3
battery	none (shows nothing without a battery)	30
exec	cmd: shell command, whose first-line output becomes the text	2
workspaces	active, idle, urgent (glyphs), names = true for names instead of dots	event-driven
uptime	none	30
combo	modules and separator, described below	1

Scrolling text applies to any module:
Key	Default	Meaning
max_width	none	Width of the viewport in px. If the text is wider than this, it slides.
always_scroll	false	Slide even when the text fits. If max_width is missing, 200 is used.
scroll_speed	40	Pixels per second.
scroll_gap	40	Empty space between one copy of the text and the next.
direction	"left"	"left" or "right".
fill	false	Stretch the module over all the free width on the bar. Combine it with always_scroll. A fill module in center starts right after the left modules.

A scrolling module's text moves, so a click's position inside it no longer matches the text. That is why workspaces shouldn't scroll.

combo: one long text from several modules
toml

[modules.strip]
type = "combo"
modules = ["msg", "cpu", "ram", "clock"]   # order matters; each needs its own block or built-in type
separator = "   •   "
fill = true
always_scroll = true

The listed modules are not placed in [layout]. Only the combo is. Each child keeps its own format and interval. A child's scroll options, clicks and tray are ignored, because the combo is the box that users see and click.
[trays.NAME]: dropdown panels
toml

[trays.audio]
width = 300
[[trays.audio.widgets]]
type = "slider"
label = "Vol"
get = "wpctl get-volume @DEFAULT_AUDIO_SINK@ | awk '{print $2*100}'"
cmd = "wpctl set-volume @DEFAULT_AUDIO_SINK@ {}%"
[[trays.audio.widgets]]
type = "button"
label = "Mute"
cmd = "wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"

Key	Default	Meaning
width	320	Tray width in px.
gap	0	Extra distance between the bar and the tray.
duration	220	Slide animation time, in ms.
autoclose	true	Close 0.6 s after the mouse leaves.

Widget types (each one is a [[trays.NAME.widgets]] block):
Type	Keys
label	text, or exec (command whose output is shown, refreshed each time the tray opens), mono = true for a monospace font
button	label, cmd
buttons	items = [{ label = "Lock", cmd = "..." }, ...]
slider	label, min (0), max (100), get (command that prints the current value), cmd (where {} is the new value)

A tray appears under the module that opened it, centered on it and kept on screen. Only one is open at a time. It closes when you click the module again, press Escape, or move the mouse away.
Styling trays: style.css

Trays are normal GTK widgets, so they are styled with CSS. Useful selectors: window.pybar, window.tray, window.tray-up (a tray above a bottom bar), .tray-body, .tray-label, .tray-label.mono, .tray-body button, .tray-body scale.
Writing a plugin module

Drop a .py file into ~/.config/pybar/modules/. These names are available without importing: module, Module, sh (run a command and return its output), run (start a command), GLib.
python

@module("uptime")
class Uptime(Module):
    interval = 30                      # seconds between update() calls
    def update(self):
        s = float(open("/proc/uptime").read().split()[0])
        self.set(f"up {int(s // 3600)}h{int(s % 3600 // 60):02d}m")

Use it with type = "uptime". Optional hooks: press(self, x, button) (a click, where x is measured from the text's left edge; return True if handled) and wheel(self, dy) (scroll). Call self.set(text) from the main thread, or via GLib.idle_add(self.set, text) from a worker thread.
Presets

examples/ultrathin.toml, thin.toml, and one-strip.toml are complete configs. Use one with:
sh

cp ~/.local/share/pybar/examples/one-strip.toml ~/.config/pybar/config.toml
pkill -USR1 -f pybar.py

Troubleshooting

    Nothing appears: run pybar in a terminal and read the output. A second copy of pybar just exits because the bar is single-instance, so run pkill -f pybar.py first.
    Doesn't start from autostart: use the full path to the launcher (see Install).
    Gdk-WARNING ... portal lines: harmless. They mean xdg-desktop-portal isn't running.
    Workspaces module empty: it needs pywayland and a compositor with ext-workspace-v1. The terminal prints which of the two is missing.
    Text clipped at the top or bottom: raise height or lower the font size.
    A module disappears: its text is empty, for example nothing is playing or an exec command failed.

Limits

Top or bottom position only, one bar (the compositor picks the screen), no system tray (StatusNotifier) and no notifications.

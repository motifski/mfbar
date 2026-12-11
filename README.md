# mfbar

A lightweight, customizable status bar with support for built-in modules, scrolling text, dropdown trays, and custom Python modules.

## Built-in Modules

mfbar includes several built-in module types.

| Type | Options | Default Interval |
|---|---|---:|
| `clock` | `fmt`: A `strftime` pattern. Defaults to `"%a %d %b  %H:%M"` | 1s |
| `cpu` | None | 2s |
| `ram` | None | 3s |
| `battery` | None (shows nothing if no battery is detected) | 30s |
| `exec` | `cmd`: Shell command whose first-line output becomes the module text | 2s |
| `workspaces` | `active`, `idle`, `urgent` (glyphs), `names = true` to display names instead of dots | Event-driven |
| `uptime` | None | 30s |
| `combo` | `modules` and `separator`, described below | 1s |

## Module Options

The following options can be configured for individual modules:

| Option | Description |
|---|---|
| `padding` | Overrides the inner padding for this module. |
| `tray` | Name of a `[trays.NAME]` section to open when the module is clicked. |
| `on_click` | Shell command executed on left-click. |
| `on_middle` | Shell command executed on middle-click. |
| `on_right` | Shell command executed on right-click. |
| `on_scroll_up` | Shell command executed when scrolling up over the module. |
| `on_scroll_down` | Shell command executed when scrolling down over the module. |

## Scrolling Text

Scrolling text options can be applied to any module.

| Option | Default | Description |
|---|---|---|
| `max_width` | None | Maximum viewport width in pixels. Text slides when it exceeds this width. |
| `always_scroll` | `false` | Scroll even when the text fits. If `max_width` is missing, 200px is used. |
| `scroll_speed` | `40` | Scrolling speed in pixels per second. |
| `scroll_gap` | `40` | Empty space between repeated copies of the text. |
| `direction` | `"left"` | Scrolling direction: `"left"` or `"right"`. |
| `fill` | `false` | Stretch the module across all available space on the bar. Combine with `always_scroll`. |

A `fill` module positioned in the center starts immediately after the left-side modules.

**Note:** A scrolling module's text moves, so the mouse position no longer corresponds to the original text position. For this reason, workspaces should not use scrolling.

## Combo Modules

A combo module combines several modules into one continuous line of text.

### Example

```toml
[modules.strip]
type = "combo"
modules = ["msg", "cpu", "ram", "clock"]
separator = "   •   "
fill = true
always_scroll = true
```

The order of modules in the `modules` list determines their display order. Each module must have its own configuration block or use a built-in type.

Only the combo module needs to be placed in `[layout]`. Its children do not need separate layout entries.

Each child retains its own formatting and update interval. However, child-specific scrolling options, click actions, and trays are ignored because the combo itself is the visible and interactive module.

## Dropdown Trays

Dropdown trays are configurable panels that open when a module is clicked.

Trays are defined using `[trays.NAME]`.

### Example Configuration

```toml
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
```

### Tray Options

| Option | Default | Description |
|---|---:|---|
| `width` | `320` | Tray width in pixels. |
| `gap` | `0` | Additional distance between the bar and tray. |
| `duration` | `220` | Slide animation duration in milliseconds. |
| `autoclose` | `true` | Close the tray 0.6 seconds after the mouse leaves. |

### Widget Types

Each widget is defined using a `[[trays.NAME.widgets]]` block.

| Type | Options | Description |
|---|---|---|
| `label` | `text` or `exec`, `mono = true` | Displays text or the output of a command. Commands are refreshed whenever the tray opens. |
| `button` | `label`, `cmd` | Displays a button that executes a shell command. |
| `buttons` | `items` | Displays multiple buttons. Each item has a `label` and `cmd`. |
| `slider` | `label`, `min`, `max`, `get`, `cmd` | Displays a slider. `get` retrieves the current value, while `cmd` receives the new value through `{}`. |

### Tray Behavior

- A tray appears beneath the module that opened it.
- Trays are centered on their parent module and automatically kept on-screen.
- Only one tray can be open at a time.
- Clicking the parent module again closes the tray.
- Pressing `Escape` closes the tray.
- Moving the mouse away closes the tray when autoclose is enabled.

### Styling Trays

Trays are normal GTK widgets and can be styled through `style.css`.

Useful CSS selectors:

| Selector | Description |
|---|---|
| `window.pybar` | Main bar window. |
| `window.tray` | Tray window. |
| `window.tray-up` | Tray positioned above a bottom bar. |
| `.tray-body` | Main tray content. |
| `.tray-label` | Tray labels. |
| `.tray-label.mono` | Monospace tray labels. |
| `.tray-body button` | Buttons inside trays. |
| `.tray-body scale` | Sliders inside trays. |

## Custom Python Modules

You can create your own modules using Python.

To install a custom module, place a `.py` file inside:

```text
~/.config/pybar/modules/
```

The following names are available without importing them:

- `module`
- `Module`
- `sh` — Runs a command and returns its output.
- `run` — Starts a command.
- `GLib`

### Example: Custom Uptime Module

```python
@module("uptime")
class Uptime(Module):
    interval = 30  # Seconds between update() calls

    def update(self):
        s = float(open("/proc/uptime").read().split()[0])
        self.set(
            f"up {int(s // 3600)}h"
            f"{int(s % 3600 // 60):02d}m"
        )
```

You can then use your custom module in your configuration:

```toml
[modules.uptime]
type = "uptime"
```

### Optional Hooks

Custom modules can implement additional interaction methods:

```python
def press(self, x, button):
    ...
```

Handles mouse clicks.

- `x` is measured from the left edge of the module's text.
- `button` identifies the mouse button.
- Return `True` if the event was handled.

```python
def wheel(self, dy):
    ...
```

Handles mouse-wheel events.

### Updating Module Text

Use `self.set(text)` to update module text from the main thread.

If updating from a worker thread, use:

```python
GLib.idle_add(self.set, text)
```

## Presets

mfbar includes several example configurations:

- `examples/ultrathin.toml`
- `examples/thin.toml`
- `examples/one-strip.toml`

These are complete configurations that can be copied and used immediately.

### Using a Preset

For example, to use the `one-strip.toml` configuration:

```bash
cp ~/.local/share/pybar/examples/one-strip.toml \
   ~/.config/pybar/config.toml

pkill -USR1 -f pybar.py
```

## Troubleshooting

| Problem | Solution |
|---|---|
| Nothing appears | Run `pybar` in a terminal and check the output for errors. |
| A second instance won't start | mfbar is single-instance. Run `pkill -f pybar.py` before starting another copy. |
| Doesn't start from autostart | Use the full path to the launcher (see installation instructions). |
| `Gdk-WARNING` portal messages | Usually harmless. They indicate that `xdg-desktop-portal` isn't running. |
| Workspaces module is empty | Requires `pywayland` and a compositor supporting `ext-workspace-v1`. The terminal will indicate which dependency is missing. |
| Text is clipped at the top or bottom | Increase the bar height or decrease the font size. |
| A module disappears | Its output is empty, such as when nothing is playing or an `exec` command fails. |

## Limitations

mfbar currently has the following limitations:

- Supports top or bottom positioning only.
- Supports one bar at a time.
- The compositor determines which screen the bar appears on.
- No system tray (StatusNotifier) support.
- No notification support.

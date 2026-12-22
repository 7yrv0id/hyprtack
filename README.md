# hyprtack

**English** | [简体中文](READMEZH.md)

Snipaste-style screenshots for [Hyprland](https://hypr.land): freeze the screen, select a region, then
copy it, save it, or **pin it to your desktop** as a floating window.

![Selecting a region, with the toolbar below it](docs/toolbar.png)

| Pick a window or a colour | Pin a capture on top |
|---|---|
| ![A window highlighted under the pointer, with the loupe](docs/hover.png) | ![A pinned capture with its menu open](docs/pin.png) |

## Features

- **Freezes every monitor at once.** Start a capture on one monitor and select on any other, including
  layouts with mixed scales, rotation and negative coordinates.
- **Snaps to windows and bars.** Hover to highlight, click to select, or drag your own region.
- **Loupe** with pixel coordinates and colour. Press `C` to copy the hex value.
- **Pins are real windows.** Move, zoom, rotate or fade them; Super+drag works as on any other window.
- **Fast.** A resident process shows the frozen screen in roughly 140 ms on two monitors.

## Requirements

- Hyprland with the **Lua config** (`hyprland.lua`). Developed on 0.57. The older `hyprland.conf`
  syntax is not supported: placing pins and hiding the pointer rely on Lua dispatchers.
- Python 3, PyGObject, pycairo, GTK 4, gtk4-layer-shell, grim, wl-clipboard, libnotify
- JetBrainsMono Nerd Font, for the toolbar icons

On Arch Linux, the only distribution it has been tested on:

```sh
sudo pacman -S --needed python-gobject python-cairo gtk4 gtk4-layer-shell grim wl-clipboard libnotify ttf-jetbrains-mono-nerd
```

## Install

```sh
git clone https://github.com/7yrv0id/hyprtack.git
cd hyprtack
./install.sh
```

The script asks before each change outside `~/.local`. It checks the dependencies (and offers to install
them on Arch), installs hyprtack into `~/.local`, adds `~/.config/hypr/hyprtack.lua` with one line in
`hyprland.lua` to load it (after a backup), and starts hyprtack.

- **Update:** `git pull && ./install.sh`. Your key settings are kept.
- **Uninstall:** `./install.sh --uninstall`

<details>
<summary>Manual or system-wide install</summary>

Run `make install`, or `sudo make install PREFIX=/usr/local`. Then add the contents of
[`examples/hyprland.lua`](examples/hyprland.lua) to `~/.config/hypr/hyprland.lua` and log in again.
`make uninstall` with the same `PREFIX` removes it.

</details>

## Usage

| Key | Mode | What happens |
|---|---|---|
| `Super+Shift+S` | full | Freeze, select, adjust, then Pin / Save / Copy |
| `Print` | quick | Freeze, select; on release, copy **and** save, with no further UI |

Screenshots are saved to `~/Pictures/Screenshots/YYYYmmdd-HHMMSS.png`.

### Changing the keys

The keys are at the top of `~/.config/hypr/hyprtack.lua`. Edit the text in quotes and save;
Hyprland applies it right away.

```lua
local key_full  = "SUPER + SHIFT + S"
local key_quick = "Print"
```

### While selecting

| Input | Action |
|---|---|
| Click / drag | Select the highlighted window / a region |
| Drag a handle / inside | Resize / move the selection |
| Arrows, `Shift`+arrows | Move / resize by 1 px |
| `Enter`, `Ctrl+C`, double-click | Copy |
| `Ctrl+S` | Save |
| `C` | Copy the colour under the pointer |
| Right click | Clear the selection, or exit if there is none |
| `Esc` | Exit |

### On a pin

| Input | Action |
|---|---|
| Drag | Move, across monitors too |
| Wheel / `Ctrl`+wheel | Zoom about the pointer / change opacity |
| `R` / `1` | Rotate 90° / original size |
| `Ctrl+C` / `Ctrl+S` | Copy / save |
| Right click | Menu |
| Double-click, `Esc` | Close |

Pins last as long as the hyprtack process does.

### Commands and settings

Any of these can be bound to a key:

```sh
hyprtack full         # select, then pin / save / copy
hyprtack quick        # select; copy and save on release
hyprtack close-pins   # close every pin
hyprtack quit         # stop the resident process
```

Environment variables, read when hyprtack starts:

- `HYPRTACK_DIR`: where to save screenshots
- `HYPRTACK_DEBUG=1`: print capture timings to stderr

## Development

`bin/hyprtack` also runs straight from a checkout. `make test` runs the unit tests, which need no display.

Some non-obvious choices:

- With `cursor.no_hardware_cursors`, Hyprland paints the pointer into captured frames. hyprtack moves the
  pointer aside for a moment, captures that small area again and patches it in.
- The launcher preloads gtk4-layer-shell, which must load before libwayland. Child processes don't
  inherit it, because it slows grim down considerably.
- Pins are placed over Hyprland's IPC, and stay transparent until they are in position.

Planned: annotations (rectangle, arrow, pen, text, mosaic).

## License

[MIT](LICENSE) © 7yrv0id. Inspired by [Snipaste](https://www.snipaste.com); not affiliated with it.

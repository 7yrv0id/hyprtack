#!/usr/bin/env bash
# Install, update or uninstall hyprtack for the current user. Run ./install.sh --help.
set -euo pipefail

app=io.github._7yrv0id.hyprtack
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
prefix=${PREFIX:-$HOME/.local}
bin=$prefix/bin/hyprtack
hypr=${XDG_CONFIG_HOME:-$HOME/.config}/hypr
main=$hypr/hyprland.lua
conf=$hypr/hyprtack.lua
line='require("hyprtack")  -- added by hyprtack install.sh'
packages=(python-gobject python-cairo gtk4 gtk4-layer-shell grim wl-clipboard libnotify glib2 make
          ttf-jetbrains-mono-nerd)
yes=0 action=install

usage() {
    cat <<'EOF'
Usage: ./install.sh [--yes] [--uninstall]

Installs hyprtack into ~/.local (or $PREFIX) and hooks it into Hyprland's Lua
config. Run it again after `git pull` to update; your key settings are kept.

  --yes         answer yes to every question
  --uninstall   remove hyprtack and its config line
  --help        show this help
EOF
}

say()  { printf '\033[1m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m==> %s\033[0m\n' "$*" >&2; }
die()  { printf '\033[1;31m==> %s\033[0m\n' "$*" >&2; exit 1; }

# Without a terminal nobody can answer, so the answer is no.
ask() {
    [ "$yes" = 1 ] && return 0
    [ -t 0 ] || { warn "$1 Skipped: no terminal to ask on (use --yes)."; return 1; }
    local reply
    read -r -p "$1 [y/N] " reply
    [[ $reply == [yY]* ]]
}

running() { busctl --user status "$app" >/dev/null 2>&1; }

check_dependencies() {
    local missing=() cmd
    if command -v pacman >/dev/null; then
        mapfile -t missing < <(pacman -T "${packages[@]}" || true)
        [ ${#missing[@]} = 0 ] && return 0
        say "Missing packages: ${missing[*]}"
        ask "Install them with sudo pacman -S?" || die "Install them, then run this again."
        sudo pacman -S --needed "${missing[@]}"
        return
    fi
    for cmd in make grim wl-copy notify-send gapplication; do
        command -v "$cmd" >/dev/null || missing+=("$cmd")
    done
    /usr/bin/python3 -c 'import cairo, gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")' 2>/dev/null ||
        missing+=("Python 3 with PyGObject, pycairo, GTK 4 and gtk4-layer-shell")
    [ ${#missing[@]} = 0 ] && return 0
    warn "Missing:"
    printf '  - %s\n' "${missing[@]}" >&2
    die "Install these with your package manager, then run this again."
}

configure() {
    if [ ! -e "$main" ]; then
        warn "$main not found. hyprtack needs Hyprland's Lua config; hyprland.conf is not supported."
        warn "Once you use the Lua config, run this again."
        return
    fi
    # No grep -q here: it exits early, and pipefail would turn that into "not found".
    if grep -vE '^[[:space:]]*--' "$main" | grep 'hyprtack' >/dev/null; then
        say "hyprland.lua already loads hyprtack: left unchanged."
        return
    fi
    if ! ask "Add hyprtack to $main (a backup is made first)?"; then
        say "Add the contents of examples/hyprland.lua to your config yourself."
        return
    fi
    if [ -e "$conf" ]; then
        say "Keeping your existing $conf"
    else
        sed "s|^local hyprtack = .*|local hyprtack = \"$bin\"|" "$here/examples/hyprland.lua" > "$conf"
        say "Wrote $conf (change the keys there)"
    fi
    local backup
    backup=$main.bak-hyprtack-$(date +%Y%m%d-%H%M%S)
    cp -p "$main" "$backup"
    printf '\n%s\n' "$line" >> "$main"
    say "Updated hyprland.lua; backup: $backup"
    warn "If Super+Shift+S or Print is already bound in your config, both binds will fire: remove one."
}

start() {
    if running; then
        ask "hyprtack is running. Restart it now? This closes open pins." || {
            say "The new version takes effect at your next login."
            return
        }
        "$bin" quit
        for _ in {1..30}; do running || break; sleep 0.1; done
    fi
    if [ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then
        hyprctl reload >/dev/null || true
        hyprctl eval "hl.exec_cmd(\"$bin\")" >/dev/null || true
        for _ in {1..50}; do running && { say "hyprtack is running."; return; }; sleep 0.1; done
        warn "hyprtack did not start. Run $bin in a terminal to see why."
    else
        say "Not inside Hyprland: hyprtack starts at your next login."
    fi
}

uninstall() {
    if running && [ -x "$bin" ]; then "$bin" quit || true; fi
    # Only the exact line this script added; a hand-written setup is yours.
    if [ -e "$main" ] && grep -qxF "$line" "$main"; then
        local rest
        rest=$(mktemp)
        grep -vxF "$line" "$main" > "$rest" || true
        cat "$rest" > "$main"          # keeps symlinks and permissions
        rm -f "$rest"
        say "Removed the hyprtack line from hyprland.lua"
        if [ -e "$conf" ] && ask "Delete $conf too?"; then rm -f "$conf"; fi
    elif [ -e "$main" ] && grep -q 'hyprtack' "$main"; then
        warn "hyprland.lua mentions hyprtack; remove those lines yourself."
    fi
    make -s -C "$here" uninstall PREFIX="$prefix"
    say "hyprtack is uninstalled. Your screenshots were not touched."
}

for arg in "$@"; do
    case $arg in
        -y|--yes)    yes=1 ;;
        --uninstall) action=uninstall ;;
        -h|--help)   usage; exit 0 ;;
        *)           usage >&2; die "Unknown option: $arg" ;;
    esac
done
[ "$(id -u)" != 0 ] || die "Run this as your normal user, not as root."

if [ "$action" = uninstall ]; then
    uninstall
else
    check_dependencies
    make -s -C "$here" install PREFIX="$prefix"
    say "Installed $bin"
    configure
    start
fi

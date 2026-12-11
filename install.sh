#!/usr/bin/env bash
# pybar installer. Usage: ./install.sh [--no-deps] [--no-pywayland] [--uninstall [--purge]]
set -euo pipefail

SRC=$(cd "$(dirname "$0")" && pwd)
PREFIX=${PREFIX:-$HOME/.local/share/pybar}
BIN=${BIN:-$HOME/.local/bin}
CONF=${XDG_CONFIG_HOME:-$HOME/.config}/pybar

DEPS=1; PYWL=1; UNINSTALL=0; PURGE=0
for a in "$@"; do
  case $a in
    --no-deps) DEPS=0 ;;
    --no-pywayland) PYWL=0 ;;
    --uninstall) UNINSTALL=1 ;;
    --purge) PURGE=1 ;;
    -h|--help) sed -n '2p' "$0"; exit 0 ;;
    *) echo "unknown option: $a" >&2; exit 1 ;;
  esac
done

say()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33mwarn:\033[0m %s\n' "$*" >&2; }

if [ "$UNINSTALL" = 1 ]; then
  say "removing $PREFIX and $BIN/pybar"
  rm -rf "$PREFIX"; rm -f "$BIN/pybar"
  if [ "$PURGE" = 1 ]; then say "removing $CONF"; rm -rf "$CONF"; else echo "config kept in $CONF (use --purge to remove)"; fi
  exit 0
fi

# ---- privilege helper
SU=""
if [ "$(id -u)" -ne 0 ]; then
  if command -v sudo >/dev/null 2>&1; then SU=sudo
  elif command -v doas >/dev/null 2>&1; then SU=doas
  fi
fi

# ---- system packages (names are best-effort outside Arch; adjust if your distro differs)
install_deps() {
  if command -v pacman >/dev/null 2>&1; then
    say "pacman: installing dependencies"
    $SU pacman -S --needed --noconfirm gtk4 gtk4-layer-shell python-gobject python-cairo
  elif command -v apt-get >/dev/null 2>&1; then
    say "apt: installing dependencies"
    $SU apt-get update
    $SU apt-get install -y python3 python3-venv python3-gi python3-gi-cairo gir1.2-gtk-4.0 \
      gir1.2-gtk4layershell-1.0 libgtk4-layer-shell0 libwayland-client0
  elif command -v dnf >/dev/null 2>&1; then
    say "dnf: installing dependencies"
    $SU dnf install -y python3 python3-gobject python3-cairo gtk4 gtk4-layer-shell
  elif command -v xbps-install >/dev/null 2>&1; then
    say "xbps: installing dependencies"
    $SU xbps-install -Sy python3 python3-gobject python3-cairo gtk4 gtk4-layer-shell
  else
    warn "no known package manager found. Install by hand: GTK4, gtk4-layer-shell (with GObject typelib),"
    warn "PyGObject and pycairo for Python 3. Then re-run with --no-deps."
    return 1
  fi
}
if [ "$DEPS" = 1 ]; then
  install_deps || warn "dependency install failed or was skipped, continuing"
fi

# ---- copy files
say "installing to $PREFIX"
mkdir -p "$PREFIX/modules" "$BIN" "$CONF"
install -m 755 "$SRC/pybar.py" "$SRC/run.sh" "$PREFIX/"
install -m 644 "$SRC"/modules/*.py "$PREFIX/modules/"
install -m 644 "$SRC/config.toml" "$SRC/style.css" "$PREFIX/"   # shipped defaults / fallback
ln -sf "$PREFIX/run.sh" "$BIN/pybar"

# ---- user config: never overwrite edits
for f in config.toml style.css; do
  if [ -e "$CONF/$f" ]; then echo "keeping existing $CONF/$f"
  else cp "$SRC/$f" "$CONF/$f"; echo "created $CONF/$f"; fi
done
mkdir -p "$CONF/modules"

# ---- pywayland (workspaces module) in a venv that can still see the system PyGObject
if [ "$PYWL" = 1 ]; then
  say "setting up venv with pywayland"
  if python3 -m venv --system-site-packages "$PREFIX/venv" 2>/dev/null \
     && "$PREFIX/venv/bin/pip" install --quiet pywayland; then
    echo "pywayland installed"
  else
    rm -rf "$PREFIX/venv"
    warn "could not install pywayland; the workspaces module will be inactive (retry later without --no-deps)"
  fi
fi

# ---- sanity checks
say "checking"
PY="$PREFIX/venv/bin/python3"; [ -x "$PY" ] || PY=python3
"$PY" - <<'PYEOF' || warn "Python check failed; see message above"
import sys
if sys.version_info < (3, 11): sys.exit("need Python 3.11+ (tomllib), found %d.%d" % sys.version_info[:2])
try:
    import gi, cairo
    gi.require_version("Gtk", "4.0"); gi.require_version("Gtk4LayerShell", "1.0")
    from gi.repository import Gtk, Gtk4LayerShell
    print("GTK4 + gtk4-layer-shell: ok")
except Exception as e:
    sys.exit("missing dependency: %s" % e)
try:
    import pywayland; print("pywayland: ok")
except ImportError:
    print("pywayland: not installed (workspaces module disabled)")
PYEOF

case ":$PATH:" in *":$BIN:"*) ;; *) warn "$BIN is not in your PATH; run $BIN/pybar directly or add it" ;; esac
say "done. Start with: pybar     (edit $CONF/config.toml; reload with: pkill -USR1 -f pybar.py)"

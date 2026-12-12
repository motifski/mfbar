#!/bin/sh
# Launcher. gtk4-layer-shell must load before libwayland-client, hence LD_PRELOAD.
HERE=$(dirname "$(readlink -f "$0")")
PY="$HERE/venv/bin/python3"; [ -x "$PY" ] || PY=python3
LIB=$( (ldconfig -p 2>/dev/null || /sbin/ldconfig -p 2>/dev/null) | awk '/libgtk4-layer-shell\.so /{print $NF; exit}')
[ -n "$LIB" ] || LIB=$(find /usr/lib /usr/lib64 /usr/local/lib -name 'libgtk4-layer-shell.so*' 2>/dev/null | head -n1)
[ -n "$LIB" ] || echo "mfutils: libgtk4-layer-shell not found, the bar will likely fail to start" >&2
GDK_DEBUG="${GDK_DEBUG:-no-portals}" LD_PRELOAD="$LIB${LD_PRELOAD:+ $LD_PRELOAD}" exec "$PY" "$HERE/mfutils.py" "$@"

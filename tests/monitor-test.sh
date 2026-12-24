#!/usr/bin/env bash
# The window's Monitor my audio and Test my microphone test: the real
# window on a hidden display, driving the real Sona Chat engine, with real
# keys, read as a screen reader reads it. tests/monitor_test.py says what is
# checked.
#
#   tests/private.sh tests/monitor-test.sh WINDOW ENGINE TOOLS
#
# WINDOW is the window as Sona builds it (nix build --impure -f
# tests/window.nix), ENGINE is sona-chat-engine (Sona Chat's barnard-linux
# package), TOOLS the test's programs (nix build --impure -f
# tests/test-tools.nix). Store paths: tests/private.sh gives the test a /tmp
# of its own.
#
# Run inside tests/private.sh: no network but 127.0.0.1, no sound cards, a
# /tmp of its own. Here the test also gets its own HOME, XDG_RUNTIME_DIR and
# XDG_CONFIG_HOME, its own D-Bus session (dbus-run-session), its own hidden
# display (Xvfb, :12 unless SC_DISPLAY says another), its own accessibility
# bus (started only after the private XDG_RUNTIME_DIR, D-Bus session and
# display are proved), a stand-in spd-say that only writes down what it is
# given, and its own PipeWire with null sinks only (a tone is played into
# the microphone, mic_in; the speakers are "speakers"). Nothing is heard.
set -euo pipefail
window=$(readlink -f "${1:?the window}")
engine=$(readlink -f "${2:?sona-chat-engine}")
tools=$(readlink -f "${3:?the test tools}")
here=$(cd "$(dirname "$0")" && pwd)

T=/tmp/sona-chat-window-monitor
rm -rf "$T"; mkdir -p "$T/run" "$T/home/.config" "$T/srv" "$T/bin" "$T/state" "$T/data"; chmod 700 "$T/run"
export HOME=$T/home XDG_RUNTIME_DIR=$T/run XDG_CONFIG_HOME=$T/home/.config
export XDG_CACHE_HOME=$T/home/.cache XDG_DATA_HOME=$T/data XDG_STATE_HOME=$T/state
unset DISPLAY WAYLAND_DISPLAY DBUS_SESSION_BUS_ADDRESS NO_AT_BRIDGE GTK_A11Y PIPEWIRE_REMOTE || true
export DBUS_SYSTEM_BUS_ADDRESS=unix:path=$T/run/no-system-bus
pids=()
cleanup() { for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done; }
trap cleanup EXIT

if [ -d /dev/snd ] && [ -n "$(ls -A /dev/snd 2>/dev/null)" ]; then
    echo "Sound cards can be seen here; this test runs only inside tests/private.sh"; exit 1
fi

# The stand-in spd-say, first on PATH; proved to be the one found.
cat > "$T/bin/spd-say" <<EOI
#!/bin/sh
echo "\$*" >> "$T/spd-say.txt"
EOI
chmod +x "$T/bin/spd-say"
export PATH=$T/bin:$tools/bin:$PATH
[ "$(command -v spd-say)" = "$T/bin/spd-say" ] || { echo "the stand-in spd-say is not the one found"; exit 1; }
[ "$(command -v python3)" = "$tools/bin/python3" ] || { echo "the test's python3 is not the one found"; exit 1; }
echo "spd-say is the stand-in: $(command -v spd-say)"

# The Mumble server, on 127.0.0.1 only.
port=$((40000 + RANDOM % 20000))
cat > "$T/srv/murmur.ini" <<EOI
database=$T/srv/murmur.sqlite
host=127.0.0.1
port=$port
logfile=$T/srv/murmur.log
users=10
registerName=
ice=
bonjour=false
zeroconf=false
EOI
mumble-server -fg -ini "$T/srv/murmur.ini" > "$T/srv/stdout.log" 2>&1 &
pids+=("$!")
for _ in $(seq 100); do grep -q "Server listening on 127.0.0.1:$port" "$T/srv/stdout.log" 2>/dev/null && break; sleep 0.1; done
grep -q "Server listening on 127.0.0.1:$port" "$T/srv/stdout.log" || { echo "no Mumble server"; cat "$T/srv/stdout.log"; exit 1; }

# The hidden display.
disp=${SC_DISPLAY:-:12}
# This /tmp is the test's own (tests/private.sh): a lock here is left over
# from an earlier run, whose display is gone with its process numbers.
rm -f "/tmp/.X${disp#:}-lock" "/tmp/.X11-unix/X${disp#:}"
Xvfb "$disp" -screen 0 1280x900x24 -nolisten tcp > "$T/xvfb.log" 2>&1 &
pids+=("$!")
export DISPLAY=$disp
for _ in $(seq 50); do xdotool getmouselocation > /dev/null 2>&1 && break; sleep 0.1; done
xdotool getmouselocation > /dev/null 2>&1 || { echo "no hidden display $disp"; cat "$T/xvfb.log"; exit 1; }
echo "Hidden display $DISPLAY"

pw=$(readlink -f "$(command -v pipewire)")
wp=$(readlink -f "$(command -v wireplumber)")
export PIPEWIRE_RUNTIME_DIR=$T/run PULSE_RUNTIME_PATH=$T/run/pulse PULSE_SERVER=unix:$T/run/pulse/native
PIPEWIRE_CONFIG_DIR=$(dirname "$(dirname "$pw")")/share/pipewire
WIREPLUMBER_CONFIG_DIR=$(dirname "$(dirname "$wp")")/share/wireplumber
export PIPEWIRE_CONFIG_DIR WIREPLUMBER_CONFIG_DIR
export SONA_CHAT_ENGINE=$engine SONA_BARNARD_EXTRA_ARGS=-insecure
export SONA_CHAT_SERVER=127.0.0.1:$port SONA_SAY_LOG=$T/said.txt
export ATSPI_LAUNCHER=$tools/libexec/at-spi-bus-launcher
dbus-run-session --config-file="$tools/share/dbus-1/session.conf" -- \
    python3 -I "$here/monitor_test.py" "$window/bin/sona-barnard" "$T" "$port"

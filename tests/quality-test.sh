#!/usr/bin/env bash
# The window's audio quality test: the real window on a hidden display,
# driving the real Sona Chat engine on a Mumble server of the test's own.
#
#   tests/private.sh tests/quality-test.sh WINDOW ENGINE
#
# WINDOW is the window as Sona builds it (nix build --impure -f
# tests/window.nix), ENGINE is sona-chat-engine (Sona Chat's barnard-linux
# package). tests/quality_test.py says what is checked.
#
# Run inside tests/private.sh: no network but 127.0.0.1, no sound cards, a
# /tmp of its own. Here the test also gets its own HOME, XDG_RUNTIME_DIR and
# XDG_CONFIG_HOME, its own D-Bus session (dbus-run-session), its own hidden
# display (Xvfb), no accessibility bus (NO_AT_BRIDGE=1), a stand-in spd-say
# that only writes down what it is given, and its own PulseAudio (a tone for
# the microphone, a null sink for the speakers). Nothing is heard.
#
# Needs on PATH: Xvfb, xdotool, dbus-run-session, mumble-server, pulseaudio,
# pactl, python3.
set -euo pipefail
window=$(readlink -f "${1:?the window}")
engine=$(readlink -f "${2:?sona-chat-engine}")
here=$(cd "$(dirname "$0")" && pwd)

T=/tmp/sona-chat-window-quality
rm -rf "$T"; mkdir -p "$T/run" "$T/home/.config" "$T/srv" "$T/bin"; chmod 700 "$T/run"
export HOME=$T/home XDG_RUNTIME_DIR=$T/run XDG_CONFIG_HOME=$T/home/.config
export XDG_CACHE_HOME=$T/home/.cache XDG_DATA_HOME=$T/home/.local/share
export NO_AT_BRIDGE=1 GTK_A11Y=none
unset DISPLAY WAYLAND_DISPLAY DBUS_SESSION_BUS_ADDRESS || true
pids=()
cleanup() { for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done; }
trap cleanup EXIT

# The stand-in spd-say, first on PATH; proved to be the one found.
cat > "$T/bin/spd-say" <<EOI
#!/bin/sh
echo "\$*" >> "$T/spd-say.txt"
EOI
chmod +x "$T/bin/spd-say"
export PATH=$T/bin:$PATH
[ "$(command -v spd-say)" = "$T/bin/spd-say" ] || { echo "the stand-in spd-say is not the one found"; exit 1; }
echo "spd-say is the stand-in: $(command -v spd-say)"

# The Mumble server, on 127.0.0.1 only, with a bandwidth limit.
port=$((40000 + RANDOM % 20000))
cat > "$T/srv/murmur.ini" <<EOI
database=$T/srv/murmur.sqlite
host=127.0.0.1
port=$port
logfile=$T/srv/murmur.log
users=10
bandwidth=200000
registerName=
ice=
bonjour=false
zeroconf=false
EOI
mumble-server -fg -ini "$T/srv/murmur.ini" > "$T/srv/stdout.log" 2>&1 &
pids+=("$!")
for _ in $(seq 100); do grep -q "Server listening on 127.0.0.1:$port" "$T/srv/stdout.log" 2>/dev/null && break; sleep 0.1; done
grep -q "Server listening on 127.0.0.1:$port" "$T/srv/stdout.log" || { echo "no Mumble server"; cat "$T/srv/stdout.log"; exit 1; }

# PulseAudio of its own.
pulse=$T/run/pulse.sock
pulseaudio -n --daemonize=no --exit-idle-time=-1 --disable-shm=yes --use-pid-file=no \
    -L "module-native-protocol-unix socket=$pulse auth-anonymous=1" \
    -L "module-pipe-source source_name=tonemic file=$T/mic.fifo format=s16le rate=48000 channels=2" \
    -L "module-null-sink sink_name=nowhere" \
    -L "module-always-sink" > "$T/pulse.log" 2>&1 &
pids+=("$!")
for _ in $(seq 200); do [ -S "$pulse" ] && break; sleep 0.1; done
export PULSE_SERVER=unix:$pulse ALSOFT_DRIVERS=pulse
pactl info | grep -q "Server String: unix:$pulse" || { echo "the private PulseAudio is not the one answering"; exit 1; }
pactl set-default-source tonemic
pactl set-default-sink nowhere

# The hidden display.
disp=:$((70 + RANDOM % 20))
while [ -e "/tmp/.X${disp#:}-lock" ]; do disp=:$((${disp#:} + 1)); done
Xvfb "$disp" -screen 0 1280x900x24 -nolisten tcp > "$T/xvfb.log" 2>&1 &
pids+=("$!")
export DISPLAY=$disp
for _ in $(seq 50); do xdotool getmouselocation > /dev/null 2>&1 && break; sleep 0.1; done
echo "Hidden display $DISPLAY"

export SONA_CHAT_ENGINE=$engine SONA_BARNARD_EXTRA_ARGS=-insecure
export SONA_CHAT_SERVER=127.0.0.1:$port SONA_SAY_LOG=$T/said.txt
dbus-run-session -- python3 -I "$here/quality_test.py" "$window/bin/sona-barnard" "$T" "$port"

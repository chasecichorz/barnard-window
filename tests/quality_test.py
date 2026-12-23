#!/usr/bin/env python3
"""The window's audio quality test, run by tests/quality-test.sh (see there).

    quality_test.py WINDOW FOLDER PORT

The real window, connected to the local server (which allows 200000 bits a
second), with real keys on the hidden display (xdotool, only there):

- sona-chat --command "quality high" (as a script does): the engine says
  High, 96 kilobits, used now, and keeps it in ~/.barnard.toml;
- Settings menu, Audio Quality: the settings open on the quality; Down
  (to Medium) and Alt+S (Save): used now, kept in the file;
- Control+I (where am I) says the quality;
- a packet length while talking waits for the next talk, and says so;
- not connected, the dialog writes the choice to ~/.barnard.toml itself,
  and the next connection uses it.

What the window says is read from SONA_SAY_LOG (the window writes there
everything it says).
"""

import math
import os
import shutil
import struct
import subprocess
import sys
import threading
import time

WINDOW, T, PORT = sys.argv[1], sys.argv[2], int(sys.argv[3])
TOML = os.path.join(os.environ["HOME"], ".barnard.toml")
SAID = os.environ["SONA_SAY_LOG"]
fails = []
procs = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        fails.append(what)


def said():
    try:
        with open(SAID) as f:
            return f.read()
    except OSError:
        return ""


def wait_said(text, after=0, secs=20):
    end = time.time() + secs
    while time.time() < end:
        if text in said()[after:]:
            return True
        time.sleep(0.2)
    return False


def toml():
    try:
        with open(TOML) as f:
            return f.read()
    except OSError:
        return ""


def xdo(*args):
    return subprocess.run(["xdotool", *args], capture_output=True, text=True, timeout=20)


def find_window(name, secs=15):
    end = time.time() + secs
    while time.time() < end:
        r = xdo("search", "--onlyvisible", "--name", name)
        ids = r.stdout.split()
        if ids:
            return ids[-1]
        time.sleep(0.3)
    return None


def keys(win, *names):
    xdo("windowfocus", "--sync", win)
    time.sleep(0.3)
    for k in names:
        xdo("key", "--clearmodifiers", k)
        time.sleep(0.4)


def open_window(*args):
    p = subprocess.Popen([WINDOW, *args], stdout=open(T + "/window.out", "a"),
                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    procs.append(p)
    return p


def command(text):
    return subprocess.run([WINDOW, "--command", text], capture_output=True, text=True, timeout=20)


def feed_tone(path, seconds):
    rate = 48000
    with open(path, "wb") as f:
        for start in range(0, rate * seconds, 4800):
            frames = bytearray()
            for i in range(start, start + 4800):
                v = int(12000 * math.sin(2 * math.pi * 440 * i / rate))
                frames += struct.pack("<hh", v, v)
            try:
                f.write(frames)
                f.flush()
            except OSError:
                return
            time.sleep(0.09)


check(shutil.which("spd-say") == T + "/bin/spd-say", "spd-say is the stand-in")
check(os.environ.get("NO_AT_BRIDGE") == "1" and os.environ["XDG_RUNTIME_DIR"].startswith(T),
      "no accessibility bus, a private XDG_RUNTIME_DIR")
check(os.environ.get("DBUS_SESSION_BUS_ADDRESS", "").find("/run/user/") < 0,
      "a D-Bus session of the test's own")
with open(TOML, "w") as f:
    f.write("NotifyCommand = ''\nRememberTransmissionState = false\nMicVolume = 0.9\n")

try:
    open_window("--server", f"127.0.0.1:{PORT}", "--username", "Bob")
    check(wait_said("Connected to", secs=30), "the window connects to the local server")
    main = find_window("Sona Chat")
    check(main is not None, "the window is on the hidden display")

    # A script, as sona-chat --command.
    n = len(said())
    r = command("quality high")
    check(r.returncode == 0, "sona-chat --command \"quality high\" is taken")
    check(wait_said("Audio quality: High, 96 kilobits, stereo, 10 millisecond packets. Used now", n),
          "High, 96 kilobits, is used at once, and the window says so")
    time.sleep(0.5)
    check("AudioQuality = 'high'" in toml(), "High is kept in ~/.barnard.toml")

    # Real keys: Settings menu (Alt+T), Audio Quality (Q).
    n = len(said())
    keys(main, "alt+t", "q")
    dialog = find_window("Sona Chat Settings: Audio Quality")
    check(dialog is not None, "Settings, Audio Quality opens the settings on the quality")
    if dialog:
        keys(dialog, "Down")   # High to Medium
        keys(dialog, "alt+s")  # Save
    check(wait_said("Audio quality: Medium, 48 kilobits, stereo, 10 millisecond packets. Used now", n),
          "Medium, chosen with the keys, is used at once")
    time.sleep(0.5)
    text = toml()
    check("AudioQuality = 'medium'" in text, "Medium is kept in ~/.barnard.toml")
    check("MicVolume = 0.9" in text and "NotifyCommand = ''" in text, "the other settings stay")

    n = len(said())
    keys(main, "ctrl+i")
    check(wait_said("Audio quality: Medium, 48 kilobits, stereo, 10 millisecond packets", n),
          "Control+I says the quality")

    # Talking, a new packet length waits.
    threading.Thread(target=feed_tone, args=(T + "/mic.fifo", 60), daemon=True).start()
    time.sleep(1)
    command("toggle")
    check(wait_said("Talking"), "Bob talks (a tone)")
    n = len(said())
    command("quality packet 40")
    check(wait_said("the 40 millisecond packets from the next time you talk", n),
          "a packet length while talking waits, and the window says so")
    command("toggle")
    check(wait_said("Stopped talking", n), "Bob stops talking")
    n = len(said())
    command("toggle")
    check(wait_said("Audio quality: Medium, 48 kilobits, stereo, 40 millisecond packets", n),
          "talking again uses the 40 ms packets")
    command("toggle")
    time.sleep(0.5)
    check("AudioInterval = 40" in toml(), "the packet length is kept in ~/.barnard.toml")

    # Not connected: the window writes the file itself.
    keys(main, "ctrl+q")
    for p in procs:
        try:
            p.wait(15)
        except subprocess.TimeoutExpired:
            p.terminate()
    procs.clear()
    open_window()
    main = find_window("Sona Chat")
    check(main is not None, "the window opens again, not connected")
    time.sleep(1.5)
    n = len(said())
    if main:
        keys(main, "alt+t", "q")
    dialog = find_window("Sona Chat Settings: Audio Quality")
    check(dialog is not None, "the settings open on the quality again")
    if dialog:
        keys(dialog, "Down")   # Medium to Low
        keys(dialog, "alt+s")
    check(wait_said("Audio quality saved. It is used when you connect.", n),
          "not connected, the window says it is used when you connect")
    text = toml()
    check("AudioQuality = 'low'" in text and "AudioInterval = 40" in text,
          "Low is written to ~/.barnard.toml by the window, the packet length kept")

    # The next connection uses it.
    n = len(said())
    open_window("--server", f"127.0.0.1:{PORT}", "--username", "Bob")
    check(wait_said("Connected to", n, secs=30), "connected again")
    time.sleep(1)
    n = len(said())
    keys(main, "ctrl+i")
    check(wait_said("Audio quality: Low, 24 kilobits, stereo, 40 millisecond packets", n),
          "the engine uses Low from the file")
    keys(main, "ctrl+q")
    time.sleep(2)
finally:
    for p in procs:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()

print("--- what the window said ---")
print(said())
if fails:
    print("--- the window's output ---")
    try:
        print(open(T + "/window.out").read()[-4000:])
    except OSError:
        pass
    print(f"{len(fails)} FAILED")
    sys.exit(1)
print("ALL PASSED")

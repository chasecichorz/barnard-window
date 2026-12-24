#!/usr/bin/env python3
"""The window's Monitor my audio and Test my microphone test, run by
tests/monitor-test.sh (see there).

    monitor_test.py WINDOW FOLDER PORT

The real window on the hidden display, real keys (xdotool, only there),
read over the test's own accessibility bus as a screen reader reads it
(pyatspi), and heard in the test's own PipeWire (null sinks only: a tone is
played into the microphone, what the speakers get is recorded):

- the Monitor my audio and Test my microphone check boxes and the Monitor
  volume slider are there, with those names, and show what is set;
- not connected: F8 says "Monitor my audio on", once that headphones are
  best, and keeps it in ~/.barnard.toml; Alt+Shift+Down says "Monitor
  volume 90 percent" and moves the slider; a click on the check box turns
  it off, and it says so;
- not connected: Shift+F8 starts Test my microphone (the engine with
  -mic-test, no server): it says so, the tone is heard on the speakers, the
  status says it; Shift+F8 again ends it, and it is silent;
- connecting while testing ends the test, then connects;
- connected: F8 turns the monitor on (the tip is not said again); talking
  (Control+T), the tone is heard; F8 again, silence; the slider set to 50
  percent is used, and said;
- connected, not talking: Shift+F8 tests the microphone; Control+T ends the
  test, and it says so;
- Settings has Monitor my audio and the monitor volume; F1's help has F8.

What the window says is read from SONA_SAY_LOG.
"""

import math
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
import wave

WINDOW, T, PORT = sys.argv[1], sys.argv[2], int(sys.argv[3])
TOML = os.path.join(os.environ["HOME"], ".barnard.toml")
SAID = os.environ["SONA_SAY_LOG"]
RUN = os.environ["XDG_RUNTIME_DIR"]
RATE = 48000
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


def wait_toml(pred, secs=10):
    end = time.time() + secs
    while time.time() < end:
        if pred(toml()):
            return True
        time.sleep(0.2)
    return False


def sh(*cmd, timeout=15):
    try:
        r = subprocess.run(list(cmd), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return ""
    return r.stdout if r.returncode == 0 else ""


def background(cmd, log=subprocess.DEVNULL, env=None):
    p = subprocess.Popen(cmd, stdout=log, stderr=log, stdin=subprocess.DEVNULL, env=env)
    procs.append(p)
    return p


def wait_for(fn, secs=10, step=0.2):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        got = fn()
        if got:
            return got
        time.sleep(step)
    return fn()


def xdo(*args):
    return subprocess.run(["xdotool", *args], capture_output=True, text=True, timeout=20)


def find_window(name, secs=15):
    end = time.time() + secs
    while time.time() < end:
        ids = xdo("search", "--onlyvisible", "--name", name).stdout.split()
        if ids:
            return ids[-1]
        time.sleep(0.3)
    return None


def keys(win, *names):
    xdo("windowfocus", "--sync", win)
    time.sleep(0.3)
    for k in names:
        xdo("key", "--clearmodifiers", k)
        time.sleep(0.5)


def open_window(*args):
    p = subprocess.Popen([WINDOW, *args], stdout=open(T + "/window.out", "a"),
                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    procs.append(p)
    return p


# ---------- sound ----------

def write_wav(path, seconds, level=0.25, freq=1000):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(level * 32767 * math.sin(2 * math.pi * freq * i / RATE)))
                               for i in range(int(RATE * seconds))))


def tone_level(xs, freq=1000):
    if not xs:
        return 0.0
    k = 2 * math.cos(2 * math.pi * freq / RATE)
    s1 = s2 = 0.0
    for x in xs:
        s1, s2 = x + k * s1 - s2, s1
    return 2 * math.sqrt(max(0.0, s1 * s1 + s2 * s2 - k * s1 * s2)) / len(xs)


def speakers(seconds=1.5, name="rec"):
    """The tone's level on the speakers, over seconds."""
    path = os.path.join(T, name + ".wav")
    p = subprocess.Popen(["parecord", "-d", "speakers.monitor", "--rate=48000", "--channels=2",
                          "--format=s16le", "--file-format=wav", "--latency-msec=20", path],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    procs.append(p)
    time.sleep(seconds)
    p.terminate()
    p.wait(5)
    try:
        with wave.open(path, "rb") as w:
            raw = w.readframes(w.getnframes())
    except (OSError, wave.Error, EOFError):
        return 0.0
    vals = [v / 32768 for v in struct.unpack(f"<{len(raw) // 2}h", raw)][0::2]
    return tone_level(vals[int(RATE * 0.2):])


class Mic:
    def __init__(self, path):
        self.path, self.on, self.proc = path, False, None

    def start(self):
        self.on = True
        threading.Thread(target=self.loop, daemon=True).start()
        time.sleep(0.3)

    def loop(self):
        while self.on:
            self.proc = background(["paplay", "-d", "mic_in", self.path])
            self.proc.wait()

    def stop(self):
        self.on = False
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()


# ---------- the accessibility bus ----------

def accessible(name, role, secs=10):
    """The window's part with this name and role, as a screen reader finds it."""
    import pyatspi
    end = time.time() + secs
    while time.time() < end:
        for app in pyatspi.Registry.getDesktop(0):
            if app is None:
                continue
            todo = [app]
            while todo:
                node = todo.pop(0)
                try:
                    if node.name == name and node.getRoleName() == role:
                        return node
                    todo.extend(c for c in node if c is not None)
                except Exception:  # noqa: BLE001  (a part that went away)
                    continue
        time.sleep(0.3)
    return None


def checked(node):
    import pyatspi
    try:
        return node.getState().contains(pyatspi.STATE_CHECKED)
    except Exception:  # noqa: BLE001
        return None


def wait_checked(name, want, secs=10):
    end = time.time() + secs
    while time.time() < end:
        node = accessible(name, "check box", 3)
        if node is not None and checked(node) == want:
            return True
        time.sleep(0.3)
    return False


def slider_value():
    node = accessible("Monitor volume", "slider", 5)
    try:
        return int(round(node.queryValue().currentValue))
    except Exception:  # noqa: BLE001
        return None


def main():
    check(shutil.which("spd-say") == T + "/bin/spd-say", "spd-say is the stand-in")
    check(RUN.startswith(T) and os.environ["HOME"].startswith(T), "a private HOME and XDG_RUNTIME_DIR")
    bus = os.environ.get("DBUS_SESSION_BUS_ADDRESS", "")
    check(bus and "/run/user/" not in bus, "a D-Bus session of the test's own")
    check(os.environ.get("DISPLAY") not in (None, "", ":0", ":0.0"), f"a hidden display ({os.environ.get('DISPLAY')})")
    if fails:
        return 1

    # The private sound: PipeWire, null sinks only.
    log = open(os.path.join(T, "sound.log"), "a")
    background(["pipewire"], log)
    wait_for(lambda: os.path.exists(os.path.join(RUN, "pipewire-0")))
    background(["wireplumber", "-p", "policy"], log)
    background(["pipewire-pulse"], log)
    info = wait_for(lambda: sh("pactl", "info"), 15)
    check(f"Server String: unix:{RUN}/pulse/native" in info, "pactl talks to the private PipeWire only")
    for name in ("speakers", "mic_in"):
        sh("pactl", "load-module", "module-null-sink", f"sink_name={name}", "rate=48000", "channels=2",
           f"sink_properties=device.description={name}")
    sh("pactl", "load-module", "module-remap-source", "master=mic_in.monitor", "source_name=mic",
       "source_properties=device.description=mic")

    def defaults():
        if sh("pactl", "get-default-sink").strip() != "speakers":
            sh("pactl", "set-default-sink", "speakers")
        if sh("pactl", "get-default-source").strip() != "mic":
            sh("pactl", "set-default-source", "mic")
        return (sh("pactl", "get-default-sink").strip() == "speakers"
                and sh("pactl", "get-default-source").strip() == "mic")
    check(wait_for(defaults, 20, 0.3), "the made-up microphone and speakers are the defaults")
    check(sh("pactl", "list", "short", "cards").strip() == "", "no sound card in the private PipeWire")

    # The accessibility bus, only now that everything is proved private.
    background([os.environ["ATSPI_LAUNCHER"], "--launch-immediately"], log)
    time.sleep(1.5)

    with open(TOML, "w") as f:
        f.write("NotifyCommand = ''\nRememberTransmissionState = false\nMicVolume = 1.0\n"
                "AGCEnabled = false\nNoiseSuppressionEnabled = false\n")
    tonefile = os.path.join(T, "tone.wav")
    write_wav(tonefile, 30)
    mic = Mic(tonefile)

    open_window()
    main = find_window("Sona Chat")
    check(main is not None, "the window is on the hidden display, not connected")
    if main is None:
        return 1
    time.sleep(1.5)

    box = accessible("Monitor my audio", "check box")
    check(box is not None and checked(box) is False, "a check box \"Monitor my audio\", not checked")
    test = accessible("Test my microphone", "check box")
    check(test is not None and checked(test) is False, "a check box \"Test my microphone\", not checked")
    check(slider_value() == 100, f"a slider \"Monitor volume\" at 100 ({slider_value()})")

    # Not connected: the window writes the file and says it.
    n = len(said())
    keys(main, "F8")
    check(wait_said("Monitor my audio on. Headphones are best", n), "F8: Monitor my audio on, and headphones are best")
    check(wait_toml(lambda t: "MonitorAudio = true" in t and "MonitorTipSaidFor = 'default'" in t),
          "kept in ~/.barnard.toml")
    check(wait_checked("Monitor my audio", True), "the check box is checked")
    n = len(said())
    keys(main, "alt+shift+Down")
    check(wait_said("Monitor volume 90 percent", n), "Alt+Shift+Down: Monitor volume 90 percent")
    check(wait_toml(lambda t: "MonitorVolume = 0.9" in t), "kept in ~/.barnard.toml")
    check(wait_for(lambda: slider_value() == 90, 5), f"the slider is at 90 ({slider_value()})")
    n = len(said())
    box = accessible("Monitor my audio", "check box")
    try:
        box.queryAction().doAction(0)
    except Exception as e:  # noqa: BLE001
        check(False, f"the check box can be clicked ({e})")
    check(wait_said("Monitor my audio off", n), "a click on the check box: Monitor my audio off")
    check(wait_toml(lambda t: "MonitorAudio" not in t), "off: left out of the file (the first value)")

    # Not connected: Test my microphone, with an engine of its own.
    mic.start()
    n = len(said())
    keys(main, "shift+F8")
    check(wait_said("Test my microphone on. You hear yourself", n, 20), "Shift+F8: Test my microphone on")
    check("Headphones" not in said()[n:], "the headphones tip is not said again")
    check(wait_checked("Test my microphone", True), "its check box is checked")
    time.sleep(1.0)
    level = speakers(2.0, "test-solo")
    check(0.13 < level < 0.3, f"the tone is heard on the speakers, at 90 percent ({level:.3f})")
    n = len(said())
    keys(main, "ctrl+i")
    check(wait_said("Testing your microphone", n), "Control+I says the microphone is being tested")
    n = len(said())
    keys(main, "shift+F8")
    check(wait_said("Test my microphone off", n), "Shift+F8 again: Test my microphone off")
    check(wait_checked("Test my microphone", False), "its check box is not checked")
    time.sleep(1.0)
    check(speakers(1.5, "test-solo-off") < 0.01, "and it is silent")

    # Connecting while testing ends the test, then connects.
    keys(main, "shift+F8")
    check(wait_checked("Test my microphone", True, 15), "testing again")
    n = len(said())
    open_window("--server", f"127.0.0.1:{PORT}", "--username", "Bob")
    check(wait_said("Test my microphone off.", n, 20), "connecting ends the test, and says so")
    check(wait_said("Connected to", n, 30), "and the window connects")
    check(wait_checked("Test my microphone", False), "the test's check box is not checked")
    time.sleep(1.5)

    # Connected: the engine does it.
    n = len(said())
    keys(main, "F8")
    check(wait_said("Monitor my audio on", n), "F8 connected: Monitor my audio on")
    time.sleep(0.5)
    check("Headphones" not in said()[n:], "the headphones tip is not said a second time")
    check(wait_checked("Monitor my audio", True), "the check box follows the engine")
    n = len(said())
    keys(main, "ctrl+t")
    check(wait_said("Talking", n), "Control+T: talking")
    time.sleep(1.0)
    level = speakers(2.0, "talk-on")
    check(0.13 < level < 0.3, f"talking, Bob hears himself ({level:.3f})")
    n = len(said())
    node = accessible("Monitor volume", "slider")
    try:
        node.queryValue().currentValue = 50
    except Exception as e:  # noqa: BLE001
        check(False, f"the slider can be set ({e})")
    check(wait_said("Monitor volume 50 percent", n), "the slider at 50: the engine uses it, and says it")
    time.sleep(0.8)
    half = speakers(2.0, "talk-half")
    check(level > 0 and 0.4 < half / level < 0.65, f"half as loud ({half:.3f} of {level:.3f})")
    n = len(said())
    keys(main, "F8")
    check(wait_said("Monitor my audio off", n), "F8: Monitor my audio off")
    time.sleep(0.8)
    check(speakers(1.5, "talk-off") < 0.01, "and Bob no longer hears himself")
    n = len(said())
    keys(main, "ctrl+t")
    check(wait_said("Stopped talking", n), "Control+T: stopped talking")

    # Connected, not talking: the test, ended by talking.
    n = len(said())
    keys(main, "shift+F8")
    check(wait_said("Test my microphone on", n), "Shift+F8 connected: Test my microphone on")
    time.sleep(1.0)
    level = speakers(2.0, "test-connected")
    check(level > 0.05, f"the tone is heard ({level:.3f})")
    n = len(said())
    keys(main, "ctrl+t")
    check(wait_said("Test my microphone off: you are talking", n), "Control+T ends the test, and says so")
    keys(main, "ctrl+t")
    mic.stop()

    # Settings and the help.
    keys(main, "ctrl+comma")
    dialog = find_window("Sona Chat Settings")
    check(dialog is not None, "Settings opens")
    if dialog:
        check(accessible("Monitor my audio: hear yourself as the others hear you (headphones are best)",
                         "check box") is not None, "Settings has Monitor my audio")
        check(accessible("Monitor volume, percent", "spin button") is not None, "and the monitor volume")
        keys(dialog, "Escape")
    time.sleep(0.5)
    keys(main, "F1")
    helpwin = find_window("Keyboard Help", 10)
    check(helpwin is not None, "F1 opens the help")
    if helpwin:
        node = accessible("Keyboard Help", "text", 5)
        try:
            text = node.queryText().getText(0, -1)
        except Exception:  # noqa: BLE001
            text = ""
        check("F8: Monitor my audio on or off" in text and "Shift+F8: Test my microphone" in text
              and "Alt+Shift+Up and Alt+Shift+Down: the monitor louder or quieter" in text,
              "the help says F8, Shift+F8 and Alt+Shift+Up and Down")
        keys(helpwin, "Escape")
    keys(main, "ctrl+q")
    time.sleep(2)
    return 0


try:
    code = main()
finally:
    for p in reversed(procs):
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()

print("--- what the window said ---")
print(said())
if fails or code:
    print("--- the window's output ---")
    try:
        print(open(T + "/window.out").read()[-4000:])
    except OSError:
        pass
    print(f"{len(fails)} FAILED")
    sys.exit(1)
print("ALL PASSED")

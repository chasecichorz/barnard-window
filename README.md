# Sona Chat window

Sona Chat: Mumble voice chat in a window made for screen readers, for Linux.
In Sona's menu it is Sona Chat (`sona-chat`, also `sona-barnard`). It drives
Chase's Sona Chat engine (`sona-chat-engine`, github.com/chasecichorz/sona-chat),
the same core the Windows window is built on: the connection, stereo sound
both ways, noise suppression (RNNoise), file playback in stereo, recording
(WAV, FLAC or Opus), event sounds on the speakers you chose, channels,
channel passwords, roles and permissions, and Barnard's whole actions menu
(kick, ban, channels, the ban list, the access lists). A password question
is typed hidden. Sona's own server, Sona Community, is put in the server
list once, the first time (`SONA_CHAT_SERVER=HOST:PORT` names another).

[Barnard](https://git.stormux.org/storm/barnard) is a Mumble client for the
terminal, made for blind people. Until version 3 this window ran terminal
Barnard on a hidden terminal; now it talks to the engine over its control
link (`-gui-fd`, `cmd/sona-chat-engine/link.go` in Sona Chat), and no
terminal runs underneath. The settings are still Barnard's own:
`~/.barnard.toml` (volume per person, saved channel passwords, microphone
level, noise suppression, "Remember transmission state"), the server list
`~/.config/barnard/servers.conf` (shared with barnard-ui) and the
certificate `~/.config/barnard/barnard.pem`. Terminal Barnard and this
window use the same files, so nothing has to be set up twice. The window's
own choices are in `~/.config/sona/barnard.json`.

Audio quality (Settings menu, Audio Quality, or in Settings): Automatic,
the best the server allows (the usual); Highest, the server's most, with
longer packets when that leaves more room for the sound; High, about 96
kilobits a second in stereo and 64 in mono; Medium, about 48; Low, about 24,
to save data on a weak connection; Custom, the kilobits you choose (8 to
510). Also stereo or mono when sending, and the audio packet length
(Automatic, 10, 20, 40 or 60 milliseconds). It never goes above what the
server allows, and follows the server when it lowers its limit (the log says
so). It is used at once; a new packet length, while you talk, from the next
time you start talking. Control+I says it. The engine keeps it in
`~/.barnard.toml` (`AudioQuality`, `AudioBitrate`, `SendMono`,
`AudioInterval`), which terminal Barnard reads too.
`sona-chat --command "quality high"` (or `quality custom 64`,
`quality mono`, `quality packet 20`) changes it from a script.

The tests: `tests/private.sh tests/quality-test.sh WINDOW ENGINE` (see the
top of tests/quality-test.sh).

Press F1 in the window for every key. The window uses Barnard's own keys
where it can: Control+T to talk (or, with Push to talk on in Settings, hold
it), Alt+M, Alt+D, F9, F12, Control+R. The Menu key or Shift+F10 on a person
or channel opens the actions menu.

Scripts and keyboard shortcuts: `sona-chat --talk` turns talking on or off
in the open window; `sona-chat --command "say Hello"` gives it a command;
and so does a line written to the command pipe
`$XDG_RUNTIME_DIR/sona-chat/commands`.

`sona-chat --server HOST --private [--transmit]` opens a window of its own
beside the usual one, with no certificate and nothing saved: Sona Assist's
voice help uses it, so the server never takes it and your usual Sona Chat
for one person.

Sona Linux (https://github.com/chasecichorz/Sona) builds it from this
repository, in `barnard-window.nix`. It needs Python 3 with PyGObject and
GTK 3, and `sona-chat-engine` (or, with `SONA_CHAT_ENGINE`, another engine
that talks the control link).

It is free software under the GNU General Public License, version 3 or
later, like Sona (see LICENSE). Barnard and Sona Chat's engine are GPL
version 2.

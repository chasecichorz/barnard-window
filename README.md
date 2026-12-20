# Sona Chat window

Sona Chat: Mumble voice chat in a window made for screen readers, Barnard without the terminal.
In Sona's menu it is Sona Chat (`sona-chat`, also `sona-barnard`). It drives Chase's Sona Chat
(github.com/chasecichorz/sona-chat), Barnard with Sona's additions such as channel passwords:
a password question is typed hidden. Sona's own server, Sona Community, is put in the server
list once, the first time (`SONA_CHAT_SERVER=HOST:PORT` names another).

[Barnard](https://git.stormux.org/storm/barnard) is a Mumble client for
the terminal, made for blind people. This window (`sona-barnard`) runs
Barnard itself on a terminal it keeps hidden and talks to it through
its control link (`--gui-fd`, `gui.go` in Sona Chat). Barnard still does the connection, the sound, its
settings in `~/.barnard.toml` (including "Remember transmission state") and
its actions menu. The window shows the saved servers (the same list as
barnard-ui, `~/.config/barnard/servers.conf`), Barnard's channels and
people, and its log, and the screen reader speaks what Barnard says.

Press F1 in the window for every key. The window uses Barnard's own keys
where it can: Control+T to talk, Alt+M, Alt+D, F9, F12, Control+R. The
Menu key or Shift+F10 on a person or channel opens Barnard's actions menu
(its F10).

Sona Linux (https://github.com/chasecichorz/Sona) builds it from this
repository, in `barnard-window.nix`, and its check `barnard` tests the
control link. It needs Python 3 with PyGObject and GTK 3, and a Barnard
with the control link.

It is free software under the GNU General Public License, version 3 or
later, like Sona (see LICENSE). Barnard itself is GPL version 2.

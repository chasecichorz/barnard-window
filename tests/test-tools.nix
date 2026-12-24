# The programs the window's tests need, in one folder (bin/ goes first on
# PATH; libexec/ has the accessibility bus):
#   nix build --impure -f tests/test-tools.nix -o SOMEWHERE
# python3 has PyGObject and pyatspi, to read the window as a screen reader
# does. The nixpkgs is Sona Chat's.
{ pkgs ? import (builtins.getFlake "github:NixOS/nixpkgs/d33083e70a19ddc785e800fe616d5458c4651efb") { } }:
let
  python = pkgs.python3.withPackages (ps: [ ps.pygobject3 ps.pyatspi ]);
  typelibs = pkgs.lib.makeSearchPath "lib/girepository-1.0"
    [ pkgs.at-spi2-core pkgs.glib.out pkgs.gobject-introspection ];
  tools = [
    { pkg = pkgs.xorg.xvfb; names = [ "Xvfb" ]; }
    { pkg = pkgs.xdotool; names = [ "xdotool" ]; }
    { pkg = pkgs.dbus; names = [ "dbus-run-session" "dbus-daemon" ]; }
    { pkg = pkgs.murmur; names = [ "mumble-server" ]; }
    { pkg = pkgs.pipewire; names = [ "pipewire" "pipewire-pulse" "pw-link" "pw-record" ]; }
    { pkg = pkgs.wireplumber; names = [ "wireplumber" ]; }
    { pkg = pkgs.pulseaudio; names = [ "pulseaudio" "pactl" "paplay" "parecord" ]; }
    { pkg = pkgs.bubblewrap; names = [ "bwrap" ]; }
  ];
in
pkgs.runCommand "sona-chat-window-test-tools" { nativeBuildInputs = [ pkgs.makeWrapper ]; } ''
  mkdir -p $out/bin $out/libexec $out/share
  makeWrapper ${python}/bin/python3 $out/bin/python3 --set GI_TYPELIB_PATH ${typelibs}
  ${pkgs.lib.concatMapStrings (t:
    pkgs.lib.concatMapStrings (n: "ln -s ${t.pkg}/bin/${n} $out/bin/${n}\n") t.names) tools}
  ln -s ${pkgs.at-spi2-core}/libexec/at-spi-bus-launcher $out/libexec/
  ln -s ${pkgs.dbus}/share/dbus-1 $out/share/dbus-1
''

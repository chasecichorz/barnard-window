# The window as Sona builds it (barnard-window.nix in Sona), for the tests:
#   nix build --impure -f tests/window.nix
# The nixpkgs is Sona Chat's.
{ pkgs ? import (builtins.getFlake "github:NixOS/nixpkgs/d33083e70a19ddc785e800fe616d5458c4651efb") { } }:
let
  python = pkgs.python3.withPackages (ps: [ ps.pygobject3 ]);
in
pkgs.stdenv.mkDerivation {
  pname = "sona-chat-window-test";
  version = "0";
  src = pkgs.lib.cleanSource ../.;
  nativeBuildInputs = [ pkgs.gobject-introspection pkgs.wrapGAppsHook3 ];
  buildInputs = [ pkgs.gtk3 python ];
  dontBuild = true;
  installPhase = "install -Dm755 sona-barnard $out/bin/sona-barnard";
  postFixup = ''
    sed -i '1s|.*|#!${python}/bin/python3|' $out/bin/.sona-barnard-wrapped
  '';
}

{
  description = "ai-workflow development tools";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { nixpkgs, ... }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-darwin"
      ];
    in
    {
      devShells = nixpkgs.lib.genAttrs systems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
        in
        {
          default = pkgs.mkShellNoCC {
            env = {
              UV_PYTHON = "${pkgs.python313}/bin/python3";
              UV_PYTHON_DOWNLOADS = "never";
            };
            packages = with pkgs; [
              nodejs_24
              pnpm
              python313
              uv
              basedpyright
              shellcheck
              just
              bash
              coreutils
              git
              gh
              gnugrep
              gawk
              betterleaks
              deadnix
              nixfmt
              statix
            ];

            # Turns on the secret scan before each commit, only in this repository.
            shellHook = ''
              test -d .githooks && git config core.hooksPath .githooks
            '';
          };
        }
      );
    };
}

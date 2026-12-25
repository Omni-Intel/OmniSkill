#!/bin/zsh
set -eu
cd -- "${0:A:h}"
exec python3 -I -B ./brain lab --manual guide

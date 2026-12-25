#!/bin/zsh
set -eu
cd -- "${0:A:h}"
exec python3 -I -B ./brain agent rest --demo tired --seconds 6 --popup

#!/bin/zsh
set -eu
cd "${0:A:h}"
/usr/bin/python3 -I -B ./brain agent context history

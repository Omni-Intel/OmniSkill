#!/bin/zsh
cd "${0:A:h}" || exit 1
exec /usr/bin/python3 -I -B ./brain agent context demo --scenario focus --minutes 15 --mode force

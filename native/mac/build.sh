#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
dest="../../skills/omni-eeg/scripts"
swiftc -O -target arm64-apple-macosx13.0 -module-cache-path "$1" RuntimeBinding.swift RuntimeLatest.swift Verify.swift Skill.swift main.swift -o "$dest/OmniSkillBootstrap"
/usr/bin/codesign --verify --strict --all-architectures "$dest/OmniSkillBootstrap"
sha=$(/usr/bin/shasum -a 256 "$dest/OmniSkillBootstrap" | /usr/bin/cut -d ' ' -f 1)
/usr/bin/sed -i '' "s/^expected=.*/expected=$sha/" "$dest/setup-mac.command"

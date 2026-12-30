#!/bin/sh
set -eu
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
[ "$(/usr/bin/uname -m)" = arm64 ] || { echo "仅支持 Apple 芯片 Mac" >&2; exit 2; }
dir=$(CDPATH='' cd -P "$(/usr/bin/dirname "$0")" && pwd -P)
tool="$dir/OmniSkillBootstrap"
expected=38ae73cdccd43e59d857f049da1307a0e9062943a094d030d31edd8671fdd79f
[ -f "$tool" ] && [ ! -L "$tool" ] && [ -x "$tool" ] &&
    [ "$(/usr/bin/env -i PATH=/usr/bin:/bin /usr/bin/shasum -a 256 < "$tool" | /usr/bin/cut -d ' ' -f 1)" = "$expected" ] &&
    /usr/bin/codesign --verify --strict --all-architectures "$tool" ||
    { echo "安装入口校验失败，请核对正式来源和安装权限。" >&2; exit 2; }
exec "$tool" "$@"

#!/bin/sh
set -eu
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
[ "$(/usr/bin/uname -m)" = arm64 ] || { echo "仅支持 Apple 芯片 Mac" >&2; exit 2; }
dir=$(CDPATH='' cd -P "$(/usr/bin/dirname "$0")" && pwd -P)
tool="$dir/OmniSkillBootstrap"
expected=9a732afa58481b755863b2b32606cc8642bc2f85cb56f6a7631db331063dc440
[ -f "$tool" ] && [ ! -L "$tool" ] && [ -x "$tool" ] &&
    [ "$(/usr/bin/env -i PATH=/usr/bin:/bin /usr/bin/shasum -a 256 < "$tool" | /usr/bin/cut -d ' ' -f 1)" = "$expected" ] &&
    /usr/bin/codesign --verify --strict --all-architectures "$tool" ||
    { echo "安装入口校验失败，请核对正式来源和安装权限。" >&2; exit 2; }
exec "$tool" "$@"

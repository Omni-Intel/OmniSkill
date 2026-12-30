#!/bin/sh
set -eu
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
[ "$(/usr/bin/uname -m)" = arm64 ] || { echo "仅支持 Apple 芯片 Mac" >&2; exit 2; }
dir=$(CDPATH='' cd -P "$(/usr/bin/dirname "$0")" && pwd -P)
tool="$dir/OmniSkillBootstrap"
expected=926a37d2fc2233c4c08edd16ccc64251ee6a3cc5d102e079a1142ab1d62f79c7
[ -f "$tool" ] && [ ! -L "$tool" ] && [ -x "$tool" ] &&
    [ "$(/usr/bin/env -i PATH=/usr/bin:/bin /usr/bin/shasum -a 256 < "$tool" | /usr/bin/cut -d ' ' -f 1)" = "$expected" ] &&
    /usr/bin/codesign --verify --strict --all-architectures "$tool" ||
    { echo "安装入口校验失败，请核对正式来源和安装权限。" >&2; exit 2; }
exec "$tool" "$@"

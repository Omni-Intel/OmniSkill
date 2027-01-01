"""Local guidance only. Wave owns interactive consent and submission."""
import argparse
from pathlib import Path

import app_v3
import v3_project


def main(argv):
    cmd = argparse.ArgumentParser(
        prog='brain platform pilot', allow_abbrev=False,
        description='仅在本机验包并提示如何使用 Wave。不会登录或上传。')
    sub = cmd.add_subparsers(dest='action', required=True)
    publish = sub.add_parser('publish', allow_abbrev=False, help='核对本地原包')
    publish.add_argument('path', type=Path)
    if argv[:1] in (['login'], ['status']):
        cmd.error('旧投稿账户入口已停用。请在 Wave 中处理发布，Skill 不会登录或上传。')
    args, extra = cmd.parse_known_args(argv)
    if extra:
        cmd.error('只接受一个原包路径。旧内测参数不能授权公开，请在 Wave 中本人确认。未上传。')
    path = args.path
    try:
        if path.suffix != '.omniapp' or not v3_project.is_v3(path):
            raise ValueError('请指定一个 v3 .omniapp 原包。')
        doc = app_v3.verify(path)
        v3_project.show(doc, path)
    except (OSError, ValueError) as exc:
        cmd.error(str(exc))
    print('仅完成本机验包，未登录、未上传、未投稿。原包', path.absolute())
    print('在普通 Wave「应用 → 导入本地应用」打开此包。已导入可直接使用。')
    print('如需公开，请本人点击「发布到云端」，核对名称、ID、版本、字节数、完整 SHA-256 和作品及模型版权。'
          '审核通过后所有游客可浏览、下载和分享。本人确认后才可登录上传。取消或变更后需重新确认。')

"""Editable declarations for Wave. Only the portable codec creates package bytes."""
import json

import portable_v2 as codec


def arguments(parser):
    parser.add_argument('--format', choices=('v1', 'v2', 'v3'), default='v1',
                        help='v1 控制事件，v2 按声明计算，v3 自编本地网页工程')
    parser.add_argument('--sites', help='v2/v3 有序点位，英文逗号分隔，例如 O1,O2')
    parser.add_argument('--min-hz', type=int, help='最低采样率，v2 为 50–1000 Hz，v3 为正整数')
    parser.add_argument('--model', choices=('relativeAlpha', 'rms', 'none'),
                        help='v2 生成可编辑计算图，none 使用首个点位的去均值 RMS / 100')
    parser.add_argument('--license', help='v2/v3 作品许可，默认 MIT，请先确认权属')


def create(args):
    if args.kind is not None or not args.sites or args.min_hz is None or not args.model:
        raise ValueError('v2 请同时指定 --sites、--min-hz 和 --model，不要传 v1 的 --kind')
    sites = [site.strip() for site in args.sites.split(',')]
    if not 1 <= len(sites) <= 8 or len(set(sites)) != len(sites):
        raise ValueError('请提供 1–8 个不同的有序点位')
    spec = dict(sites=sites, minHz=args.min_hz, unit='uV', reference='device', quality='valid')
    manifest = dict(schema='omni.app.v2', runtime=2, id=args.id, version='1.0.0',
                    name=args.name, author=args.author, permissions=['channels.local'],
                    input=spec, license=args.license or 'MIT', subtitle='让光点随信号移动',
                    guide='让光点越过目标并保持三个连续窗口。信号不足时暂停。',
                    manual='选择设备并授权本机使用声明的通道，随时可停止。')
    # These are editable starting points, never a list of allowed scenes.
    vertical = args.model == 'relativeAlpha'
    scene = dict(schema='omni.scene.v2', title=args.name, goal=0.55, hold=3, elements=[
        dict(shape='rect', color='#F2BB77', x=0.5 if vertical else 0.54,
             y=0.46 if vertical else 0.5, size=0.11, bind='size', scale=0),
        dict(shape='circle', color='#4AB2BA' if vertical else '#CE79F0',
             x=0.5 if vertical else 0.1, y=0.9 if vertical else 0.5,
             size=0.06, bind='y' if vertical else 'x', scale=-0.8 if vertical else 0.8)])
    model = None
    if args.model != 'none':
        weight = (1 if vertical else 0.01) / len(sites)
        model = dict(schema='omni.graph.v1', version='1.0.0', license=manifest['license'],
                     dependency='omni.math.v1', bias=0, features=[
                         dict(site=site, op=args.model, weight=weight) for site in sites])
    codec.check(codec.pack(manifest, scene, model))
    args.path.mkdir(parents=True)
    for name, document in [('manifest', manifest), ('scene', scene), ('model', model)]:
        if document is not None:
            with (args.path / (name + '.json')).open('x', encoding='utf-8') as file:
                json.dump(document, file, ensure_ascii=False, indent=2)
                file.write('\n')
    print(args.path, 'v2', manifest['license'], '请按创意编辑场景、输入和计算规则，再检查。')


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('工程 JSON 含重复字段')
    return obj


def pack(folder):
    names = {entry.name for entry in folder.iterdir()}
    if folder.is_symlink() or not {'manifest.json', 'scene.json'} <= names <= {
            'manifest.json', 'scene.json', 'model.json'}:
        raise ValueError('v2 工程只允许 manifest.json、scene.json 和可选 model.json，封面由 Skill 提供')

    def load(name):
        file = folder / name
        if file.is_symlink() or not file.is_file() or file.stat().st_size > codec.LIMIT:
            raise ValueError('无效工程文件 ' + name)
        try:
            doc = json.loads(file.read_text(encoding='utf-8'), object_pairs_hook=unique)
        except (RecursionError, UnicodeError, json.JSONDecodeError) as error:
            raise ValueError('请检查 JSON 文件 ' + name) from error
        if not isinstance(doc, dict):
            raise ValueError('需要 JSON 对象 ' + name)
        return doc

    raw = codec.pack(load('manifest.json'), load('scene.json'),
                     load('model.json') if 'model.json' in names else None)
    codec.check(raw)
    return raw

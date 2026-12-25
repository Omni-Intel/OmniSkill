"""Project-owned public metadata. Never put Runtime account keys in a project."""
from pathlib import Path
import re
import uuid


def suggest(idea):
    # The Skill normally supplies a creative title. This handles direct CLI use.
    for words,title in [('打字|键盘','打字练习'),('小鱼|鱼缸','脑波小鱼'),('睡眠|睡前','睡前时光'),
                        ('冥想|呼吸','呼吸花园'),('专注|学习','专注时光'),('花园|植物','脑波花园')]:
        if re.search(words,idea):
            if title=='打字练习' and '鱼' in idea:
                return '打字小鱼'
            return title
    return '脑波体验'


def profile(project,name=None,idea='',app_id=None,rename=False):
    project=Path(project)
    label=project/'app-name.txt'
    identity=project/'app-id.txt'
    if not project.is_dir() or label.is_symlink() or identity.is_symlink():
        raise ValueError('请检查应用项目目录和配置文件')
    if rename and not identity.exists():
        raise ValueError('旧项目没有 App ID，请先升级模板，首次使用真机需要重新确认')
    old=label.read_text(encoding='utf8').strip() if label.exists() else None
    if name is None:
        name=old or suggest(idea)
    name=name.strip()
    if not re.fullmatch(r'[\w·-][\w ·-]{0,47}',name):
        raise ValueError('应用名请使用 1–48 个中英文、数字、空格、下划线、中点或短横线')
    if identity.exists():
        existing=identity.read_text(encoding='ascii').strip()
        if app_id is not None and existing!=app_id:
            raise ValueError('项目已有不同的 App ID，改名请保留原 ID')
        app_id=existing
    elif app_id is None:
        app_id='local.omni.a'+uuid.uuid4().hex
    if not re.fullmatch(r'[a-z][a-z0-9]*(?:\.[a-z][a-z0-9]*){2,}',app_id) or len(app_id)>150:
        raise ValueError('请检查 App ID')
    if not identity.exists():
        with identity.open('x',encoding='ascii') as f:
            f.write(app_id)
    if old!=name:
        label.write_text(name,encoding='utf8')
    return name,app_id

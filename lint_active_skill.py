"""Prevent accidental rollback of the active creator flow during packaging."""
from pathlib import Path
import ast
import re

ROUTES=re.compile(
    r'OmniWave\s*Preview|(?:platform|runtime)\s+preview|--confirm-open-beta|'
    r'platform\s+pilot\s+(?:create|journey|revise)|--format[ =]+v[12]\b|omni\.app\.v[12]\b|'
    r'(?:默认|仅支持|只能|只支持|仅限)\s*(?:使用|选择|运行)?\s*(?:虚拟(?:设备|体验)|v[12]\b)',
    re.I)
CREATION=re.compile(
    r'\bpreview\b|--scene\b|(?<![./\w-])v[12](?![\w/])|'
    r'(?:必须|固定|一律|只允许|仅支持|只能|只支持|均要求|统一要求|仅限|默认要求)[^。，\n]{0,20}(?:O1|O2|250\s*Hz)|'
    r'(?:模型|算法)\s*(?:仅支持|只能|固定为|只允许|仅限|只支持)|'
    r'(?:仅支持|只允许|仅限|只能使用|只支持|统一使用|固定)[^。，\n]{0,20}(?:模型|算法|relative[- ]?alpha)',
    re.I)


def validate(path,text,primary):
    for number,line in enumerate(text.splitlines(),1):
        found=ROUTES.search(line) or (primary and CREATION.search(line))
        if found:
            raise ValueError(f'{path}:{number} 旧入口或固定输入约束 {found.group()}')
    if primary and not all(word in text for word in ('v3','普通 Wave','导入本地应用','真实设备','虚拟设备','playerInputs')):
        raise ValueError(f'{path} 缺少普通 Wave 入口、设备来源或玩家声明')


def check(root):
    skill=root/'skills/omni-eeg'
    docs={root/'README.md',skill/'SKILL.md',skill/'references/omni-app.md'}
    for path in sorted(docs | set((skill/'references').glob('*.md')) | {skill/'agents/openai.yaml'}):
        validate(path,path.read_text(encoding='utf8'),path in docs)
    scripts=skill/'scripts'
    if any((scripts/name).exists() for name in ('v2_project.py','recipe.py','portable_v2.py')):
        raise ValueError('历史格式代码必须在独立归档中')
    tree=ast.parse((scripts/'v3_project.py').read_text(encoding='utf8'))
    formats=[]
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and node.args and isinstance(node.args[0],ast.Constant):
            if node.args[0].value=='--format':
                values={k.arg:ast.literal_eval(k.value) for k in node.keywords if k.arg in ('default','choices')}
                formats.append(values)
    if formats!=[dict(default='v3',choices=('v3',))]:
        raise ValueError('新建入口只能创建 v3')


if __name__=='__main__':
    check(Path(__file__).resolve().parent)
    print('PASS active Skill documentation and creator defaults')

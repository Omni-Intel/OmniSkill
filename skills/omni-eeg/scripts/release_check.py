"""Catch missing, failed or stale CLI test outputs before local release."""
import hashlib,json
from pathlib import Path
from signal_io import check

FILES=('app.html','app-data.json','project.json','benchmark.json','app-tests.json')
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def receipt(out,script):
    return {'files':{k:digest(out/k) for k in FILES},'test_sha256':digest(Path(script))}

def verify(out):
    def load(name):
        p=out/name
        check(p.is_file(),f'缺少 {name}，请用 --test 和 --deploy none 重新运行')
        return json.loads(p.read_text())
    stamp=load('tested.json')
    for name in FILES:
        check((out/name).is_file() and stamp['files'].get(name)==digest(out/name),f'{name} 已改变，请重新测试')
    tests=load('app-tests.json')
    rows=load('benchmark.json')
    app=load('app-data.json')
    check(rows and tests and all(t['result'].get('ok') is True for t in tests),'存在失败或空测试')
    pairs=[(r['device'],r['model'],v) for r in rows for v in r['outputs']]
    check(len(tests)==sum(r['n'] for r in rows)==len(pairs),'测试覆盖数不匹配')
    check(pairs==[(x['case']['device'],x['case']['model'],x['case']['prediction']) for x in tests],'测试与预测不匹配')
    check(len(app['blocks'])==len(app['pred'])>0 and any(r['model']==app['model'] and r['outputs']==app['pred'] for r in rows),'应用与模型预测不匹配')
    check('/*SESSION*/null' not in (out/'app.html').read_text(),'数据注入失败')
    dest=out/'dist'
    check(not dest.is_symlink() and not (dest/'index.html').is_symlink(),'发布目录或文件不能是符号链接')
    check(not dest.exists() or all(p.name=='index.html' for p in dest.iterdir()),'发布目录含其他文件，请先检查')
    return len(tests)

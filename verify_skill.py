"""Exercise the real installer and offline demo in a disposable user home."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent

def verify(archive=None):
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), CODEX_HOME=str(home/'.codex'))
        def run(script, *args, success=True):
            p = subprocess.run([sys.executable,'-I','-B','-X','utf8',script,*args],
                               cwd=home, env=env, capture_output=True, encoding='utf-8', timeout=120)
            if (p.returncode == 0) != success:
                raise RuntimeError(p.stdout + p.stderr)
            return p.stdout + p.stderr

        for _ in range(2):
            run(ROOT/'install_global.py','--skill-only')
        for target,folder in [('--workbuddy','.workbuddy'),('--opencode','.config/opencode')]:
            run(ROOT/'install_global.py',target)
            installed=home/folder/'skills/omni-eeg/scripts/brain'
            missing=json.loads(run(installed,'runtime','model','check'))
            assert not missing['ready'] and not (home/'.quanyu-eeg/models').exists()
            run(installed,'runtime','model','install',success=False)
            assert not (home/'.quanyu-eeg/models').exists()
        assert not (home/'.codex').exists()
        skill = home/'.agents/skills/omni-eeg'
        assert list(skill.rglob('SKILL.md')) == [skill/'SKILL.md']
        refs = set((skill/'references').glob('*.md'))
        links = re.findall(r'\]\((references/[^)]+)\)',(skill/'SKILL.md').read_text(encoding='utf8'))
        assert refs and refs == {skill/path.partition('#')[0] for path in links}
        source = ROOT/'skills/omni-eeg'
        manifest = json.loads((skill/'.omni-eeg-manifest.json').read_text())
        assert {Path(k).as_posix() for k in manifest} == {p.relative_to(source).as_posix() for p in source.rglob('*')
                                 if p.is_file() and '__pycache__' not in p.parts and p.name != '.DS_Store'}
        for name in manifest:
            assert (source/name).read_bytes() == (skill/name).read_bytes()
        for name in ('omni-ble-address', 'StudyVisionMac', 'MonitorPanel'):
            binary = (skill/'scripts'/name).read_bytes()
            if re.search(rb'/(?:Users|home|var/folders)/|[a-zA-Z]:\\Users\\', binary, re.I):
                raise ValueError(f'{name} contains a local build path. Rebuild with path remapping.')
        brain = skill/'scripts/brain'
        project=home/'raw-app'
        spec=json.loads(run(brain,'runtime','app','--out',project))
        assert spec['schema']=='omni.eeg.v1' and (project/'runtime_client.py').is_file()
        assert Path(spec['entry']).is_file()
        run(brain,'runtime','app','--out',project,success=False)
        plan = json.loads(run(brain,'env','plan','--need','demo'))
        assert plan['status']=='ready' and not plan['network'] and not plan['actions']
        shared = json.loads(run(brain,'runtime','test','--out','shared'))
        assert shared['matched']==12 and shared['stopped'] and not shared['hardware_verified']
        assert set(shared['clients'])=={'HTTP','MCP','WebSocket'}
        assert set(shared['checks'])=={'trigger','recall','delete','reject_poor','revoke','independent_reader'}
        print('Shared HTTP/MCP/WebSocket checkpoints:',shared['matched'])
        print(run(brain,'run','--out','demo','--device','cyton','--seconds','12',
                  '--models','ratio,strict','--test',skill/'scripts/music_test.py','--deploy','none'))
        out = home/'demo'
        print(run(brain,'release','demo'))
        assert (out/'dist/index.html').is_file()
        (out/'app.html').write_text('modified')
        assert '已改变' in run(brain,'release','demo',success=False)
        if archive:
            with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
                for name in manifest:
                    z.write(skill/name,Path(name).as_posix())
            with zipfile.ZipFile(archive) as z:
                assert z.testzip() is None and 'scripts/.bundled' in z.namelist()
        print('PASS',len(refs),'references,',len(manifest),'files')

if __name__=='__main__':
    verify(*sys.argv[1:])

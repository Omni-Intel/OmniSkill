"""P0 adjunct of the existing Q09 gate. Run before the full Q09 verifier."""
from pathlib import Path
import hashlib, json, sys, subprocess
SHA=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    if len(sys.argv)!=4:
        sys.exit('usage: verify_shared.py release.json evidence-folder original-q09-file.json')
    release,folder,record=map(Path,sys.argv[1:])
    m=json.loads(release.read_bytes())
    if set(m.get('repos',{}))!={'runtime','website','wave','cloud','skill'}:
        sys.exit('Q09 BLOCKED release not frozen')
    here=Path(__file__).resolve().parent
    if SHA(here.parents[1]/'docs/product/SHARED_RUNTIME_P0.md')!=m['shared_gate']:
        sys.exit('Q09 BLOCKED shared gate drift')
    for platform in ('macOS','Windows'):
        proof=folder/platform/'report.json'
        if not proof.is_file():sys.exit('Q09 BLOCKED missing '+platform+' native shared-session evidence')
        entry=json.loads(proof.read_bytes())
        if entry.get('platform')!=platform:sys.exit('Q09 BLOCKED platform mismatch')
        abi=entry.get('abi')
        if abi not in (('312','313') if platform=='Windows' else ('312',)):
            sys.exit('Q09 BLOCKED missing or unsupported connector ABI')
        link=m['kit']['files'][('cp313/' if abi=='313' else '')+'runtime_link.pyc']
        subprocess.run([sys.executable,'-IB',here/'check.py',proof,'--manifest-sha256',SHA(release),
                        '--link-sha256',link,'--cycle',m['cycle'],'--engine',m['engine']],check=True)
    full=here.parent/'q09.py'
    if not full.is_file():sys.exit('Q09 BLOCKED full integrated evidence gate required')
    subprocess.run([sys.executable,'-IB',full,release,record],check=True)
if __name__=='__main__':main()

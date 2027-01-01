"""Exercise brain in isolated interpreters. Audit hooks exist only in this test."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

BRAIN = Path(__file__).resolve().parent / 'skills/omni-eeg/scripts/brain'
PROBE = """
import runpy, sys, json, os
sys.argv.pop(0)
events = []
def audit(event, args):
    if event == 'open' and args[0] == os.environ.get('INTERRUPT_PACKAGE', ''):
        print('CANCEL before package read', file=sys.stderr)
        raise KeyboardInterrupt
    if event.startswith(('socket.', 'http.client.', 'urllib.', 'webbrowser.')) or event in (
            'subprocess.Popen', 'os.system', 'os.posix_spawn', 'os.exec', 'os.startfile'):
        events.append(event)
        raise AssertionError(event)
sys.addaudithook(audit)
try:
    runpy.run_path(sys.argv[0], run_name='__main__')
except KeyboardInterrupt:
    sys.exit(130)
finally:
    print('AUDIT', json.dumps(events), file=sys.stderr)
"""


class LocalPublish(unittest.TestCase):
    def test_creator_and_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            env = dict(HOME=str(root), LOCALAPPDATA=str(root), TMPDIR=str(root),
                       USERPROFILE=str(root), PATH=os.defpath)
            if 'SystemRoot' in os.environ:
                env['SystemRoot'] = os.environ['SystemRoot']

            def run(*args, code=0):
                result = subprocess.run([sys.executable, '-ISB', '-c', PROBE, BRAIN, *args],
                                        env=env, cwd=root, capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertIn('AUDIT []', result.stderr.splitlines())
                if code == 130:
                    self.assertIn('CANCEL before package read', result.stderr)
                    self.assertNotIn('发布到云端', result.stdout)
                print(*args, 'exit', code, 'network/browser/process events=0')
                return result.stdout

            def creator(action, *args, code=0):
                return run('creator', action, '--project', '.', *args, code=code)

            # Synthetic creation choices only. Never provide publication consent.
            (root/'choice.json').write_text(json.dumps(dict(
                kind='none', name='Manual', reason='No sensor', artifacts=[],
                validationScope='component-only', adapter=None, delivery=None)))
            print(creator('begin', '--goal', 'Manual interaction', '--purpose', 'no-input', '--confirmed'))
            create = ('create', '--', 'app', '--id', 'lab.qa.local', '--name', 'Manual',
                      '--author', 'QA', '--no-input')
            creator(*create, code=2)
            for stage in ('prepare', 'choose', 'test'):
                args = ('--choice', 'choice.json', '--confirmed') if stage == 'choose' else ()
                print(creator(stage, *args))
            print(creator(*create))
            run('platform', 'check', 'app')
            for name in ('first.omniapp', 'repeat.omniapp'):
                creator('pack', '--out', name)
                receipt = json.loads(creator('verify-package', '--package', name))
                self.assertEqual(receipt['next'], 5)
                self.assertFalse(receipt['gui_verified'])
                digest = hashlib.sha256((root/name).read_bytes()).hexdigest()
                self.assertEqual(receipt['package_sha256'], digest)
                print(receipt)
                self.assertIn(digest, run('platform', 'check', name))
                self.assertIn('未上传', run('platform', 'publish', name))
                self.assertIn(digest, run('platform', 'list'))
            for entry in [('submit',), ('pilot', 'publish')]:
                env['INTERRUPT_PACKAGE'] = name
                run('platform', *entry, name, code=130)
                del env['INTERRUPT_PACKAGE']
                self.assertIn('未投稿', run('platform', *entry, name))
                # Stop here without a Wave click. No session or retry on re-entry.
                self.assertIn(digest, run('platform', 'list'))
                run('platform', *entry, name, '--channel', 'beta', '--confirm-rights',
                    '--confirm-v3-beta', code=2)
            run('platform', 'pilot', 'login', code=2)
            run('platform', 'pilot', 'status', '--v3-upload', '1'*32, code=2)
            run('platform', 'preview', name, code=1)
            self.assertEqual(hashlib.sha256((root/name).read_bytes()).hexdigest(), digest)


if __name__ == '__main__':
    unittest.main()

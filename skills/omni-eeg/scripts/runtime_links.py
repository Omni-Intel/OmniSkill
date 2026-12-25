"""Local desktop discovery. No credentials or per-application grants."""
from contextlib import contextmanager, ExitStack
import json
from pathlib import Path
from runtime_transport import exclusive, private_file


@contextmanager
def publish(port,ws):
    root=Path.home()/'.quanyu-eeg'/'links'
    alternate=root.with_name('links-v2')
    with ExitStack() as stack:
        if (alternate/'service.json').exists():
            root=alternate
        try:
            stack.enter_context(exclusive(root))
        except OSError:
            # Never replace a legacy process's discovery file or its session.
            if root==alternate or json.loads((root/'service.json').read_text()).get('protocol')=='omni.local.v2':
                raise
            root=alternate
            stack.enter_context(exclusive(root))
        path=root/'service.json'
        private_file(path,dict(port=port,ws=ws,protocol='omni.local.v2'))
        try:
            yield root.parent/'runtime-v2' if root==alternate else None
        finally:
            path.unlink(missing_ok=True)

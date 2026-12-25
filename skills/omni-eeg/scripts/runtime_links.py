"""Local desktop discovery. No credentials or per-application grants."""
from contextlib import contextmanager
from pathlib import Path
from runtime_transport import exclusive, private_file


@contextmanager
def publish(port,ws):
    root=Path.home()/'.quanyu-eeg'/'links'
    with exclusive(root):
        path=root/'service.json'
        private_file(path,dict(port=port,ws=ws,protocol='omni.local.v2'))
        try:
            yield
        finally:
            path.unlink(missing_ok=True)

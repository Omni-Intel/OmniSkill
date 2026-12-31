import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent/'skills/omni-eeg/scripts'))
import creator_runner as runner


@unittest.skipUnless(sys.platform=='darwin','Mac host')
class HostNode(unittest.TestCase):
    def test_active_only(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,HOME=tmp,PATH=''):
            versions=Path(tmp)/'.workbuddy/binaries/node/platforms/darwin-arm64/versions'
            node=versions/'1.2.3-1/bin/node'
            node.parent.mkdir(parents=True)
            node.touch(mode=0o700)
            marker=versions/'current'
            for invalid in ('../other','missing','..',''):
                marker.write_text(invalid)
                with self.assertRaises(ValueError):runner.validation_node()
            marker.write_text('1.2.3-1')
            self.assertEqual(runner.validation_node(),str(node))
            node.chmod(0o777)
            with self.assertRaises(ValueError):runner.validation_node()
            node.unlink()
            node.symlink_to(sys.executable)
            with self.assertRaises(ValueError):runner.validation_node()

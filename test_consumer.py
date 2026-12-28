import sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent/'skills/omni-eeg/scripts'))
from runtime_play import PageLease,readiness
from runtime_view import Scope
class Consumer(unittest.TestCase):
    def test_page_grace_and_late_leave(self):
        with patch('runtime_play.time.monotonic',return_value=20) as clock:
            lease=PageLease()
            first=lease.open()
            lease.leave(first)
            self.assertTrue(lease.alive())
            second=lease.open()
            lease.leave(first)
            clock.return_value=30
            self.assertTrue(lease.alive())
            lease.leave(second)
            clock.return_value=34
            self.assertFalse(lease.alive())
    def test_unusable_cannot_claim_ready(self):
        for reason,expected in [('等待本次设备的电极位置确认','needs_layout'),('缺少采集位置 O1','incompatible'),('平线，请检查电极','adjust')]:
            self.assertEqual(readiness(dict(state='unavailable',reason=reason)),expected)
        self.assertEqual(readiness(dict(state='idle',source='sdk',remaining_ms=0,signal_quality='usable')),'waiting')
        self.assertEqual(readiness(dict(state='idle',source='sdk',remaining_ms=250,signal_quality='usable')),'ready')
    def test_layout_revision_reset(self):
        scope=Scope()
        scope.device_layout(dict(layout_id='test',revision='2',montage=dict(evidence='fixed')))
        self.assertEqual(scope.layout_version,('test','2'))
        scope.clear()
        self.assertIsNone(scope.layout_version)

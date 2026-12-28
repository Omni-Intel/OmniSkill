"""Recommendations are offline plans, not successful model loads."""
from pathlib import Path
import sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent.resolve()/'skills/omni-eeg/scripts'))
import model_manager as mm


class Selection(unittest.TestCase):
    def test_indicator_before_method(self):
        root=Path(__file__).resolve().parent
        skill=(root/'skills/omni-eeg/SKILL.md').read_text(encoding='utf-8')
        guide=(root/'新手指南.md').read_text(encoding='utf-8')
        indicators=skill.split('\n02 ',1)[1].split('\n03 ',1)[0]
        example=guide.split('### 02',1)[1].split('\n##',1)[0].split('\n',1)[1].strip()
        self.assertEqual(len(example.splitlines()),2)
        self.assertIn(example,indicators)
        for field in ('脑电指标','采集位置'):
            self.assertIn(field,example)
        self.assertNotRegex(indicators,'模型|算法|下载|omnieeg.md|runtime model|https?://')
        methods=skill.split('\n07 ',1)[1].split('\n08 ',1)[0]
        for item in ('模型或算法','runtime model recommend','下载直链','实现源码'):
            self.assertIn(item,methods)

    def test_task_routes(self):
        with patch.object(mm,'inspect',side_effect=AssertionError('unexpected weight inspection')):
            for task,expected in [('raw',None),('bandpower','Welch PSD'),('motor-imagery','CSP + LDA'),
                                  ('ssvep','CCA'),('erp','Regularized LDA'),('emotion','Bandpower + linear SVM'),
                                  ('attention','Logistic regression'),('fatigue','Logistic regression')]:
                result=mm.recommend(task)
                self.assertEqual(result['model'],expected)
                self.assertFalse(result['download'] or result['install_required'] or result['ready'])
            for task in (None,'classification','unknown'):
                self.assertEqual(mm.recommend(task)['action'],'clarify')
            self.assertEqual(mm.recommend('encoder',True)['action'],'check_license')

    def test_explicit_encoder(self):
        for ready in (True,False):
            with patch.object(mm,'inspect',return_value=dict(ready=ready,invalid_or_missing=[],weights_dir='demo')):
                result=mm.recommend('encoder')
                self.assertEqual(result['action'],'reuse' if ready else 'ask_before_install')
                self.assertFalse(result['download'])

    def test_download_links_match_handbook(self):
        guide=(Path(mm.__file__).parents[1]/'references/omnieeg.md').read_text(encoding='utf8')
        with patch.object(mm,'inspect',return_value=dict(ready=True,weights_dir='demo')):
            for task in [*mm.TASKS,*mm.ALIASES,'encoder','unknown']:
                result=mm.recommend(task)
                self.assertEqual(bool(result['model']),bool(result['download_urls']))
                for url in result['download_urls'].values():
                    self.assertIn(']('+url+')',guide)
                    self.assertTrue(url.startswith('https://'))
                if result['task']=='encoder':
                    self.assertEqual(set(result['download_urls']),set(mm.oe.ASSETS))
                elif result['model']:
                    self.assertEqual(result['download_kind'],'algorithm_source')
            self.assertFalse(mm.recommend('encoder',True)['download_urls'])

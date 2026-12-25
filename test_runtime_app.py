import sys,unittest
from pathlib import Path
from unittest.mock import patch
import json
sys.path.insert(0,str(Path(__file__).resolve().parent/'skills/quanyu-eeg/scripts'))
import runtime_app


class Client(unittest.TestCase):
    url='http://127.0.0.1:18000/v1/eeg'
    def test_device_switch_and_revoke(self):
        with patch('runtime_client.http.client.HTTPConnection') as http, patch('runtime_client.time.sleep'):
            response=http.return_value.getresponse.return_value
            type(response).status=200
            base=dict(schema='omni.eeg.v1',source='virtual',unit='uV',hz=250,names=['CH1'],
                      session_id='a',epoch='1',rows=[[12]],stale=False,gap=False,start=0,cursor=1)
            frames=[base,dict(base,start=1,cursor=2),dict(base,epoch='2',gap=True),
                    dict(base,epoch='2',start=1,rows=[],stale=True)]
            response.read.side_effect=[json.dumps(data) for data in frames]
            results=[]
            def consume(data):
                results.append(data and data['cursor'])
                if len(results)==5:
                    response.status=403
            with self.assertRaises(PermissionError):
                runtime_app.run(self.url,'x'*43,consume)
            self.assertEqual(results,[1,2,None,1,None,None])
            self.assertIn('epoch=1&after=1',http.return_value.request.call_args_list[1].args[1])

    def test_refuse_other_hosts(self):
        with patch('runtime_client.http.client.HTTPConnection') as http:
            with self.assertRaises(ValueError):
                runtime_app.run('http://example.org:8000/v1/eeg','x'*43,lambda _:None)
            http.assert_not_called()

import io,json,sys,tempfile,unittest,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'skills/omni-eeg/scripts'))
import runtime_apps as apps

class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.src=self.root/'src'
        apps.main(['create',str(self.src),'--format','v1','--kind','trigger','--name','星','--author','QA','--id','cn.example.star'])
        (self.src/'cover.jpg').write_bytes(b'\xff\xd8\xff\xff\xd9')
        self.store=apps.Catalog(root=self.root/'user')

    def edit(self,filename='manifest.json',**updates):
        path=self.src/filename
        value=json.loads(path.read_text(encoding='utf8'))
        path.write_text(json.dumps(dict(value,**updates)),encoding='utf8')

    def test_lifecycle(self):
        data=apps.pack(self.src)
        self.assertEqual(data,apps.pack(self.src))
        self.store.publish(data)
        self.store.publish(data)
        old=self.store.get('/catalog/')
        self.assertEqual(len(old['apps']),1)
        self.assertNotIn('html',old['apps'][0])
        self.assertEqual(self.store.get('/catalog/'+old['rev']),{})
        self.edit(version='1.1.0')
        self.store.publish(apps.pack(self.src))
        new=self.store.get('/catalog/')
        self.assertNotEqual(new['rev'],old['rev'])
        self.assertEqual(new['apps'][0]['key'],old['apps'][0]['key'])
        self.assertRaises(ValueError,self.store.publish,data)
        self.edit(version='1.2.0',author='other')
        self.assertRaises(ValueError,self.store.publish,apps.pack(self.src))
        (self.store.root/'cn.example.star-1.1.0.omniapp').unlink()
        self.assertEqual(self.store.get('/catalog/'),old)

    def test_bad_neighbour(self):
        self.store.publish(apps.pack(self.src))
        (self.store.root/'bad.omniapp').write_bytes(b'bad')
        listing=self.store.get('/catalog/')
        self.assertEqual(len(listing['apps']),1)
        self.assertEqual(len(listing['errors']),1)

    def test_archive(self):
        for key in ('../test','secret.key','/tmp/test','native.exe'):
            out=io.BytesIO(apps.pack(self.src))
            with zipfile.ZipFile(out,'a') as z:z.writestr(key,b'')
            self.assertRaises(ValueError,apps.check,out.getvalue())
        self.assertRaises(ValueError,apps.check,b'x'*(apps.LIMIT+1))

    def test_contract(self):
        for name,field,value in [('manifest.json','runtime',2),('manifest.json','permissions',['raw']),('eeg-input.json','min_hz',12),('control.json','low',.99),('manifest.json','id','../a'),('manifest.json','name','<img>')]:
            p=self.src/name
            data=p.read_bytes()
            self.edit(name,**{field:value})
            self.assertRaises(ValueError,apps.pack,self.src)
            p.write_bytes(data)

    def test_offline(self):
        p=self.src/'index.html'
        p.write_bytes(p.read_bytes()+b'<script>fetch("https://example.invalid")</script>')
        self.assertRaises(ValueError,apps.pack,self.src)

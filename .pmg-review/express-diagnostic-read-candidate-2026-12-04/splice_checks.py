import base64,gzip,hashlib,importlib.util,io,json,pathlib,socket,tarfile,unittest
from unittest.mock import patch
P=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('express_transport_candidate',P/'transport.py')
t=importlib.util.module_from_spec(spec);spec.loader.exec_module(t);m=t.m
ROOT=P/'synthetic-controls-directory-fsync';ROOT.mkdir(mode=0o700,exist_ok=False)

def fixture(padding=False):
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w',format=tarfile.USTAR_FORMAT) as archive:
        for name,data in [('express/package.json',b'{"name":"@types/express","version":"5.0.6","types":"index.d.ts"}'),('express/index.d.ts',b'import x from "synthetic-core";')]:
            item=tarfile.TarInfo(name);item.size=len(data);archive.addfile(item,io.BytesIO(data))
    raw=bytearray(stream.getvalue())
    if padding:
        raw[22]=88;raw[148:156]=b' '*8;raw[148:156]=('%06o\0 '%sum(raw[:512])).encode()
    blob=gzip.compress(bytes(raw),mtime=0)
    return blob,'sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode()

class Response(io.BytesIO):
    status=200
    headers={}
    def __init__(self,body,url):super().__init__(body);self.url=url

class Checks(unittest.TestCase):
    def case(self,name):return ROOT/name
    def test_independent_review_required_before_get(self):
        self.assertFalse((P/'independent-review.json').exists())
        with self.assertRaises(ValueError):t.approved()
        self.assertFalse((P/'acquisition-intent.json').exists())
    def test_refused_padding_retains_verified_bytes(self):
        blob,sri=fixture(True);store=m.Store(self.case('padding-refusal'))
        result=m.inspect_offline(blob,sri,store)
        self.assertEqual((store.path/'verified-input.tgz').read_bytes(),blob)
        self.assertEqual(result['test_driver_observation']['diagnostic']['field_id'],'tar.name')
        self.assertEqual(store.written[:4],['intent.json','verified-compressed.json','verified-input.tgz','outer-length.json'])
        self.assertEqual(result['durable_recovery']['state'],'recorded-hold')
    def test_artifact_durable_before_parser(self):
        blob,sri=fixture();store=m.Store(self.case('artifact-before-parser'))
        def before(s):
            self.assertEqual((s.path/'verified-input.tgz').read_bytes(),blob)
            self.assertEqual(s.read('verified-compressed.json')['measured_sri'],sri)
        result=m.inspect_offline(blob,sri,store,on_parser=before)
        self.assertEqual(result['durable_recovery']['state'],'recorded-parser-result')
    def test_bad_sri_has_no_retention_or_parser(self):
        blob,_=fixture();store=m.Store(self.case('bad-sri'))
        result=m.inspect_offline(blob,'sha512-wrong',store)
        self.assertFalse((store.path/'verified-input.tgz').exists())
        self.assertFalse(result['test_driver_observation']['parser_started'])
    def test_retention_api_rechecks_sri_before_output(self):
        blob,_=fixture();store=m.Store(self.case('retention-sri'))
        with self.assertRaises(ValueError):store.retain_verified(blob,hashlib.sha256(blob).hexdigest(),'sha512-wrong')
        self.assertEqual(list(store.path.iterdir()),[])
    def test_compressed_cap_has_no_retention(self):
        blob=b'x'*32769;sri='sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode();store=m.Store(self.case('compressed-cap'))
        result=m.inspect_offline(blob,sri,store)
        self.assertFalse((store.path/'verified-input.tgz').exists());self.assertFalse(result['test_driver_observation']['parser_started'])
    def test_outer_cap_keeps_only_verified_compressed(self):
        blob=gzip.compress(b'\0'*65537,mtime=0);sri='sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode();store=m.Store(self.case('outer-cap'))
        result=m.inspect_offline(blob,sri,store)
        self.assertEqual((store.path/'verified-input.tgz').read_bytes(),blob)
        self.assertFalse(result['test_driver_observation']['parser_started']);self.assertFalse(result['test_driver_observation']['outer_length_observation']['admitted'])
    def test_digest_checkpoint_failure_prevents_retention(self):
        blob,sri=fixture();store=m.Store(self.case('checkpoint-failure'),failures=['verified-compressed.json'])
        result=m.inspect_offline(blob,sri,store)
        self.assertFalse((store.path/'verified-input.tgz').exists());self.assertFalse(result['test_driver_observation']['parser_started'])
    def test_artifact_failure_prevents_parser(self):
        blob,sri=fixture();store=m.Store(self.case('artifact-failure'),failures=['artifact-before-write'])
        result=m.inspect_offline(blob,sri,store)
        self.assertFalse((store.path/'verified-input.tgz').exists());self.assertFalse(result['test_driver_observation']['parser_started'])
    def test_partial_artifact_is_removed_on_failure(self):
        blob,sri=fixture();store=m.Store(self.case('partial-failure'),failures=['artifact-after-write'])
        result=m.inspect_offline(blob,sri,store)
        self.assertFalse((store.path/'.verified-input.partial').exists());self.assertFalse((store.path/'verified-input.tgz').exists())
        self.assertFalse(result['test_driver_observation']['parser_started'])
    def test_foreign_target_is_not_overwritten(self):
        blob,sri=fixture();store=m.Store(self.case('existing-target'))
        m.budget(7);(store.path/'verified-input.tgz').write_bytes(b'foreign')
        result=m.inspect_offline(blob,sri,store)
        self.assertEqual((store.path/'verified-input.tgz').read_bytes(),b'foreign');self.assertFalse(result['test_driver_observation']['parser_started'])
    def test_terminal_failure_keeps_verified_artifact_unknown(self):
        blob,sri=fixture();store=m.Store(self.case('terminal-failure'),failures=['terminal.json'])
        result=m.inspect_offline(blob,sri,store)
        self.assertEqual((store.path/'verified-input.tgz').read_bytes(),blob)
        self.assertEqual(result['durable_recovery']['state'],'unknown');self.assertFalse(result['durable_recovery']['relaunch_allowed'])
    def test_redirect_handler_refuses(self):
        with self.assertRaises(ValueError):t.NoRedirect().redirect_request(None,None,302,'',{},'https://unselected.example/')
    def test_fake_transport_exact_url_one_request(self):
        blob,sri=fixture(True);selected=json.loads((P/'selection.json').read_text());selected['sri']=sri
        case=self.case('fake-transport');case.mkdir(mode=0o700)
        for name in t.SOURCES:(case/name).write_text('synthetic identity bytes only')
        calls=[]
        class Opener:
            def open(self,req,timeout):
                calls.append(req.full_url)
                self.assertion=None
                if req.full_url!=selected['url'] or req.get_method()!='GET' or req.get_header('Authorization') is not None:
                    raise AssertionError('unselected request')
                return Response(blob,selected['url'])
        with patch.object(t,'P',case),patch.object(t,'approved',return_value=selected),patch.object(t.urllib.request,'build_opener',return_value=Opener()),patch('builtins.print'):
            code=t.main()
        self.assertEqual(code,1);self.assertEqual(calls,[selected['url']])
        self.assertEqual((case/'actual-inspection/verified-input.tgz').read_bytes(),blob)
        self.assertEqual(json.loads((case/'acquisition-terminal.json').read_text())['state'],'HOLD')

if __name__=='__main__':
    with patch('socket.create_connection',side_effect=AssertionError('network forbidden in splice fixtures')):
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Checks))
    payload=(json.dumps({'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
             'actual_network_requests':0,'real_archive_bytes':False,'selection_sha256':t.SELECTION_SHA,
             'source_sha256':{n:hashlib.sha256((P/n).read_bytes()).hexdigest() for n in t.SOURCES}},indent=2)+'\n').encode()
    m.budget(len(payload));(P/'TEST-RESULT.json').write_bytes(payload)
    raise SystemExit(not result.wasSuccessful())

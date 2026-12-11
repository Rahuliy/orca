import base64,gzip,hashlib,importlib.util,io,itertools,json,pathlib,socket,tarfile,unittest
from unittest.mock import patch
P=pathlib.Path(__file__).resolve().parent
RUN=P/'single-pass-controls'
RUN.mkdir(mode=0o700,exist_ok=False)
spec=importlib.util.spec_from_file_location('offline_diagnostics',P/'diagnostics.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
MANIFEST=json.dumps({'name':'@types/express','version':'5.0.6','types':'index.d.ts'}).encode()
SEQUENCE=itertools.count();OBSERVATIONS=[]

def raw_fixture(fmt=tarfile.USTAR_FORMAT, extra=(), pax=None):
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode='w',format=fmt) as archive:
        for name,data,kind in [('express/package.json',MANIFEST,tarfile.REGTYPE),('express/index.d.ts',b'import * as core from "express-serve-static-core";',tarfile.REGTYPE)]+list(extra):
            info=tarfile.TarInfo(name);info.type=kind;info.size=len(data)
            if kind==tarfile.SYMTYPE:info.linkname='../unselected'
            if pax:info.pax_headers=pax
            archive.addfile(info,io.BytesIO(data))
    return buf.getvalue()

def changed(raw,start,value):
    result=bytearray(raw);result[start:start+len(value)]=value
    block=(start//512)*512;result[block+148:block+156]=b' '*8
    total=sum(result[block:block+512]);result[block+148:block+156]=('%06o\0 ' % total).encode()
    return bytes(result)

def sri(blob):return 'sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode()

def run_blob(blob, failures=(), callback=None, expected=None):
    label='fixture-%02d' % next(SEQUENCE)
    store=m.Store(RUN/label,failures)
    result=m.inspect_offline(blob,expected or sri(blob),store,callback)
    try:m.legacy.verify_and_inspect(blob,expected or sri(blob));legacy_accept=True
    except Exception:legacy_accept=False
    observed=result['test_driver_observation']
    OBSERVATIONS.append({'case':label,'legacy_accept':legacy_accept,'candidate_accept':observed['state']=='accepted-by-unchanged-policy',
                         'phase':observed['phase'],'diagnostic':observed.get('diagnostic'),
                         'durable_recovery':result['durable_recovery']})
    return store,result,legacy_accept

class Checks(unittest.TestCase):
    def assertParity(self,raw,accept):
        store,result,old=run_blob(gzip.compress(raw,mtime=0))
        self.assertEqual(old,accept)
        self.assertEqual(result['test_driver_observation']['state']=='accepted-by-unchanged-policy',accept)
        return store,result
    def test_ustar_unchanged(self):self.assertParity(raw_fixture(),True)
    def test_gnu_short_unchanged(self):self.assertParity(raw_fixture(tarfile.GNU_FORMAT),True)
    def test_gnu_extended_unchanged(self):
        raw=raw_fixture(tarfile.GNU_FORMAT,[('express/'+('x'*110)+'.d.ts',b'x',tarfile.REGTYPE)])
        with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as reader:self.assertEqual(len(reader.getmembers()),3)
        _,r=self.assertParity(raw,False)
        self.assertEqual(r['test_driver_observation']['diagnostic']['field_id'],'tar.entry-type')
    def test_pax_extended_unchanged(self):
        raw=raw_fixture(tarfile.PAX_FORMAT,pax={'comment':'synthetic only'})
        with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as reader:self.assertEqual(len(reader.getmembers()),2)
        _,r=self.assertParity(raw,False)
        self.assertEqual(r['test_driver_observation']['diagnostic']['field_id'],'tar.entry-type')
    def test_name_padding_field(self):
        raw=changed(raw_fixture(),22,b'X')
        with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as reader:self.assertEqual(reader.next().name,'express/package.json')
        _,r=self.assertParity(raw,False);d=r['test_driver_observation']['diagnostic']
        self.assertEqual((d['field_id'],d['field_offset'],d['offending_absolute_byte_offset']),('tar.name',0,22))
    def test_ustar_prefix_field(self):
        _,r=self.assertParity(changed(raw_fixture(),346,b'X'),False);d=r['test_driver_observation']['diagnostic']
        self.assertEqual((d['format_id'],d['field_id'],d['field_offset']),('posix-ustar','ustar.name-prefix',345))
    def test_gnu_legacy_prefix_field(self):
        _,r=self.assertParity(changed(raw_fixture(tarfile.GNU_FORMAT),346,b'X'),False);d=r['test_driver_observation']['diagnostic']
        self.assertEqual((d['format_id'],d['field_id'],d['field_offset']),('gnu','gnu-extension-in-legacy-prefix-view',345))
    def test_link_padding_field(self):
        _,r=self.assertParity(changed(raw_fixture(),158,b'X'),False);d=r['test_driver_observation']['diagnostic']
        self.assertEqual((d['field_id'],d['field_offset'],d['offending_absolute_byte_offset']),('tar.link-name',157,158))
    def test_unknown_format_refusal(self):
        _,r=self.assertParity(changed(raw_fixture(),257,b'other!'),False)
        self.assertEqual(r['test_driver_observation']['diagnostic']['field_id'],'tar.format')
    def test_unknown_version_acceptance_not_relaxed(self):
        _,r=self.assertParity(changed(raw_fixture(),263,b'99'),True)
        self.assertEqual(m.format_id(changed(raw_fixture(),263,b'99')[:512]),'legacy-admitted-unknown-version')
    def test_escape_preserved(self):self.assertParity(raw_fixture(extra=[('express/../bad',b'x',tarfile.REGTYPE)]),False)
    def test_link_preserved(self):self.assertParity(raw_fixture(extra=[('express/link',b'',tarfile.SYMTYPE)]),False)
    def test_duplicate_preserved(self):self.assertParity(raw_fixture(extra=[('express/index.d.ts',b'x',tarfile.REGTYPE)]),False)
    def test_compressed_cap_preserved(self):
        _,r,old=run_blob(b'x'*32769)
        self.assertFalse(old);self.assertFalse(r['test_driver_observation']['parser_started'])
        self.assertEqual(r['test_driver_observation']['observed_compressed_bytes'],32769)
    def test_outer_cap_preserved(self):
        _,r,old=run_blob(gzip.compress(b'\0'*65537,mtime=0))
        self.assertFalse(old);o=r['test_driver_observation']['outer_length_observation']
        self.assertEqual(o['produced_bytes'],65537);self.assertFalse(o['admitted'])
    def test_digest_and_outer_durable_before_parser(self):
        def before(store):
            row=store.read('verified-compressed.json');outer=store.read('outer-length.json')
            self.assertTrue(row['sri_matched']);self.assertLessEqual(row['measured_compressed_bytes'],32768)
            self.assertLessEqual(outer['measured_outer_bytes'],65536)
            self.assertEqual(store.written,['intent.json','verified-compressed.json','outer-length.json'])
        _,r,_=run_blob(gzip.compress(raw_fixture(),mtime=0),callback=before)
        self.assertEqual(r['durable_recovery']['state'],'recorded-parser-result')
    def test_wrong_sri_no_parser(self):
        store,r,_=run_blob(gzip.compress(raw_fixture(),mtime=0),expected='sha512-not-the-input')
        self.assertFalse(r['test_driver_observation']['parser_started']);self.assertFalse((store.path/'verified-compressed.json').exists())
    def test_intent_failure_unknown(self):
        _,r,_=run_blob(gzip.compress(raw_fixture(),mtime=0),failures=['intent.json'])
        self.assertFalse(r['test_driver_observation']['parser_started']);self.assertEqual(r['durable_recovery']['state'],'unknown')
    def test_compressed_checkpoint_failure_stops(self):
        _,r,_=run_blob(gzip.compress(raw_fixture(),mtime=0),failures=['verified-compressed.json'])
        self.assertFalse(r['test_driver_observation']['parser_started']);self.assertEqual(r['durable_recovery']['state'],'recorded-hold')
    def test_outer_checkpoint_failure_stops(self):
        _,r,_=run_blob(gzip.compress(raw_fixture(),mtime=0),failures=['outer-length.json'])
        self.assertFalse(r['test_driver_observation']['parser_started']);self.assertEqual(r['durable_recovery']['state'],'recorded-hold')
    def test_terminal_failure_unknown(self):
        _,r,_=run_blob(gzip.compress(raw_fixture(),mtime=0),failures=['terminal.json'])
        self.assertFalse(r['test_driver_observation']['terminal_persisted']);self.assertEqual(r['durable_recovery']['state'],'unknown')
    def test_malformed_terminal_unknown(self):
        store=m.Store(RUN/('fixture-%02d'%next(SEQUENCE)))
        store.write('intent.json',{'attempt_id':'synthetic','input_sha256':'hash'})
        m.budget(1);(store.path/'terminal.json').write_bytes(b'{')
        self.assertEqual(m.recover(store)['state'],'unknown')

if __name__=='__main__':
    with patch('socket.create_connection',side_effect=AssertionError('network forbidden in offline fixtures')):
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Checks))
    payload={'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'network':False,
             'new_read_selected':False,'acceptance_policy_changed':False,'fixture_observations':OBSERVATIONS,
             'diagnostics_sha256':hashlib.sha256((P/'diagnostics.py').read_bytes()).hexdigest(),
             'legacy_copy_sha256':hashlib.sha256((P/'legacy_policy.py').read_bytes()).hexdigest()}
    data=(json.dumps(payload,indent=2)+'\n').encode();m.budget(len(data))
    with (P/'CHECKS-single-pass.json').open('xb') as f:f.write(data)
    raise SystemExit(not result.wasSuccessful())

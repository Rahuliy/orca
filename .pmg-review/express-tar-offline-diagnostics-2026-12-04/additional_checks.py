import base64,gzip,hashlib,importlib.util,io,json,pathlib,tarfile,unittest
from unittest.mock import patch
P=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('diag_additional',P/'diagnostics.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
RUN=P/'additional-controls';RUN.mkdir(mode=0o700,exist_ok=False)

def make():
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode='w',format=tarfile.USTAR_FORMAT) as archive:
        for name,data in [('express/package.json',b'{"name":"@types/express","version":"5.0.6","types":"index.d.ts"}'),('express/index.d.ts',b'import x from "core";')]:
            info=tarfile.TarInfo(name);info.size=len(data);archive.addfile(info,io.BytesIO(data))
    raw=buf.getvalue();blob=gzip.compress(raw,mtime=0)
    return raw,blob,'sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode()

class Additional(unittest.TestCase):
    def test_one_decompression_in_candidate_pipeline(self):
        _,blob,sri=make();store=m.Store(RUN/'single-decompression')
        original=m.zlib.decompressobj
        with patch.object(m.zlib,'decompressobj',wraps=original) as counter:
            result=m.inspect_offline(blob,sri,store)
            self.assertEqual(counter.call_count,1)
        self.assertEqual(result['durable_recovery']['state'],'recorded-parser-result')
    def test_second_header_absolute_field_offset(self):
        raw,_,_=make();data=bytearray(raw);start=raw.find(b'express/index.d.ts')
        self.assertEqual(start%512,0);data[start+158]=88;data[start+148:start+156]=b' '*8
        data[start+148:start+156]=('%06o\0 '%sum(data[start:start+512])).encode()
        blob=gzip.compress(bytes(data),mtime=0);sri='sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode()
        result=m.inspect_offline(blob,sri,m.Store(RUN/'second-header'))
        d=result['test_driver_observation']['diagnostic']
        self.assertEqual((d['field_id'],d['field_offset'],d['offending_absolute_byte_offset']),('tar.link-name',start+157,start+158))
    def test_checkpoint_wrong_identity_is_unknown(self):
        _,blob,sri=make();store=m.Store(RUN/'checkpoint-identity');m.inspect_offline(blob,sri,store)
        row=store.read('verified-compressed.json');row['attempt_id']='wrong-synthetic-identity'
        payload=json.dumps(row).encode();m.budget(len(payload));(store.path/'verified-compressed.json').write_bytes(payload)
        self.assertEqual(m.recover(store)['state'],'unknown')
    def test_receipt_ceiling_stops_before_write(self):
        store=m.Store(RUN/'receipt-cap')
        store.write('intent.json',{'attempt_id':'synthetic','input_sha256':'synthetic'})
        with self.assertRaises(ValueError):store.write('terminal.json',{'data':'x'*4096})
        self.assertFalse((store.path/'terminal.json').exists());self.assertEqual(m.recover(store)['state'],'unknown')

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Additional))
    payload=(json.dumps({'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
             'network':False,'acceptance_policy_changed':False,'diagnostics_sha256':hashlib.sha256((P/'diagnostics.py').read_bytes()).hexdigest()},indent=2)+'\n').encode()
    m.budget(len(payload));(P/'CHECKS-additional.json').write_bytes(payload)
    raise SystemExit(not result.wasSuccessful())

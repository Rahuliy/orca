import base64,gzip,hashlib,importlib.util,io,json,pathlib,tarfile,unittest
P=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('inspect_pinned_archive',P/'inspect_once.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
MANIFEST=json.dumps({'name':'@types/express','version':'5.0.6','types':'index.d.ts'}).encode()

def archive(extra=None,raw_change=None):
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w',format=tarfile.USTAR_FORMAT) as t:
        for name,data,kind in [('express/package.json',MANIFEST,tarfile.REGTYPE),('express/index.d.ts',b'import x from "real-edge";',tarfile.REGTYPE)]+(extra or []):
            item=tarfile.TarInfo(name);item.type=kind;item.size=len(data)
            if kind==tarfile.SYMTYPE:item.linkname='outside'
            t.addfile(item,io.BytesIO(data))
    raw=stream.getvalue()
    return gzip.compress(raw_change(raw) if raw_change else raw,mtime=0)

def inspect(blob):
    sri='sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode()
    return m.verify_and_inspect(blob,sri)

class Checks(unittest.TestCase):
    def test_positive_only_observes_import(self):
        r=inspect(archive());self.assertEqual(r['declarations'][0]['observed_import_reference_edges'][0]['modules'],['real-edge'])
    def test_sri_before_gzip(self):
        with self.assertRaisesRegex(ValueError,'SRI mismatch'):m.verify_and_inspect(b'not gzip','sha512-wrong')
    def test_escape(self):
        with self.assertRaisesRegex(ValueError,'path escape'):inspect(archive([('express/../escape',b'x',tarfile.REGTYPE)]))
    def test_absolute(self):
        with self.assertRaisesRegex(ValueError,'path escape'):inspect(archive([('/absolute',b'x',tarfile.REGTYPE)]))
    def test_link(self):
        with self.assertRaisesRegex(ValueError,'link/special'):inspect(archive([('express/link',b'',tarfile.SYMTYPE)]))
    def test_special(self):
        with self.assertRaisesRegex(ValueError,'link/special'):inspect(archive([('express/device',b'',tarfile.CHRTYPE)]))
    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,'duplicate'):inspect(archive([('express/index.d.ts',b'x',tarfile.REGTYPE)]))
    def test_bad_checksum(self):
        with self.assertRaisesRegex(ValueError,'checksum'):inspect(archive(raw_change=lambda raw:b'X'+raw[1:]))
    def test_tar_boundary(self):
        with self.assertRaises(ValueError):inspect(archive(raw_change=lambda raw:raw[:2048]))
    def test_gzip_boundary(self):
        with self.assertRaises(ValueError):inspect(archive()[:-4])
    def test_outer_ceiling(self):
        with self.assertRaisesRegex(ValueError,'decompression ceiling'):inspect(gzip.compress(b'\0'*65537,mtime=0))
    def test_compressed_ceiling(self):
        with self.assertRaisesRegex(ValueError,'compressed ceiling'):inspect(b'x'*32769)
    def test_concatenated_gzip(self):
        with self.assertRaisesRegex(ValueError,'concatenated'):inspect(archive()+gzip.compress(b'x'))

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Checks))
    payload={'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'network':False,'filesystem_extraction':False,'controller_sha256':hashlib.sha256((P/'inspect_once.py').read_bytes()).hexdigest()}
    m.save('parser-checks.json',payload)
    raise SystemExit(not result.wasSuccessful())

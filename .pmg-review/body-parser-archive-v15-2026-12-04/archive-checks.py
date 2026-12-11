"""Synthetic filesystem/fake transport only; no approval file or subprocess is created."""
import ast,base64,errno,contextlib,copy,gzip,hashlib,importlib.util,io,json,os,pathlib,socket,stat,tarfile,types,unittest
from unittest.mock import patch
P=pathlib.Path(__file__).resolve().parent
REPORT=pathlib.Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v15-2026-12-04')
ROOT=REPORT/'archive-synthetic-capture-binding';ROOT.mkdir(mode=0o700,exist_ok=False)
spec=importlib.util.spec_from_file_location('trusted_candidate_bootstrap',P/'bootstrap.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
sha=lambda value:hashlib.sha256(value).hexdigest()
COUNTS={'fake_requests':0,'fake_children':0,'real_requests':0,'real_children':0,'approval_files':0}

def fixture(padding=False):
    output=io.BytesIO()
    with tarfile.open(fileobj=output,mode='w',format=tarfile.USTAR_FORMAT) as archive:
        for name,data in [('body-parser/package.json',b'{"name":"@types/body-parser","version":"2.2.0","types":"index.d.ts"}'),('body-parser/index.d.ts',b'/* import bad from "example-only"; function json(x: Bad): Nope; */\nimport { NextHandleFunction } from "connect";\ndeclare namespace bodyParser {\n function json(options?: OptionsJson): NextHandleFunction;\n function raw(options?: Options): NextHandleFunction;\n function text(options?: OptionsText): NextHandleFunction;\n function urlencoded(options?: OptionsUrlencoded): NextHandleFunction;\n}')]:
            item=tarfile.TarInfo(name);item.size=len(data);archive.addfile(item,io.BytesIO(data))
    raw=bytearray(output.getvalue())
    if padding:raw[99]=88;raw[148:156]=b' '*8;raw[148:156]=('%06o\0 '%sum(raw[:512])).encode()
    blob=gzip.compress(bytes(raw),mtime=0)
    return blob,'sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode()

def bundle(case,sri=None):
    case.mkdir(mode=0o700,exist_ok=True)
    command=(json.dumps(b.expected_command(case),sort_keys=True)+'\n').encode()
    sources={name:b.read_snapshot(P,name,65536) for name in ('bootstrap.py','run_selected.py',*b.SOURCE_NAMES)}
    # In-memory synthetic review fixture; no file can authorize the real candidate.
    review={'reviewer':'synthetic-independent-reviewer','evidence':'in-memory fake only; no execution approval','decision':'approved-one-body-parser-archive-diagnostic','selection_sha256':b.SELECTION_SHA,
        'source_sha256':{name:sha(sources[name]) for name in b.SOURCE_NAMES},
        'runtime_pins_sha256':sha((P/'RUNTIME-PINS.json').read_bytes()),'parent_sha256':sha(sources['run_selected.py']),'bootstrap_sha256':sha(sources['bootstrap.py']),'run_command_sha256':sha(command)}
    def reader(root,name,cap):
        if name=='independent-review.json':return json.dumps(review,sort_keys=True).encode()
        if name=='RUN-COMMAND.json':return command
        if (root/name).exists():return b.read_snapshot(root,name,cap)
        return b.read_snapshot(P,name,cap)
    verified=b.verify(case,reader=reader)
    if sri is not None:
        # Synthetic SRI changes only this private test object after the real binding gate.
        verified.selection={**verified.selection,'sri':sri}
    return verified,reader

class Response(io.BytesIO):
    status=200;headers={}
    def __init__(self,body,url):super().__init__(body);self.url=url

class Checks(unittest.TestCase):
    def case(self,name):return ROOT/name
    def parser(self,name):
        verified,_=bundle(self.case(name));return verified.load('parser.py')
    def inspect(self,name,blob=None,sri=None,failures=(),on_parser=None):
        m=self.parser(name)
        if blob is None:blob,sri=fixture()
        store=m.Store(m.P/'inspection',failures=failures)
        return m,store,m.inspect_offline(blob,sri,store,on_parser=on_parser)
    def pipeline(self,name,failures=(),padding=False,force_zero=False,io_fault=None,response_kind=None):
        blob,sri=fixture(padding);case=self.case(name);verified,_=bundle(case,sri);parent=verified.load('run_selected.py');calls=[]
        class Opener:
            def open(inner,req,timeout):
                self.assertEqual(req.full_url,verified.selection['url']);self.assertEqual(req.get_method(),'GET')
                self.assertIsNone(req.get_header('Authorization'));calls.append(req.full_url);COUNTS['fake_requests']+=1
                response=Response(blob,req.full_url)
                if response_kind=='short':
                    read=response.read;response.read=lambda size:read(min(size,7))
                elif response_kind=='overrun':response=Response(b'x'*32769,req.full_url)
                elif response_kind=='declared':response.headers={'Content-Length':'32769'}
                elif response_kind=='truncated':response.headers={'Content-Length':str(len(blob)+1)}
                elif response_kind=='encoding':response.headers={'Content-Encoding':'gzip'}
                elif response_kind=='status':response.status=302
                elif response_kind=='url':response.url='https://registry.npmjs.org/other'
                elif response_kind=='sri':response=Response(blob[:-1]+bytes([blob[-1]^1]),req.full_url)
                return response
        def runner(argv,**kwargs):
            COUNTS['fake_children']+=1
            self.assertEqual(argv[-1],verified.binding);self.assertEqual(kwargs['env'],{'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'})
            self.assertEqual(kwargs['timeout'],20)
            child,_=bundle(case,sri);self.assertEqual(child.binding,argv[-1])
            intent=json.loads((case/'parent-intent.json').read_text());child.parent_attempt_id=intent['attempt_id']
            transport=child.load('transport.py');original_store=transport.m.Store
            original_open=transport.m.os.open;original_fsync=transport.m.os.fsync
            def open_fault(path,flags,*args,**kw):
                if io_fault=='terminal-write' and pathlib.Path(path)==case/'actual-inspection/terminal.json' and flags & os.O_CREAT:
                    raise OSError(errno.ENOSPC,'synthetic terminal open failure',str(path))
                return original_open(path,flags,*args,**kw)
            def fsync_fault(fd):
                directory=case/'actual-inspection'
                if io_fault=='terminal-fsync' and (directory/'terminal.json').exists():
                    info=os.fstat(fd)
                    if stat.S_ISDIR(info.st_mode) and (info.st_dev,info.st_ino)==(directory.stat().st_dev,directory.stat().st_ino):
                        raise OSError(errno.EIO,'synthetic terminal directory fsync failure')
                return original_fsync(fd)
            with patch.object(transport.urllib.request,'build_opener',return_value=Opener()),patch.object(transport.m,'Store',side_effect=lambda path:original_store(path,failures=failures)),patch.object(transport.m.os,'open',side_effect=open_fault),patch.object(transport.m.os,'fsync',side_effect=fsync_fault),contextlib.redirect_stdout(io.StringIO()) as output:
                code=transport.main()
            return types.SimpleNamespace(returncode=0 if force_zero else code,stdout=output.getvalue().encode(),stderr=b'')
        with patch.object(parent.subprocess,'run',side_effect=runner),contextlib.redirect_stdout(io.StringIO()):code=parent.main()
        return code,case,parent,calls

    # The fourteen original policy/ordering checks, retained on the corrected composition.
    def test_review_required_before_helpers_or_markers(self):
        with self.assertRaises(OSError):b.verify(P)
        self.assertFalse((P/'independent-review.json').exists());self.assertFalse((P/'parent-intent.json').exists())
    def test_refused_padding_retains_verified_bytes(self):
        blob,sri=fixture(True);m,s,r=self.inspect('padding',blob,sri)
        self.assertEqual((s.path/'verified-input.tgz').read_bytes(),blob)
        self.assertEqual(r['test_driver_observation']['diagnostic']['field_id'],'tar.name')
        self.assertEqual(s.written[:4],['intent.json','verified-compressed.json','verified-input.tgz','outer-length.json'])
        self.assertEqual(r['durable_recovery']['state'],'recorded-hold')
    def test_artifact_durable_before_parser(self):
        blob,sri=fixture();seen=[]
        def before(s):seen.append((s.path/'verified-input.tgz').read_bytes());self.assertEqual(s.read('verified-compressed.json')['measured_sri'],sri)
        m,s,r=self.inspect('durable-before',blob,sri,on_parser=before)
        self.assertEqual(seen,[blob]);self.assertTrue(m.inspection_success(r))
    def test_bad_sri_has_no_retention_or_parser(self):
        blob,_=fixture();m,s,r=self.inspect('bad-sri',blob,'sha512-wrong')
        self.assertFalse((s.path/'verified-input.tgz').exists());self.assertFalse(r['test_driver_observation']['parser_started'])
    def test_retention_rechecks_sri(self):
        m=self.parser('retention-sri');s=m.Store(m.P/'inspection');blob,_=fixture()
        with self.assertRaises(ValueError):s.retain_verified(blob,sha(blob),'sha512-wrong')
        self.assertEqual(list(s.path.iterdir()),[])
    def test_compressed_ceiling_no_retention(self):
        blob=b'x'*32769;sri='sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode();m,s,r=self.inspect('compressed-cap',blob,sri)
        self.assertFalse((s.path/'verified-input.tgz').exists());self.assertFalse(r['test_driver_observation']['parser_started'])
    def test_outer_ceiling_keeps_verified_compressed_only(self):
        blob=gzip.compress(b'\0'*65537,mtime=0);sri='sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode();m,s,r=self.inspect('outer-cap',blob,sri)
        self.assertEqual((s.path/'verified-input.tgz').read_bytes(),blob);self.assertFalse(r['test_driver_observation']['parser_started'])
    def test_checkpoint_failure_prevents_retention(self):
        m,s,r=self.inspect('checkpoint-failure',failures=['verified-compressed.json'])
        self.assertFalse((s.path/'verified-input.tgz').exists());self.assertFalse(r['test_driver_observation']['parser_started'])
    def test_artifact_failure_prevents_parser(self):
        m,s,r=self.inspect('artifact-before',failures=['artifact-before-write'])
        self.assertFalse((s.path/'verified-input.tgz').exists());self.assertFalse(r['test_driver_observation']['parser_started'])
    def test_owned_partial_removed_after_write_failure(self):
        m,s,r=self.inspect('artifact-after',failures=['artifact-after-write'])
        self.assertFalse((s.path/'.verified-input.partial').exists());self.assertFalse(r['test_driver_observation']['parser_started'])
    def test_preexisting_foreign_target_not_replaced(self):
        m=self.parser('foreign-existing');s=m.Store(m.P/'inspection');final=s.path/'verified-input.tgz';final.write_bytes(b'foreign');identity=final.stat().st_ino;blob,sri=fixture()
        r=m.inspect_offline(blob,sri,s);self.assertEqual(final.read_bytes(),b'foreign');self.assertEqual(final.stat().st_ino,identity);self.assertFalse(r['test_driver_observation']['parser_started'])
    def test_terminal_failure_keeps_artifact_unknown(self):
        m,s,r=self.inspect('terminal-failure',failures=['terminal.json'])
        self.assertTrue((s.path/'verified-input.tgz').exists());self.assertEqual(r['durable_recovery']['state'],'unknown');self.assertFalse(m.inspection_success(r))
    def test_redirect_refused(self):
        verified,_=bundle(self.case('redirect'));t=verified.load('transport.py')
        with self.assertRaises(ValueError):t.NoRedirect().redirect_request(None,None,302,'',{},'https://unselected.example/')
    def test_fake_transport_literal_url_once(self):
        code,case,parent,calls=self.pipeline('fake-padding',padding=True)
        self.assertEqual(code,1);self.assertEqual(len(calls),1);self.assertEqual(json.loads((case/'acquisition-terminal.json').read_text())['state'],'HOLD')

    def test_r1_accepted_transport_parent_success_and_no_relaunch(self):
        code,case,parent,calls=self.pipeline('accepted-pipeline');self.assertEqual(code,0);self.assertEqual(len(calls),1)
        self.assertEqual(json.loads((case/'parent-terminal.json').read_text())['state'],'accepted-diagnostic')
        with patch.object(parent.subprocess,'run',side_effect=AssertionError('no relaunch')):
            with self.assertRaises(FileExistsError):parent.main()
    def test_r1_terminal_write_failure_through_parent(self):
        code,case,_,_=self.pipeline('pipeline-terminal-write',io_fault='terminal-write');self.assertEqual(code,1)
        row=json.loads((case/'acquisition-terminal.json').read_text());self.assertEqual(row['state'],'HOLD');self.assertEqual(row['inspection']['test_driver_observation']['state'],'accepted-by-unchanged-policy');self.assertEqual(row['inspection']['durable_recovery']['state'],'unknown')
    def test_r1_terminal_directory_fsync_failure_through_parent(self):
        code,case,_,_=self.pipeline('pipeline-terminal-fsync',io_fault='terminal-fsync');self.assertEqual(code,1)
        row=json.loads((case/'acquisition-terminal.json').read_text());self.assertFalse(row['inspection']['test_driver_observation']['terminal_persisted']);self.assertEqual(row['inspection']['durable_recovery']['state'],'unknown')
    def test_r1_parent_rejects_zero_exit_without_durable_success(self):
        code,case,_,_=self.pipeline('pipeline-forced-zero',failures=['terminal.json'],force_zero=True)
        self.assertEqual(code,1);self.assertEqual(json.loads((case/'parent-terminal.json').read_text())['exit_code'],0)
    def test_r1_identity_missing_mismatch_unknown_refused(self):
        m,s,r=self.inspect('identity-result');self.assertTrue(m.inspection_success(r))
        for change in ['missing','unknown','attempt','digest','persistence','parser','outer']:
            with self.subTest(change=change):
                bad=copy.deepcopy(r)
                if change=='missing':bad.pop('durable_recovery')
                elif change=='unknown':bad['durable_recovery']['state']='unknown'
                elif change=='persistence':bad['test_driver_observation']['terminal_persisted']=False
                elif change=='parser':bad['test_driver_observation']['parser_started']=False
                elif change=='outer':bad['test_driver_observation']['outer_length_observation']['admitted']=False
                else:bad['durable_recovery']['attempt_id' if change=='attempt' else 'input_sha256']='different'
                self.assertFalse(m.inspection_success(bad))
    def test_r1_actual_receipt_mismatch_is_unknown(self):
        m,s,r=self.inspect('identity-disk');terminal=s.read('terminal.json');terminal['attempt_id']='changed';(s.path/'terminal.json').write_text(json.dumps(terminal))
        self.assertEqual(m.recover(s)['state'],'unknown')
    def test_r1_accepted_receipt_without_parser_evidence_cannot_skip_artifact(self):
        m,s,r=self.inspect('identity-contradiction');terminal=s.read('terminal.json');terminal['parser_started']=False;(s.path/'terminal.json').write_text(json.dumps(terminal))
        self.assertEqual(m.recover(s)['state'],'unknown')
    def test_r2_tampered_helpers_refuse_before_sentinel_or_markers(self):
        for name in ['legacy_policy.py','parser.py','transport.py','run_selected.py','bootstrap.py','stage-budget.py','declaration-observation.py']:
            with self.subTest(name=name):
                case=self.case('tamper-'+name);verified,reader=bundle(case);sentinel=case/'sentinel';(case/name).write_text('open('+repr(str(sentinel))+',"w").write("unverified")\n')
                with self.assertRaises(ValueError):b.verify(case,reader=reader)
                self.assertFalse(sentinel.exists());self.assertFalse((case/'parent-intent.json').exists());self.assertFalse((case/'acquisition-intent.json').exists())
    def test_r2_actual_bootstrap_parent_entry_refuses_tampered_module(self):
        case=self.case('bootstrap-parent-sentinel');verified,reader=bundle(case);sentinel=case/'sentinel'
        (case/'transport.py').write_text('open('+repr(str(sentinel))+',"w").write("unverified")\n')
        verifier=b.verify;before=COUNTS.copy()
        with patch.object(b,'__file__',str(case/'bootstrap.py')),patch.object(b.sys,'argv',[str(case/'bootstrap.py'),'parent']),patch.object(b,'verify',side_effect=lambda root:verifier(root,reader=reader)),patch('subprocess.run',side_effect=AssertionError('no child allowed')):
            with self.assertRaises(ValueError):b.main()
        self.assertEqual(COUNTS,before);self.assertFalse(sentinel.exists());self.assertFalse((case/'parent-intent.json').exists());self.assertFalse((case/'acquisition-intent.json').exists())
    def test_r2_changed_disk_helper_does_not_replace_verified_snapshot(self):
        case=self.case('snapshot-binding');verified,_=bundle(case);sentinel=case/'sentinel';(case/'parser.py').write_text('open('+repr(str(sentinel))+',"w").write("unverified")\n')
        parser=verified.load('parser.py');self.assertTrue(callable(parser.inspect_offline));self.assertFalse(sentinel.exists())
    def test_r2_command_and_selection_mismatch_refused(self):
        for name in ['RUN-COMMAND.json','selection.json']:
            case=self.case('metadata-'+name);verified,reader=bundle(case)
            def changed(root,asked,cap):return b'{}' if asked==name else reader(root,asked,cap)
            with self.assertRaises(ValueError):b.verify(case,reader=changed)
            self.assertFalse((case/'parent-intent.json').exists())

    def artifact_fault(self,name,fault):
        m=self.parser(name);s=m.Store(m.P/'inspection');blob,sri=fixture();original=m.os.link;foreign=[]
        def link(src,dst,**kwargs):
            if fault=='final-race':pathlib.Path(dst).write_bytes(b'foreign-final');foreign.append(pathlib.Path(dst).stat().st_ino)
            if fault=='partial-replacement':pathlib.Path(src).unlink();pathlib.Path(src).write_bytes(b'foreign-partial');foreign.append(pathlib.Path(src).stat().st_ino)
            result=original(src,dst,**kwargs)
            if fault=='final-replacement':pathlib.Path(dst).unlink();pathlib.Path(dst).write_bytes(b'foreign-final');foreign.append(pathlib.Path(dst).stat().st_ino)
            return result
        with patch.object(m.os,'link',side_effect=link):r=m.inspect_offline(blob,sri,s)
        self.assertFalse(r['test_driver_observation']['parser_started']);self.assertEqual(r['durable_recovery']['state'],'unknown')
        return m,s,r,foreign
    def test_r3_final_target_race_exclusive(self):
        m,s,r,foreign=self.artifact_fault('final-race','final-race');p=s.path/'verified-input.tgz';self.assertEqual(p.read_bytes(),b'foreign-final');self.assertEqual(p.stat().st_ino,foreign[0])
    def test_r3_partial_replacement_preserved_not_parsed(self):
        m,s,r,foreign=self.artifact_fault('partial-race','partial-replacement');p=s.path/'.verified-input.partial';self.assertEqual(p.read_bytes(),b'foreign-partial');self.assertEqual(p.stat().st_ino,foreign[0])
    def test_r3_final_replacement_preserved_not_parsed(self):
        m,s,r,foreign=self.artifact_fault('final-replacement','final-replacement');p=s.path/'verified-input.tgz';self.assertEqual(p.read_bytes(),b'foreign-final');self.assertEqual(p.stat().st_ino,foreign[0])
    def test_r3_final_symlink_not_followed_or_replaced(self):
        m=self.parser('final-symlink');s=m.Store(m.P/'inspection');foreign=m.P/'foreign';foreign.write_bytes(b'foreign');(s.path/'verified-input.tgz').symlink_to(foreign);blob,sri=fixture();r=m.inspect_offline(blob,sri,s)
        self.assertFalse(r['test_driver_observation']['parser_started']);self.assertTrue((s.path/'verified-input.tgz').is_symlink());self.assertEqual(foreign.read_bytes(),b'foreign')
    def read_fault(self,name,kind):
        m=self.parser(name);s=m.Store(m.P/'inspection');blob,sri=fixture();original_open=m.os.open;original_read=m.os.read;original_sync=m.os.fsync;final_fds=set();served=set()
        def opened(path,flags,*args,**kwargs):
            fd=original_open(path,flags,*args,**kwargs)
            if pathlib.Path(path).name=='verified-input.tgz':final_fds.add(fd)
            else:final_fds.discard(fd)
            return fd
        def read(fd,length):
            if fd in final_fds and kind=='eof':return b''
            if fd in final_fds and kind=='wrong':
                if fd in served:return b''
                served.add(fd);return b'wrong'
            return original_read(fd,min(length,7) if kind=='short-chunks' else length)
        def sync(fd):
            if fd in final_fds and kind=='final-fsync':raise OSError('synthetic final file fsync failure')
            if stat.S_ISDIR(os.fstat(fd).st_mode) and (s.path/'verified-input.tgz').exists() and kind=='directory-fsync':raise OSError('synthetic artifact directory fsync failure')
            return original_sync(fd)
        with patch.object(m.os,'open',side_effect=opened),patch.object(m.os,'read',side_effect=read),patch.object(m.os,'fsync',side_effect=sync):r=m.inspect_offline(blob,sri,s)
        return m,s,r
    def test_r3_short_read_chunks_complete_full_hash(self):
        m,s,r=self.read_fault('short-chunks','short-chunks');self.assertTrue(m.inspection_success(r))
    def test_r3_premature_final_eof_refused(self):
        m,s,r=self.read_fault('short-eof','eof');self.assertFalse(r['test_driver_observation']['parser_started']);self.assertEqual(r['durable_recovery']['state'],'unknown')
    def test_r3_final_wrong_readback_refused(self):
        m,s,r=self.read_fault('wrong-readback','wrong');self.assertFalse(r['test_driver_observation']['parser_started'])
    def test_r3_final_file_fsync_failure_refused(self):
        m,s,r=self.read_fault('final-fsync','final-fsync');self.assertFalse(r['test_driver_observation']['parser_started']);self.assertEqual(r['durable_recovery']['state'],'unknown')
    def test_r3_final_directory_fsync_failure_refused(self):
        m,s,r=self.read_fault('directory-fsync','directory-fsync');self.assertFalse(r['test_driver_observation']['parser_started']);self.assertTrue((s.path/'verified-input.tgz').exists())

    def test_body_parser_actual_statements_exclude_comments(self):
        m,store,result=self.inspect('declaration-statements')
        self.assertTrue(m.inspection_success(result))
        data=store.read('metadata.json');decl=data['declarations'][0]
        self.assertEqual([x['name'] for x in decl['actual_declaration_observations']],['json','raw','text','urlencoded'])
        self.assertEqual([x['modules'] for x in decl['observed_import_reference_edges']],[['connect']])
        self.assertNotIn('example-only',json.dumps(data))
        self.assertFalse(data['operational_admission'])
    def test_no_express_prefix_exception_and_strict_boundaries(self):
        blob,_=fixture();original=gzip.decompress(blob)
        for name in ['prefix','header-padding','content-padding','escape','link','special','duplicate','checksum','trailer','unaligned','missing-end','directory-size','wrong-package','wrong-version']:
            with self.subTest(name=name):
                raw=bytearray(original)
                def checksum(base=0):
                    raw[base+148:base+156]=b' '*8
                    raw[base+148:base+156]=('%06o\0 '%sum(raw[base:base+512])).encode()
                if name=='prefix':raw[476]=65;checksum()
                elif name=='header-padding':raw[500]=1;checksum()
                elif name=='content-padding':
                    size=int(raw[124:136].strip(b'\0 '),8);raw[512+size]=1
                elif name=='escape':raw[:100]=b'../package.json'+b'\0'*(100-15);checksum()
                elif name=='link':raw[156]=ord('2');checksum()
                elif name=='special':raw[156]=ord('3');checksum()
                elif name=='duplicate':raw[1024:1124]=raw[:100];checksum(1024)
                elif name=='checksum':raw[150]^=1
                elif name=='trailer':raw[-1]=1
                elif name=='unaligned':raw.append(0)
                elif name=='missing-end':raw=raw[:2048]
                elif name=='directory-size':raw[156]=ord('5');checksum()
                elif name=='wrong-package':
                    begin=raw.index(b'@types/body-parser');raw[begin:begin+len(b'@types/body-parser')]=b'@types/not-parserx'
                elif name=='wrong-version':
                    begin=raw.index(b'2.2.0');raw[begin:begin+5]=b'9.9.9'
                changed=gzip.compress(bytes(raw),mtime=0);sri='sha512-'+base64.b64encode(hashlib.sha512(changed).digest()).decode()
                m,store,result=self.inspect('strict-'+name,changed,sri)
                self.assertFalse(m.inspection_success(result));self.assertTrue((store.path/'verified-input.tgz').exists())
                if name=='prefix':self.assertEqual(result['test_driver_observation']['diagnostic']['offending_absolute_byte_offset'],476)
    def test_gzip_truncation_and_concatenation_hold(self):
        blob,_=fixture()
        for name,changed in [('truncated',blob[:-1]),('concatenated',blob+gzip.compress(b'other',mtime=0))]:
            sri='sha512-'+base64.b64encode(hashlib.sha512(changed).digest()).decode()
            m,store,result=self.inspect('gzip-'+name,changed,sri)
            self.assertFalse(result['test_driver_observation']['parser_started']);self.assertFalse(m.inspection_success(result))
    def test_metadata_failure_and_mismatch_hold(self):
        m,store,result=self.inspect('metadata-fail',failures=['metadata.json'])
        self.assertFalse(m.inspection_success(result));self.assertEqual(result['durable_recovery']['state'],'unknown')
        m,store,result=self.inspect('metadata-mismatch');self.assertTrue(m.inspection_success(result))
        (store.path/'metadata.json').write_text('{}')
        self.assertEqual(m.recover(store)['state'],'unknown')
    def test_changed_runtime_pin_refuses_without_helper_execution(self):
        case=self.case('runtime-mismatch');verified,reader=bundle(case)
        def changed(root,name,cap):return b'{}' if name=='RUNTIME-PINS.json' else reader(root,name,cap)
        with self.assertRaises(ValueError):b.verify(case,reader=changed)
        self.assertFalse((case/'parent-intent.json').exists())

    def test_streamed_transport_short_reads_and_refusals(self):
        code,case,_,calls=self.pipeline('wire-short',response_kind='short');self.assertEqual(code,0);self.assertEqual(len(calls),1)
        for kind in ['overrun','declared','truncated','encoding','status','url','sri']:
            with self.subTest(kind=kind):
                code,case,_,calls=self.pipeline('wire-'+kind,response_kind=kind);self.assertEqual(code,1);self.assertEqual(len(calls),1)
                self.assertFalse((case/'actual-inspection/verified-input.tgz').exists())

if __name__=='__main__':
    with patch('socket.create_connection',side_effect=AssertionError('real network forbidden in synthetic suite')):
        selected=['test_refused_padding_retains_verified_bytes','test_fake_transport_literal_url_once','test_streamed_transport_short_reads_and_refusals','test_r1_accepted_transport_parent_success_and_no_relaunch','test_r2_tampered_helpers_refuse_before_sentinel_or_markers']
        result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(Checks(name) for name in selected))
    payload={'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'counts':COUNTS,
        'source_sha256':{n:sha((P/n).read_bytes()) for n in ['bootstrap.py','transport.py','parser.py','legacy_policy.py','run_selected.py','RUN-COMMAND.json','archive-checks.py']},
        'scope':'Synthetic files, actual candidate verified snapshot loader/Store/transport/parent; fake HTTP opener/child runner and targeted synthetic OS I/O failures; persistence itself is real filesystem code. Review/SRI fixtures exist only in memory; no approval file, real GET, IPC child or package/archive acquisition.'}
    path=REPORT/'ARCHIVE-FINAL-BINDING-TEST-RESULT.json';fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as stream:json.dump(payload,stream,indent=2);stream.flush();os.fsync(stream.fileno())
    raise SystemExit(not result.wasSuccessful())

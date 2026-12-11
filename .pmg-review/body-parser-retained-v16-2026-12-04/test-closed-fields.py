import copy,gzip,hashlib,importlib.util,json
from pathlib import Path
from unittest.mock import patch
B=Path(__file__).resolve().parent
P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v16-2026-12-04')
spec=importlib.util.spec_from_file_location('retained_loader',B/'retained-loader.py');loader=importlib.util.module_from_spec(spec);spec.loader.exec_module(loader)
m=loader.load();prefix=m.POLICY.PREFIX;observer=m.POLICY.OBSERVER
mapping=json.loads((P/'prefix-map.json').read_bytes());OUT=P/'synthetic-fields';OUT.mkdir(mode=0o700);CASES=[]
def check(name,fn):fn();CASES.append(dict(name=name,passed=True))
def checksum(value):
    value=bytearray(value);value[148:156]=b' '*8;value[148:156]=('%06o\0 '%sum(value)).encode();return bytes(value)
def header(name,size,kind,tail=True):
    value=bytearray(512);value[:len(name)]=name.encode();value[124:136]=('%011o\0'%size).encode();value[156:157]=kind;value[257:265]=b'ustar\x0000'
    if tail:value[476:500]=b'opaque-tail\0'*2
    return checksum(value)
decl=b'''/* function json(): Wrong; import x from "comment-only"; */
type Example = `
 function json(): LiteralOnly;
 import bad from "literal-only";
`;
import { NextHandleFunction } from "connect";
import { IncomingMessage } from "http";
declare namespace bodyParser {
 function json(options?: OptionsJson): NextHandleFunction;
 function raw(options?: Options): NextHandleFunction;
 function text(options?: OptionsText): NextHandleFunction;
 function urlencoded(options?: OptionsUrlencoded): NextHandleFunction;
}
'''
def fixture():
    values=[];fields=[];offset=0
    for row in mapping['headers']:
        name=row['rawName'];size=row['size'];kind=bytes.fromhex(row['typeHex'])
        if name.endswith('package.json'):body=json.dumps(dict(name='@types/body-parser',version='2.2.0',types='index.d.ts',dependencies={'@types/connect':'*','@types/node':'*'})).encode()
        elif name.endswith('.d.ts'):body=decl
        else:body=b'synthetic source-free bytes' if size else b''
        assert len(body)<=size;body+=b' '*(size-len(body));h=header(name,size,kind)
        assert offset==row['headerOffset']
        fields.append(dict(header_offset=offset,header_sha256=m.sha(h),member_name=name,type_hex=kind.hex(),size=size,magic_version_hex=h[257:265].hex(),field_offset=offset+345,field_length=155,prefix_hex=h[345:500].hex(),name_sha256=m.sha(h[:100])))
        values.append(h+body+b'\0'*((-size)%512));offset+=512+((size+511)//512)*512
    raw=b''.join(values)+b'\0'*1024;assert len(raw)==13824
    return raw,fields
RAW,FIELDS=fixture()
class Input:
    def __init__(self,raw):
        self.blob=gzip.compress(raw,mtime=0);self.reads=0
        self.contract=dict(device='synthetic-memory',inode='one-fixture',bytes=len(self.blob),sha256=m.sha(self.blob),sri=m.sri(self.blob))
    def read(self):
        self.reads+=1;return self.blob,dict(device='synthetic-memory',inode='one-fixture',bytes=len(self.blob))
def reference(raw=RAW,fields=FIELDS):
    from contextlib import ExitStack
    stack=ExitStack();stack.enter_context(patch.object(prefix,'OUTER_SHA256',m.sha(raw)));stack.enter_context(patch.object(prefix,'OUTER_BYTES',len(raw)));stack.enter_context(patch.object(prefix,'FIELDS',fields));return stack
def run(name,raw=RAW):
    source=Input(raw);store=m.Store(OUT/name);return source,store,m.inspect(source,store)
def positive():
    with reference():
        source,store,result=run('eligible-five')
        assert m.success(result) and result['observation']['exception_offsets']==[0,512,2560,4096,10240]
        assert source.reads==2 and result['observation']['operational_admission'] is False
        metadata=store.read('metadata.json')[0];observations=metadata['declarations'][0]
        assert [x['name'] for x in observations['actual_declaration_observations']]==['json','raw','text','urlencoded']
        assert [x['modules'] for x in observations['observed_import_reference_edges']]==[['connect'],['http']]
        assert 'comment-only' not in json.dumps(metadata) and 'literal-only' not in json.dumps(metadata)
        count=[];again=m.inspect(source,store,on_parser=lambda _:count.append(1));assert again['recovery']['state']=='recorded-parser-result' and not count
check('whole synthetic five-field composition/manifest/signatures/imports/receipts and no duplicate parser',positive)
def default_rejects():
    try:prefix.selected_prefix_fields(RAW);raise AssertionError('synthetic bytes accepted by production whitelist')
    except ValueError:pass
check('production reference rejects synthetic bytes without a caller digest override',default_rejects)
def mutate(base,relative,value):
    raw=bytearray(RAW);raw[base+relative]=value;raw[base:base+512]=checksum(raw[base:base+512]);return bytes(raw)
for row in FIELDS:
    base=row['header_offset']
    for label,relative,value in [('tail',476,ord('X')),('member',0,ord('X')),('type',156,ord('2')),('version',263,ord('9'))]:
        def refused(base=base,label=label,relative=relative,value=value):
            changed=mutate(base,relative,value)
            with reference(changed):
                try:prefix.selected_prefix_fields(changed);raise AssertionError('changed header identity accepted')
                except ValueError:pass
        check(label+' identity remains exact at '+str(base),refused)
for key in ['field_offset','field_length','prefix_hex','member_name','type_hex','header_sha256','size','name_sha256']:
    def bad_field(key=key):
        fields=copy.deepcopy(FIELDS);fields[0][key]='wrong' if isinstance(fields[0][key],str) else fields[0][key]+1
        with reference(fields=fields):
            try:prefix.selected_prefix_fields(RAW);raise AssertionError('wrong bound field accepted')
            except (ValueError,TypeError):pass
    check('exact bound '+key+' predicate',bad_field)
def caller_digest():
    source=Input(RAW);source.contract['outer_sha256']=prefix.OUTER_SHA256
    result=m.inspect(source,m.Store(OUT/'caller-digest'))
    assert not m.success(result) and result['observation']['outer_sha256']!=prefix.OUTER_SHA256
check('caller-provided outer digest cannot authorize field exceptions',caller_digest)
def payload_change():
    changed=bytearray(RAW);at=mapping['headers'][-1]['headerOffset']+512;changed[at:at+2]=b'{}';changed[at+2:at+mapping['headers'][-1]['size']]=b' '*(mapping['headers'][-1]['size']-2)
    # Test-only reference rebind forces prefix eligibility, so the real manifest guard is exercised.
    with reference(bytes(changed)):
        _,_,result=run('manifest-remains-strict',bytes(changed))
        assert not m.success(result) and 'manifest provenance' in result['observation']['diagnostic']['code']
check('manifest validation stays strict after all five synthetic exceptions',payload_change)
def receipt_loss():
    with reference():
        _,store,result=run('metadata-loss');assert m.success(result)
        (store.path/'metadata.json').unlink()
        assert m.recover(Input(RAW),store)['state']=='unknown'
check('missing durable metadata holds without parser repair',receipt_loss)
print(json.dumps(dict(count=len(CASES),cases=CASES,scope='Actual closed predicate and full parser/storage/recovery against generated source-free five-header synthetic bytes only. Expected reference constants are injected in memory for positive eligibility; production reference rejects those bytes. No read/decompression/parse of the retained package occurs in this suite.')))

import hashlib,json,os,types
from pathlib import Path
B=Path(__file__).absolute().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v24-2026-12-04');V=P.parent/'pmg-native-fixed-action-v23-2026-12-04';OLD=B.parent/'connect-archive-v23-2026-12-04'
sha=lambda b:hashlib.sha256(b).hexdigest()
def load(path,bindings=None):
 m=types.ModuleType(path.name);m.__file__=str(path);m.__dict__.update(bindings or {});exec(compile(path.read_bytes(),str(path),'exec'),m.__dict__);return m
budget=load(B/'stage-budget.py');pin=json.loads((V/'SEAL.json').read_bytes())['sources']['declaration-observation.py'];assert sha((OLD/'declaration-observation.py').read_bytes())==pin;base=load(OLD/'declaration-observation.py');observer=load(B/'local-message-linkage.py',{'BASE':base});rows=[]
header='import * as http from "http";\ndeclare namespace createServer {\n'
api='export type NextHandleFunction = (req: IncomingMessage, res: http.ServerResponse, next: NextFunction) => void;\n'
local='export class IncomingMessage extends http.IncomingMessage { originalUrl?: http.IncomingMessage["url"] | undefined; }\n'
make=lambda decl:header+decl+api+'}\nexport = createServer;\n'
fixtures=[('local-class',make(local),True),('local-interface',make(local.replace('class','interface')),True),('commented-local',make('/* '+local+' */'),False),('literal-local',make('const example = '+json.dumps(local)+';'),False),('wrong-scope',local+make(''),False),('wrong-module',make(local).replace('from "http"','from "other"'),False),('wrong-name',make(local.replace('class IncomingMessage','class Other')),False),('duplicate-declaration',make(local+local),False),('alias',make('export type IncomingMessage = http.IncomingMessage;\n'),False),('generic-local',make(local.replace('class IncomingMessage extends','class IncomingMessage<T> extends')),False),('indirect-base',make(local.replace('extends http.IncomingMessage','extends Alias')),False),('conditional-type',make('export type IncomingMessage = Flag extends true ? http.IncomingMessage : never;\n'),False),('multiple-base',make(local.replace('class IncomingMessage','interface IncomingMessage').replace('extends http.IncomingMessage','extends http.IncomingMessage, Other')),False),('duplicate-import',make(local).replace('import * as http from "http";','import * as http from "http"; import * as http from "http";'),False),('nested-local',make('namespace Other { '+local+' }'),False),('wrong-parameter-name',make(local).replace('(req: IncomingMessage','(req: OtherMessage'),False),('generic-request',make(local).replace('(req: IncomingMessage','(req: IncomingMessage<T>'),False),('ambiguous-export-namespace',make(local).replace('export = createServer;','declare namespace createServer { '+local+' } export = createServer;'),False)]
for name,text,expected in fixtures:
 budget.guard(16384);data=text.encode();old=base.observe(data,name,sha(data));result=observer.observe(data,name,sha(data));assert result['complete_requested_api'] is expected,(name,result)
 if expected:
  origin=result['local_request_origin_observation'];assert origin['relation']=='direct-extends-imported-http-IncomingMessage' and origin['module']=='http' and origin['container']=='createServer'
  for e in [origin['header'],origin['namespace']]+origin['bodyMembers']:assert sha(data[e['start_byte']:e['end_byte']])==e['excerpt_sha256']
  assert {x['parameter'] for x in result['actual_declaration_observations'][0]['http_type_links']}=={0,1} and old['complete_requested_api'] is False
 else:assert result['unknowns']
 rows.append(dict(name=name,inputSHA256=sha(data),expected=expected,observed=result['complete_requested_api'],unknowns=result['unknowns'],fixture=text))
try:observer.observe(b'bad','identity','0'*64)
except ValueError:rows.append(dict(name='wrong-content-identity',expectedRefusal=True))
else:raise AssertionError('identity accepted')
record=dict(passed=len(rows),cases=rows,baseSHA256=pin,observerSHA256=sha((B/'local-message-linkage.py').read_bytes()),testSourceSHA256=sha(Path(__file__).read_bytes()),noActualArchiveInterpretation=True,noHTTP=True,scope='Generated declarations only; bounded lexical observer; no TypeScript import or compiler',resources=budget.guard())
b=(json.dumps(record,sort_keys=True,indent=2)+'\n').encode();budget.guard(len(b));fd=os.open(P/'TEST-RESULTS.json',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);assert os.write(fd,b)==len(b);os.fsync(fd);assert os.pread(fd,len(b)+1,0)==b;os.close(fd);fd=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd);print(json.dumps(dict(passed=len(rows),observerSHA256=record['observerSHA256'],resources=budget.guard())))

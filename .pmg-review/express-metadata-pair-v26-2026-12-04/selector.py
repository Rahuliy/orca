"""Reproducible metadata-only eligibility; never asserts declaration compatibility."""
import base64,json,re
PACKAGES={'core':{'name':'@types/express-serve-static-core','range':'^5.0.0','major':5,'slug':'express-serve-static-core','url':'https://registry.npmjs.org/@types%2Fexpress-serve-static-core','original':'6d90cda9-817c-4ea7-88da-579b55c579fd'},'static':{'name':'@types/serve-static','range':'^2','major':2,'slug':'serve-static','url':'https://registry.npmjs.org/@types%2Fserve-static','original':'fb52c2c4-c0f9-48a0-b9e5-69269201e56c'}}
CONTEXT={'typescript':(7,0,2),'@types/node':(24,19,2),'@types/express':(5,0,6)}
class Hold(ValueError):
 def __init__(self,code):super().__init__(code);self.code=code
V=r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)'
def version(s):
 if not isinstance(s,str) or not re.fullmatch(V,s):raise Hold('VERSION_UNSUPPORTED')
 return tuple(map(int,s.split('.')))
def floor(s):
 if isinstance(s,str) and re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)',s):return version(s+'.0')
 return version(s)
def range_bounds(s):
 if s=='*':return None,None
 if not isinstance(s,str):raise Hold('RANGE_UNSUPPORTED')
 if re.fullmatch(V,s):v=version(s);return v,v
 m=re.fullmatch(r'\^([1-9][0-9]*)(?:\.(0|[1-9][0-9]*))?(?:\.(0|[1-9][0-9]*))?',s)
 if m:
  v=tuple(int(x or 0) for x in m.groups());return v,(v[0]+1,0,0)
 if s.startswith('~'):
  v=version(s[1:]);return v,(v[0],v[1]+1,0)
 m=re.fullmatch(r'>=('+V+r') <('+V+r')',s)
 if m:
  pieces=s.split();return version(pieces[0][2:]),version(pieces[1][1:])
 raise Hold('RANGE_UNSUPPORTED')
def satisfies(v,s):
 low,high=range_bounds(s)
 if low is None:return True
 return v==low if low==high else low<=v<high

def no_duplicates(pairs):
 result={}
 for key,value in pairs:
  if key in result:raise Hold('DUPLICATE_JSON_KEY')
  result[key]=value
 return result

def select(body,key,required_range=None):
 if key not in PACKAGES:raise Hold('PACKAGE_UNSELECTED')
 p=PACKAGES[key]
 if required_range is not None and required_range!=p['range']:raise Hold('SELECTION_RANGE_CHANGED')
 try:doc=json.loads(body.decode('utf-8','strict'),object_pairs_hook=no_duplicates)
 except Hold:raise
 except (UnicodeError,ValueError):raise Hold('JSON_ENCODING_OR_SCHEMA')
 if not isinstance(doc,dict) or doc.get('name')!=p['name'] or not isinstance(doc.get('versions'),dict):raise Hold('PACKAGE_IDENTITY')
 if len(doc['versions'])>4096:raise Hold('VERSION_COUNT_CAP')
 stable=[]
 for label,row in doc['versions'].items():
  if not isinstance(label,str):raise Hold('VERSION_KEY_UNSUPPORTED')
  if not re.fullmatch(V,label):
   if re.fullmatch(V+r'(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?',label):continue
   raise Hold('VERSION_KEY_UNSUPPORTED')
  v=version(label)
  if not satisfies(v,p['range']):continue
  if not isinstance(row,dict) or row.get('name')!=p['name'] or row.get('version')!=label:raise Hold('VERSION_IDENTITY')
  deprecated=row.get('deprecated')
  if deprecated is not None and not isinstance(deprecated,str):raise Hold('DEPRECATION_SCHEMA')
  if deprecated:continue
  stable.append((v,label,row))
 if not stable:raise Hold('NO_QUALIFIED_STABLE_IN_RANGE')
 for v,label,row in sorted(stable):
  claims=[row[k] for k in ['minimumTypeScriptVersion','typeScriptVersion'] if row.get(k) is not None]
  if not claims:raise Hold('COMPILER_FLOOR_MISSING')
  minimum=max(floor(x) for x in claims)
  if minimum>CONTEXT['typescript']:continue
  entries=[row[k] for k in ['types','typings'] if row.get(k) is not None]
  if not entries or any(x!='index.d.ts' for x in entries):raise Hold('DECLARATION_ENTRY_AMBIGUOUS')
  for branch in ['typesVersions','exports','engines']:
   if row.get(branch) not in (None,{}):raise Hold('UNQUALIFIED_'+branch.upper())
  deps=row.get('dependencies',{});peers=row.get('peerDependencies',{});peer_meta=row.get('peerDependenciesMeta',{})
  if not isinstance(deps,dict) or not isinstance(peers,dict) or not isinstance(peer_meta,dict):raise Hold('DEPENDENCY_SCHEMA')
  for group in [deps,peers]:
   for name,range_ in group.items():
    if not isinstance(name,str) or not name:raise Hold('DEPENDENCY_SCHEMA')
    range_bounds(range_)
    if name in CONTEXT and not satisfies(CONTEXT[name],range_):raise Hold('PINNED_CONTEXT_CONFLICT')
  for name,meta in peer_meta.items():
   if name not in peers or not isinstance(meta,dict) or set(meta)-{'optional'} or ('optional' in meta and not isinstance(meta['optional'],bool)):raise Hold('PEER_META_SCHEMA')
  for name in peers:
   if name not in CONTEXT:raise Hold('PEER_CONTEXT_MISSING')
  dist=row.get('dist',{});url='https://registry.npmjs.org/@types/'+p['slug']+'/-/'+p['slug']+'-'+label+'.tgz'
  if not isinstance(dist,dict) or dist.get('tarball')!=url:raise Hold('PUBLISHER_URL')
  sri=dist.get('integrity')
  if not isinstance(sri,str) or not sri.startswith('sha512-'):raise Hold('PUBLISHER_SRI')
  try:digest=base64.b64decode(sri[7:],validate=True)
  except ValueError:raise Hold('PUBLISHER_SRI')
  if len(digest)!=64 or base64.b64encode(digest).decode()!=sri[7:]:raise Hold('PUBLISHER_SRI')
  result={k:row.get(k) for k in ['name','version','types','typings','dependencies','peerDependencies','peerDependenciesMeta','typeScriptVersion','minimumTypeScriptVersion','typesVersions','exports','engines']}
  result.update(dist={k:dist.get(k) for k in ['tarball','integrity','shasum','fileCount','unpackedSize']},range=p['range'],policy='Minimum canonical numeric nondeprecated stable in observed major range with qualified metadata floor/entry/constraints; first unsupported or insufficient in-range candidate holds, never latest/dist-tags or guessed lower bound',compilerContext='typescript7.0.2 native; branch/library semantics unqualified',nodeTypesContext='24.19.2',publisherVersionTime=doc.get('time',{}).get(label) if isinstance(doc.get('time'),dict) else None,compatibilityQualified=False,archiveRequested=False,remaining='Authenticated declaration/manifest/import/API/peer/branch and native compiler closure still required')
  if len(json.dumps(result).encode())>4096:raise Hold('CANDIDATE_PROJECTION_CAP')
  return result
 raise Hold('NO_COMPILER_FLOOR_ELIGIBLE_CANDIDATE')

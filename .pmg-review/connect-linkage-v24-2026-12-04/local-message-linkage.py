"""Specific direct local IncomingMessage extends imported http origin observation."""
if 'BASE' not in globals():raise ValueError('verified base observer required')
import hashlib,json,re
sha=lambda b:hashlib.sha256(b).hexdigest()
def observe(content,name,expected_sha):
 result=BASE.observe(content,name,expected_sha)
 source=content.decode('utf-8','strict');tree=BASE.scopes(BASE.tokenize(source));container=None;selected=[];unknown=[]
 observations=result['actual_declaration_observations']
 local_apis=[x for x in observations if re.search(r'\(\s*\w+\s*:\s*IncomingMessage\s*,',BASE.words(BASE.tokenize(x['statement'])))]
 if not local_apis:return result
 containers={x['container'] for x in local_apis}
 if len(containers)!=1:unknown.append('Local request type has ambiguous export container')
 else:container=next(iter(containers))
 def excerpt(ts):
  start,end=ts[0][2],ts[-1][3];raw=source[start:end]
  if len(raw.encode())>1024:raise ValueError('local declaration excerpt cap')
  return dict(line=source.count('\n',0,start)+1,start_byte=len(source[:start].encode()),end_byte=len(source[:end].encode()),statement=raw,excerpt_sha256=sha(raw.encode()))
 namespaces=[(ts,children) for kind,ts,children in tree if kind=='block' and BASE.words(ts)=='declare namespace '+str(container)]
 if len(namespaces)!=1:unknown.append('Exact single ambient export namespace required for local request type')
 else:selected=namespaces[0][1]
 candidates=[(kind,ts,children) for kind,ts,children in selected if re.match(r'(?:(?:export|declare) )*(?:class|interface|type) IncomingMessage\b',BASE.words(ts))]
 if len(candidates)!=1:unknown.append('Exactly one direct local IncomingMessage declaration required; merging is unsupported')
 modules={}
 for edge in result['observed_import_reference_edges']:
  ts=BASE.tokenize(edge['statement']);text=BASE.words(ts)
  match=re.fullmatch(r'import \* as ([A-Za-z_$][\w$]*) from LITERAL ;',text) or re.fullmatch(r'import ([A-Za-z_$][\w$]*) = require \( LITERAL \) ;',text)
  if match and len(edge['modules'])==1:modules.setdefault(match.group(1),[]).append(edge['modules'][0])
 local=None
 if len(candidates)==1:
  kind,ts,children=candidates[0];text=BASE.words(ts)
  match=re.fullmatch(r'export (class|interface) IncomingMessage extends ([A-Za-z_$][\w$]*) \. IncomingMessage',text)
  if kind!='block' or not match:unknown.append('Only a direct exported non-generic class/interface with one qualified http IncomingMessage base is supported')
  elif len(modules.get(match.group(2),[]))!=1 or modules[match.group(2)][0] not in ('http','node:http'):unknown.append('Local base has no unique actual http namespace import')
  else:
   local=dict(name='IncomingMessage',container=container,kind=match.group(1),relation='direct-extends-imported-http-IncomingMessage',module=modules[match.group(2)][0],importAlias=match.group(2),baseExport='IncomingMessage',header=excerpt(ts),bodyMembers=[excerpt(h) for k,h,c in children[:8] if h],namespace=excerpt(namespaces[0][0]),scope='lexical direct declaration/base relationship only; body behavior, assignability and type resolution unqualified')
 if not unknown and local:
  for row in local_apis:
   row['http_type_links']=[x for x in row['http_type_links'] if x['parameter']!=0]+[dict(parameter=0,module=local['module'],export='IncomingMessage',local='IncomingMessage',via=container+'.IncomingMessage',relation=local['relation'])]
   row['http_type_links'].sort(key=lambda x:x['parameter']);row['http_parameter_linkage_observed']={x['parameter'] for x in row['http_type_links']}=={0,1}
  if all(x['http_parameter_linkage_observed'] for x in observations):result['unknowns']=[x for x in result['unknowns'] if x!='Exact first two http parameter type identities unresolved']
 result['local_request_origin_observation']=local
 result['unknowns'].extend(unknown);result['complete_requested_api']=bool(observations) and not result['unknowns'] and all(x['http_parameter_linkage_observed'] for x in observations)
 result['scope']+='; one exact direct local exported IncomingMessage class/interface extends qualified imported http.IncomingMessage; no type/alias/inheritance-chain expansion'
 if len(json.dumps(result).encode())>12288:raise ValueError('local linkage projection cap')
 return result

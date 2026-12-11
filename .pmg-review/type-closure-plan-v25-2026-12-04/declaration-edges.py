"""Bounded lexical declared edges; no TypeScript imports or resolver execution."""
import re
IDENTIFIER=re.compile(r'[A-Za-z_$][\w$]*')

def scan(source):
 if len(source.encode())>4194304:raise ValueError('DECLARATION_BYTE_CAP')
 tokens=[];references=[];i=0
 while i<len(source):
  if source[i].isspace():i+=1;continue
  start=i
  if source.startswith('//',i):
   end=source.find('\n',i);end=len(source) if end<0 else end;text=source[i:end]
   if text.startswith('///'):
    match=re.fullmatch(r'///\s*<reference\s+(path|types|lib)\s*=\s*([\'"])([^\'"]+)\2\s*/>\s*',text)
    if match:references.append(dict(kind='reference-'+match.group(1),specifier=match.group(3),start=start,line=source.count('\n',0,start)+1))
    elif re.fullmatch(r'///\s*<reference\s+no-default-lib=[\'\"]true[\'\"]\s*/>\s*',text):references.append(dict(kind='reference-policy',specifier='no-default-lib=true',start=start,line=source.count('\n',0,start)+1))
    elif '<reference' in text:references.append(dict(kind='unsupported-reference',specifier=text[:256],start=start,line=source.count('\n',0,start)+1))
   i=end;continue
  if source.startswith('/*',i):
   end=source.find('*/',i+2)
   if end<0:raise ValueError('UNTERMINATED_COMMENT')
   i=end+2;continue
  if source[i] in '\'"`':
   quote=source[i];i+=1;escaped=False
   while i<len(source):
    if source[i]=='\\':escaped=True;i+=2;continue
    if source[i]==quote:i+=1;break
    i+=1
   else:raise ValueError('UNTERMINATED_LITERAL')
   tokens.append(('template' if quote=='`' else 'literal',source[start+1:i-1],start,escaped));continue
  m=IDENTIFIER.match(source,i)
  if m:i+=len(m.group());tokens.append(('id',m.group(),start,False))
  else:i+=1;tokens.append(('punct',source[start:i],start,False))
  if len(tokens)>300000:raise ValueError('DECLARATION_TOKEN_CAP')
 edges=list(references);modules=[]
 def emit(kind,token):
  edges.append(dict(kind=kind,specifier=token[1],start=token[2],line=source.count('\n',0,token[2])+1,escaped=token[3]))
 for at,t in enumerate(tokens):
  if t[0]!='id':continue
  v=t[1]
  if v=='module' and at>0 and tokens[at-1][1]=='declare' and at+1<len(tokens) and tokens[at+1][0]=='literal':modules.append(tokens[at+1][1]);continue
  if v in ('import','require') and at+2<len(tokens) and tokens[at+1][1]=='(':
   if tokens[at+2][0]=='literal':emit('import-type' if v=='import' else 'import-equals-or-require',tokens[at+2])
   else:edges.append(dict(kind='unsupported-dynamic-specifier',specifier=None,start=t[2],line=source.count('\n',0,t[2])+1))
  elif v=='import' and at+1<len(tokens) and tokens[at+1][0]=='literal':emit('side-effect-import',tokens[at+1])
  elif v in ('import','export'):
   for j in range(at+1,min(len(tokens),at+180)):
    if tokens[j][1]==';':break
    if tokens[j][0]=='id' and tokens[j][1]=='from' and j+1<len(tokens) and tokens[j+1][0]=='literal':emit('import-from' if v=='import' else 'export-from',tokens[j+1]);break
    # Avoid wandering into a later declaration after an export modifier.
    if v=='export' and tokens[j][0]=='id' and tokens[j][1] in ('class','interface','function','type','namespace','const','let','var','default'):break
 unique={}
 for edge in edges:unique[(edge['kind'],edge['specifier'],edge['start'])]=edge
 return dict(edges=list(unique.values()),ambientModules=sorted(set(modules)),scope='Literal lexical reference/import/export candidates; conditional import types retained; comments/literals excluded; not compiler resolution or semantic reachability')

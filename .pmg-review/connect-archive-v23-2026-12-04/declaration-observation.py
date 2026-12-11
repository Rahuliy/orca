"""Bounded lexical declaration linkage; never evaluates TypeScript."""
import hashlib,re
API=('json','raw','text','urlencoded')
def sha(value):return hashlib.sha256(value).hexdigest()
def tokenize(source):
    tokens=[];i=0
    while i<len(source):
        if source[i].isspace():i+=1;continue
        if source.startswith('//',i):
            end=source.find('\n',i);i=len(source) if end<0 else end;continue
        if source.startswith('/*',i):
            end=source.find('*/',i+2)
            if end<0:raise ValueError('unterminated declaration comment')
            i=end+2;continue
        start=i
        if source[i] in '\"\'`':
            quote=source[i];i+=1
            while i<len(source):
                if source[i]=='\\':i+=2;continue
                if source[i]==quote:i+=1;break
                i+=1
            else:raise ValueError('unterminated declaration literal')
            tokens.append(('literal',source[start:i],start,i));continue
        match=re.match(r'[A-Za-z_$][\w$]*',source[i:])
        if match:i+=len(match.group());tokens.append(('id',source[start:i],start,i));continue
        i+=1;tokens.append(('punct',source[start:i],start,i))
        if len(tokens)>16384:raise ValueError('declaration token cap')
    return tokens

def scopes(tokens):
    def walk(index,depth):
        if depth>12:raise ValueError('declaration nesting cap')
        nodes=[];header=[];paren=bracket=0
        while index<len(tokens):
            t=tokens[index];v=t[1];index+=1
            if v=='}' and paren==bracket==0:
                if header:nodes.append(('statement',header,[]))
                return nodes,index
            if v=='{' and paren==bracket==0:
                children,index=walk(index,depth+1);nodes.append(('block',header,children));header=[];continue
            header.append(t)
            if t[0]=='literal':continue
            paren+=int(v=='(')-int(v==')');bracket+=int(v=='[')-int(v==']')
            if paren<0 or bracket<0:raise ValueError('unbalanced declaration')
            if v==';' and paren==bracket==0:nodes.append(('statement',header,[]));header=[]
        if depth:raise ValueError('unterminated declaration scope')
        if header:nodes.append(('statement',header,[]))
        return nodes,index
    return walk(0,0)[0]
def words(tokens):return ' '.join(t[1] if t[0]!='literal' else 'LITERAL' for t in tokens)
def observe(content,name,expected_sha):
    if len(content)>16384 or sha(content)!=expected_sha:raise ValueError('declaration identity/cap')
    source=content.decode('utf-8','strict');tokens=tokenize(source);tree=scopes(tokens)
    def excerpt(ts):
        start,end=ts[0][2],ts[-1][3];raw=source[start:end]
        if len(raw.encode())>2048:raise ValueError('excerpt cap')
        return dict(line=source.count('\n',0,start)+1,start_byte=len(source[:start].encode()),end_byte=len(source[:end].encode()),statement=raw,excerpt_sha256=sha(raw.encode()))
    imports=[];http_names={};http_modules={};exports=[];namespaces={};variables={};interfaces={};functions={};direct=[];unknown=[]
    # Only direct top-level import tokens identify the module supplying each type.
    depth=0;i=0
    while i<len(tokens):
        t=tokens[i]
        if depth==0 and t[0]=='id' and t[1]=='import':
            end=i
            while end<len(tokens) and tokens[end][1]!=';':end+=1
            if end==len(tokens):raise ValueError('unterminated import')
            ts=tokens[i:end+1];values=[x[1] for x in ts];modules=[]
            for j,v in enumerate(values):
                if v=='from' and j+1<len(ts) and ts[j+1][0]=='literal':modules.append(values[j+1][1:-1])
                if v=='require' and j+2<len(ts) and values[j+1]=='(' and ts[j+2][0]=='literal':modules.append(values[j+2][1:-1])
            if len(modules)==1:
                module=modules[0];imports.append(dict(modules=modules,**excerpt(ts)))
                if module in ('http','node:http'):
                    match=re.fullmatch(r'import \* as ([A-Za-z_$][\w$]*) from LITERAL ;',words(ts)) or re.fullmatch(r'import ([A-Za-z_$][\w$]*) = require \( LITERAL \) ;',words(ts))
                    if match:http_modules.setdefault(match.group(1),[]).append(module)
                    if len(values)>3 and values[1]=='{' and '}' in values:
                        stop=values.index('}');j=2
                        while j<stop:
                            original=values[j];local=original;j+=1
                            if j<stop and values[j]=='as':local=values[j+1];j+=2
                            if original in ('IncomingMessage','ServerResponse'):http_names.setdefault(local,[]).append((module,original))
                            if j<stop and values[j]!=',':break
                            j+=1
            i=end+1;continue
        if t[0]!='literal':depth+=int(t[1]=='{')-int(t[1]=='}')
        i+=1
    for kind,ts,children in tree:
        text=words(ts)
        match=re.fullmatch(r'export = ([A-Za-z_$][\w$]*) ;',text)
        if match:exports.append((match.group(1),ts))
        match=re.fullmatch(r'(?:declare )?namespace ([A-Za-z_$][\w$]*)',text)
        if kind=='block' and match:namespaces.setdefault(match.group(1),[]).append((ts,children))
        match=re.match(r'(?:declare )?function ([A-Za-z_$][\w$]*) \(',text)
        if kind=='statement' and match:functions.setdefault(match.group(1),[]).append(ts)
        match=re.fullmatch(r'(?:declare )?(?:const|var|let) ([A-Za-z_$][\w$]*) : ([A-Za-z_$][\w$]*) ;',text)
        if match:variables.setdefault(match.group(1),[]).append((match.group(2),ts))
        match=re.fullmatch(r'(?:export )?(?:declare )?interface ([A-Za-z_$][\w$]*)',text)
        if kind=='block' and match:interfaces.setdefault(match.group(1),[]).append((ts,children))
        if re.match(r'export (?:declare )?(?:type|interface|function) NextHandleFunction\b',text):direct.append((kind,ts,children))
    selected=[];linkage=[];container=None
    if len(exports)==1:
        target,ts=exports[0];linkage.append(excerpt(ts))
        if len(namespaces.get(target,[]))==1:
            head,selected=namespaces[target][0];linkage.append(excerpt(head));container=target
            # A merged function is provenance, not a prerequisite for namespace type visibility.
            linkage.extend(excerpt(x) for x in functions.get(target,[])[:4])
        elif len(variables.get(target,[]))==1:
            interface,ts=variables[target][0];linkage.append(excerpt(ts))
            if len(interfaces.get(interface,[]))==1:
                head,selected=interfaces[interface][0];linkage.append(excerpt(head));container=interface
            else:unknown.append('Exported variable interface is unresolved or ambiguous')
        else:unknown.append('Export assignment has no supported direct namespace/interface linkage')
    elif not exports and direct:selected=direct;container='direct named export'
    else:unknown.append('Exactly one export assignment or direct named export required')
    candidates=[]
    for kind,ts,children in selected:
        text=words(ts)
        if re.match(r'(?:(?:export|declare|readonly) )*(?:(?:type|interface|function) )?NextHandleFunction\b',text):candidates.append((kind,ts,children))
    observations=[]
    for kind,ts,children in candidates:
        text=words(ts);forms=[]
        if kind=='statement' and (re.match(r'(?:export )?type NextHandleFunction = \(',text) or re.match(r'(?:export )?(?:declare )?function NextHandleFunction \(',text) or re.match(r'(?:readonly )?NextHandleFunction : \(',text)):forms=[ts]
        elif kind=='block' and re.fullmatch(r'(?:export )?interface NextHandleFunction',text):
            forms=[h for k,h,c in children if k=='statement' and not c and h and h[0][1]=='(']
        else:unknown.append('NextHandleFunction has an unsupported declaration shape');continue
        for form in forms:
            values=[x[1] for x in form]
            if '(' not in values or not values or values[-1]!=';':unknown.append('Unsupported callable termination');continue
            begin=values.index('(');depth=0;finish=None
            for j in range(begin,len(values)):
                depth+=int(values[j]=='(')-int(values[j]==')')
                if depth==0:finish=j;break
            if finish is None:unknown.append('Unsupported callable parameters');continue
            params=[];current=[];nested=0
            for v in values[begin+1:finish]:
                if v==',' and nested==0:params.append(current);current=[];continue
                current.append(v);nested+=int(v in ('(','[','<'))-int(v in (')',']','>'))
            if current:params.append(current)
            links=[]
            for index,expected in [(0,'IncomingMessage'),(1,'ServerResponse')]:
                if index>=len(params):continue
                p=params[index]
                if len(p)<3 or p[1]!=':' or not re.fullmatch(r'[A-Za-z_$][\w$]*',p[0]):continue
                type_tokens=p[2:];resolved=None
                if len(type_tokens)==3 and type_tokens[1]=='.' and len(http_modules.get(type_tokens[0],[]))==1 and type_tokens[2]==expected:resolved=dict(module=http_modules[type_tokens[0]][0],export=expected,local=''.join(type_tokens))
                if len(type_tokens)==1 and len(http_names.get(type_tokens[0],[]))==1 and http_names[type_tokens[0]][0][1]==expected:resolved=dict(module=http_names[type_tokens[0]][0][0],export=expected,local=type_tokens[0])
                if resolved:links.append(dict(parameter=index,**resolved))
            observations.append(dict(name='NextHandleFunction',container=container,form='interface-call' if kind=='block' else ('type-callable' if 'type' in values[:begin] else 'function-or-callable-property'),http_type_links=links,http_parameter_linkage_observed=len(links)==2,**excerpt(form)))
    if not observations:unknown.append('Requested exported callable not observed; unsupported shape is not API absence')
    if len(candidates)!=1:unknown.append('Exactly one direct selected NextHandleFunction declaration required')
    if any(not x['http_parameter_linkage_observed'] for x in observations):unknown.append('Exact first two http parameter type identities unresolved')
    result=dict(name=name,bytes=len(content),sha256=expected_sha,actual_declaration_observations=observations,export_linkage=linkage,observed_import_reference_edges=imports,complete_requested_api=bool(observations) and not unknown,unknowns=unknown,scope='Bounded lexical direct export-assignment/namespace/interface or named export linkage only; exact imported http first/second parameter identities; no alias expansion, inheritance, generic/conditional types, AST, compiler or compatibility claim')
    import json
    if len(json.dumps(result).encode())>8192:raise ValueError('declaration projection cap')
    return result

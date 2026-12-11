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
    if len(content)>16384 or sha(content)!=expected_sha:raise ValueError('declaration content identity/cap')
    source=content.decode('utf-8','strict');tokens=tokenize(source);tree=scopes(tokens)
    def excerpt(ts):
        if not ts:return None
        start,end=ts[0][2],ts[-1][3];raw=source[start:end]
        if len(raw.encode())>2048:raise ValueError('signature excerpt ceiling')
        return dict(line=source.count('\n',0,start)+1,start_byte=len(source[:start].encode()),end_byte=len(source[:end].encode()),statement=raw,excerpt_sha256=sha(raw.encode()))
    imports=[];exports=[];variables={};namespaces={};interfaces={};standalone=[];unknown=[];linkage=[]
    depth=0;i=0
    while i<len(tokens):
        token=tokens[i]
        if depth==0 and token[0]=='id' and token[1]=='import':
            end=i
            while end<len(tokens) and tokens[end][1]!=';':end+=1
            if end==len(tokens):raise ValueError('unterminated import observation')
            ts=tokens[i:end+1];modules=[]
            for at,item in enumerate(ts):
                if item[1]=='from' and at+1<len(ts) and ts[at+1][0]=='literal':modules.append(ts[at+1][1][1:-1])
                if item[1]=='require' and at+2<len(ts) and ts[at+1][1]=='(' and ts[at+2][0]=='literal':modules.append(ts[at+2][1][1:-1])
            if modules:imports.append(dict(**excerpt(ts),modules=modules))
            i=end+1;continue
        if token[0]!='literal':depth+=int(token[1]=='{')-int(token[1]=='}')
        i+=1
    for kind,ts,children in tree:
        text=words(ts)
        match=re.fullmatch(r'export = ([A-Za-z_$][\w$]*) ;',text)
        if match:exports.append((match.group(1),ts))
        match=re.fullmatch(r'(?:declare )?(?:const|let|var) ([A-Za-z_$][\w$]*) : ([A-Za-z_$][\w$]*(?: \. [A-Za-z_$][\w$]*)?) ;',text)
        if match:variables.setdefault(match.group(1),[]).append((match.group(2).replace(' ',''),ts))
        match=re.fullmatch(r'(?:declare )?namespace ([A-Za-z_$][\w$]*)',text)
        if kind=='block' and match:namespaces.setdefault(match.group(1),[]).append((ts,children))
        match=re.fullmatch(r'(?:export )?(?:declare )?interface ([A-Za-z_$][\w$]*)',text)
        if kind=='block' and match:interfaces.setdefault(match.group(1),[]).append((ts,children))
        if kind=='statement' and re.match(r'export (?:declare )?function (json|raw|text|urlencoded) \(',text):standalone.append(ts)
    selected=[];container=None
    if len(exports)==1:
        target,export_tokens=exports[0];linkage.append(excerpt(export_tokens));bindings=variables.get(target,[])
        if len(bindings)==1:
            qualified,ts=bindings[0];linkage.append(excerpt(ts));parts=qualified.split('.')
            candidates=[]
            if len(parts)==1:candidates=interfaces.get(parts[0],[])
            elif parts[0] in namespaces:
                for ns_header,nodes in namespaces[parts[0]]:
                    for k,h,c in nodes:
                        if k=='block' and re.fullmatch(r'(?:export )?interface '+re.escape(parts[1]),words(h)):candidates.append((h,c))
            if len(candidates)==1:
                header,selected=candidates[0];linkage.append(excerpt(header));container=qualified
            else:unknown.append('Exported variable interface missing, inherited, generic or ambiguous')
        elif not bindings and len(namespaces.get(target,[]))==1:
            header,selected=namespaces[target][0];linkage.append(excerpt(header));container=target
        else:unknown.append('Exported assignment binding missing, unsupported or ambiguous')
    elif not exports and standalone:selected=[('statement',ts,[]) for ts in standalone];container='direct named exports'
    else:unknown.append('Exactly one exported assignment or direct named functions required')
    observations=[]
    for kind,ts,children in selected:
        text=words(ts)
        match=re.match(r'(?:(?:export|declare|readonly) )*(?:function )?(json|raw|text|urlencoded)(?: \?)? (?=\(|:)',text)
        if not match:continue
        if kind!='statement' or children:unknown.append('Selected API member has unsupported body/object shape');continue
        name_api=match.group(1)
        # These supported declaration forms end in semicolon and have no nested block.
        method=re.match(r'(?:(?:export|declare|readonly) )*(?:function )?'+name_api+r'(?: \?)? \(',text)
        property_call=re.match(r'(?:readonly )?'+name_api+r'(?: \?)? : \(',text) and '= >' in text
        if not text.endswith(' ;') or not (method or property_call):unknown.append('Unsupported selected API signature '+name_api);continue
        observations.append(dict(name=name_api,container=container,form='callable-property' if property_call else 'method-or-function',**excerpt(ts)))
    found={x['name'] for x in observations}
    unsupported=[key for key in API if key not in found]
    if unsupported:unknown.append('Requested signatures unresolved: '+','.join(unsupported))
    result=dict(name=name,bytes=len(content),sha256=expected_sha,actual_declaration_observations=observations,export_linkage=linkage,observed_import_reference_edges=imports,complete_requested_api=not unknown and found==set(API),unknowns=unknown,scope='Lexical explicit export-assignment/variable/interface or namespace/direct-export linkage only; no inheritance, aliases, generics, conditional types, TypeScript AST or semantic compatibility; unresolved shapes are unknown, never API absence')
    import json
    if len(json.dumps(result).encode())>12288:raise ValueError('declaration projection cap')
    return result

import re
def code_without_comments(value):
    result=list(value);state='code';quote=None;i=0
    while i<len(value):
        current=value[i];following=value[i:i+2]
        if state=='block':
            if following=='*/':result[i:i+2]=[' ',' '];state='code';i+=2;continue
            if current!='\n':result[i]=' '
        elif state=='line':
            if current=='\n':state='code'
            else:result[i]=' '
        elif state=='quote':
            if current=='\\':i+=2;continue
            if current==quote:state='code'
        elif following in ('/*','//'):
            state='block' if following=='/*' else 'line';result[i:i+2]=[' ',' '];i+=2;continue
        elif current in ('"',"'",'`'):state='quote';quote=current
        i+=1
    if state=='block':raise ValueError('unterminated declaration block comment')
    return ''.join(result)
def observe(content,name,sha):
    source=content.decode('utf-8','strict');code=code_without_comments(source)
    statements=[];edges=[]
    for match in re.finditer(r'^\s*(?:(?:export|declare)\s+)*function\s+(json|raw|text|urlencoded)\s*\([^;]{0,2048};',code,re.M):
        statement=match.group().strip()
        if len(statement.encode())>2048:raise ValueError('signature observation ceiling')
        statements.append(dict(name=match.group(1),line=code.count('\n',0,match.start()+len(match.group())-len(match.group().lstrip()))+1,statement=statement,scope='comment-stripped anchored declaration; not TypeScript AST/semantics'))
    for match in re.finditer(r'^\s*import\s+[^;]{0,2048};',code,re.M):
        statement=match.group().strip()
        modules=re.findall(r'''(?:\bfrom\s+|\brequire\s*\(\s*)["']([^"']+)["']''',statement)
        if modules:edges.append(dict(line=code.count('\n',0,match.start()+len(match.group())-len(match.group().lstrip()))+1,statement=statement,modules=modules))
    return dict(name=name,bytes=len(content),sha256=sha,actual_declaration_observations=statements,observed_import_reference_edges=edges,scope='Comments and examples excluded from these anchored observations; other TypeScript syntax/reference resolution not proven')

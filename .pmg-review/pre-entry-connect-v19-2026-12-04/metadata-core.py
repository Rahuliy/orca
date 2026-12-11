"""One selected official JSON response; no package body, code import or transitive request."""
import base64,hashlib,json,os,re,signal,ssl,time,urllib.error,urllib.parse,urllib.request
from pathlib import Path
URL='https://registry.npmjs.org/@types%2Fconnect'
NAME='@types/connect'
CAP=262144
CA=Path('/private/etc/ssl/cert.pem')
HEADERS={'Accept':'application/json','Accept-Encoding':'identity','User-Agent':'Gordon-PMG-connect-metadata'}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):raise ValueError('redirect refused: '+str(code))
def no_duplicates(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('duplicate JSON key')
        result[key]=value
    return result
def version(value):
    if not isinstance(value,str) or not re.fullmatch(r'\d+\.\d+(?:\.\d+)?',value):raise ValueError('unqualified version claim')
    return tuple(int(v) for v in (value.split('.')+['0'])[:3])
def candidate(doc):
    if not isinstance(doc,dict) or doc.get('name')!=NAME or not isinstance(doc.get('versions'),dict):raise ValueError('package metadata identity/schema mismatch')
    versions=doc['versions']
    if len(versions)>4096:raise ValueError('version count ceiling')
    # Minimum numeric stable metadata-qualified entry; no dist-tag/latest selection.
    eligible=[]
    for key,row in versions.items():
        if not re.fullmatch(r'\d+\.\d+\.\d+',key) or not isinstance(row,dict) or row.get('deprecated'):continue
        minimum=row.get('minimumTypeScriptVersion',row.get('typeScriptVersion'))
        try:
            if minimum is None or version(minimum)>(7,0,2):continue
        except ValueError:continue
        if row.get('name')!=NAME or row.get('version')!=key or row.get('types',row.get('typings'))!='index.d.ts':continue
        if not isinstance(row.get('dependencies'),dict) or not isinstance(row['dependencies'].get('@types/node'),str):continue
        dist=row.get('dist')
        if not isinstance(dist,dict) or not isinstance(dist.get('integrity'),str) or not dist['integrity'].startswith('sha512-'):continue
        eligible.append(key)
    if not eligible:raise ValueError('no metadata-qualified stable connect candidate')
    selected=min(eligible,key=version);row=versions[selected]
    if not isinstance(row,dict) or row.get('name')!=NAME or row.get('version')!=selected or row.get('deprecated'):raise ValueError('candidate identity/deprecation/schema mismatch')
    if row.get('types',row.get('typings'))!='index.d.ts':raise ValueError('candidate declaration entry not established')
    for key in ('dependencies','peerDependencies','typesVersions'):
        if key in row and not isinstance(row[key],dict):raise ValueError('malformed '+key)
    minimum=row.get('minimumTypeScriptVersion',row.get('typeScriptVersion'))
    if minimum is None or version(minimum)>(7,0,2):raise ValueError('candidate compiler floor unqualified')
    dist=row.get('dist');assert isinstance(dist,dict),'missing dist identity'
    tarball=dist.get('tarball');integrity=dist.get('integrity')
    expected='https://registry.npmjs.org/@types/connect/-/connect-'+selected+'.tgz'
    if tarball!=expected or not isinstance(integrity,str) or not integrity.startswith('sha512-'):raise ValueError('publisher tarball/SRI identity mismatch')
    if len(base64.b64decode(integrity[7:],validate=True))!=64:raise ValueError('publisher SHA512 length')
    projection={key:row.get(key) for key in ('name','version','types','typings','dependencies','peerDependencies','peerDependenciesMeta','typeScriptVersion','minimumTypeScriptVersion','typesVersions','engines','exports')}
    projection['dist']={key:dist.get(key) for key in ('tarball','integrity','shasum','fileCount','unpackedSize')}
    projection.update(
        policy='minimum numeric stable metadata-qualified connect declaration with index.d.ts, explicit Node-types dependency and stated TS floor <=7.0.2; no dist-tag/latest, no claim of NextHandleFunction compatibility',
        publisherVersionTime=doc.get('time',{}).get(selected) if isinstance(doc.get('time'),dict) else None,
        unproved=['NextHandleFunction export and its IncomingMessage/ServerResponse signature' ,'archive bytes/SRI verification and admission','dependency/peer/type-version branch closure','actual TypeScript7/Node24/Express5 compatibility; no resolver/compiler'],
        compatibilityQualified=False,archiveRequested=False)
    if len(json.dumps(projection).encode())>4096:raise ValueError('candidate projection ceiling')
    return projection

def consume(response,expected_url=URL):
    measured=dict(status=response.status,finalURL=response.url,observedBytes=0,observedSHA256=None,cap=CAP)
    try:
        if response.status!=200 or response.url!=expected_url:raise ValueError('HTTP status/URL mismatch')
        if response.headers.get('Content-Encoding','identity').lower()!='identity':raise ValueError('content encoding refused')
        content_type=response.headers.get('Content-Type','').split(';')[0].strip().lower()
        if content_type!='application/json':raise ValueError('JSON content type required')
        length=response.headers.get('Content-Length');measured['declaredLength']=length
        if length is not None and (not length.isdecimal() or int(length)>CAP):raise ValueError('declared response ceiling/schema')
        parts=[];count=0;digest=hashlib.sha256()
        while True:
            value=response.read(min(8192,CAP+1-count))
            if not value:break
            count+=len(value);digest.update(value)
            measured.update(observedBytes=count,observedSHA256=digest.hexdigest())
            if count>CAP:raise ValueError('observed response ceiling; body not retained')
            parts.append(value)
        body=b''.join(parts)
        measured.update(observedBytes=count,observedSHA256=digest.hexdigest())
        if length is not None and count!=int(length):raise ValueError('truncated HTTP body')
        doc=json.loads(body,object_pairs_hook=no_duplicates)
        selected=candidate(doc)
        return measured,body,selected
    except Exception as error:
        error.measured=measured
        raise

def request(store,opener,clock=time.monotonic):
    if store.consumed:return dict(state='unknown',relaunchAllowed=False,reason='original attempt consumed')
    store.consumed=True;start=clock();result=dict(state='unknown',url=URL,method='GET',requests=0,relaunchAllowed=False,
        sourceSHA256=store.source_sha,selectionSHA256=store.selection_sha)
    try:
        store.begin(result)
        request=urllib.request.Request(URL,method='GET',headers=HEADERS)
        result['requests']=1
        with opener.open(request,timeout=10) as response:
            measured,body,selected=consume(response)
        result.update(measured=measured,candidate=selected)
        store.response(body)
        result['state']='publisher-metadata-candidate-only'
    except Exception as error:
        result.update(state='HOLD',error=dict(name=type(error).__name__,message=str(error)[:512]),measured=getattr(error,'measured',result.get('measured')))
        if isinstance(error,urllib.error.HTTPError):result['httpStatus']=error.code
    result['elapsedSeconds']=round(clock()-start,6)
    try:
        store.finish(result)
        if store.failed:result['state']='unknown'
    except Exception as error:result.update(state='unknown',persistenceError=type(error).__name__)
    return result

def actual_opener():
    context=ssl.create_default_context(cafile=str(CA))
    if not context.check_hostname or context.verify_mode!=ssl.CERT_REQUIRED:raise ValueError('TLS verification required')
    return urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=context))

def run_actual(store):
    if URL!='https://registry.npmjs.org/@types%2Fconnect' or CAP!=262144:raise ValueError('literal selection mismatch')
    parsed=urllib.parse.urlsplit(URL)
    if (parsed.scheme,parsed.hostname,parsed.path,parsed.query,parsed.fragment,parsed.username,parsed.port)!=('https','registry.npmjs.org','/@types%2Fconnect','','',None,None):raise ValueError('registry authority/path mismatch')
    def expired(sig,frame):raise TimeoutError('15-second total metadata deadline')
    signal.signal(signal.SIGALRM,expired);signal.setitimer(signal.ITIMER_REAL,15)
    try:return request(store,actual_opener())
    finally:signal.setitimer(signal.ITIMER_REAL,0)

"""Selected one-read candidate. Independent review required before acquisition intent."""
import datetime,hashlib,importlib.util,json,os,pathlib,signal,ssl,time,urllib.request,uuid
P=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('reviewed_express_parser',P/'parser.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
SELECTION_SHA='8ba038dce34273bb5c2d173a6a3b671fb5036c417d9c7fa5ffebbb8f6730daa2'
SOURCES=('transport.py','parser.py','legacy_policy.py')

def save(name,value):
    allowed={'acquisition-intent.json','acquisition-terminal.json'}
    if name not in allowed:raise ValueError('unselected transport receipt')
    data=(json.dumps(value,sort_keys=True,indent=2)+'\n').encode()
    if len(data)>8192:raise ValueError('transport receipt cap')
    m.budget(len(data));fd=os.open(P/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    fd=os.open(P,os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)

def approved():
    selection=(P/'selection.json').read_bytes()
    if hashlib.sha256(selection).hexdigest()!=SELECTION_SHA:raise ValueError('selection changed')
    path=P/'independent-review.json'
    if path.is_symlink() or not path.is_file() or path.stat().st_size>8192:
        raise ValueError('independent review unavailable')
    review=json.loads(path.read_text())
    if review.get('decision')!='approved-one-express-diagnostic-read' or review.get('selection_sha256')!=SELECTION_SHA:
        raise ValueError('independent review not accepted')
    expected={n:hashlib.sha256((P/n).read_bytes()).hexdigest() for n in SOURCES}
    if review.get('source_sha256')!=expected:raise ValueError('review does not match exact source')
    return json.loads(selection)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):raise ValueError('redirect refused: '+str(code))

def deadline(sig,frame):raise TimeoutError('15-second total network deadline')

def main():
    selected=approved();attempt=str(uuid.uuid4());url=selected['url'];sri=selected['sri'];started=time.monotonic()
    if selected['compressed_cap']!=32768 or selected['outer_stream_cap']!=65536:
        raise ValueError('selected cap mismatch')
    receipt={'attempt_id':attempt,'url':url,'method':'GET','selected_sri':sri,'state':'unknown',
             'request_count':1,'retry_allowed':False,'redirects':False,'proxy':False,'credentials':False,
             'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'pid':os.getpid(),
             'network_deadline_seconds':15,'parent_deadline_seconds':20,'initial_budget':m.budget(8192),
             'source_sha256':{n:hashlib.sha256((P/n).read_bytes()).hexdigest() for n in SOURCES}}
    save('acquisition-intent.json',receipt)
    try:
        ca=pathlib.Path('/private/etc/ssl/cert.pem');context=ssl.create_default_context(cafile=str(ca))
        if not context.check_hostname or context.verify_mode!=ssl.CERT_REQUIRED:raise ValueError('TLS verification disabled')
        receipt['ca_sha256']=hashlib.sha256(ca.read_bytes()).hexdigest()
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=context))
        req=urllib.request.Request(url,method='GET',headers={'Accept':'application/octet-stream','Accept-Encoding':'identity','User-Agent':'Gordon-PMG-qualified-diagnostic-read'})
        signal.signal(signal.SIGALRM,deadline);signal.setitimer(signal.ITIMER_REAL,15)
        with opener.open(req,timeout=10) as response:
            receipt.update(status=response.status,final_url=response.url)
            if response.status!=200 or response.url!=url:raise ValueError('unexpected response status/URL')
            if response.headers.get('Content-Encoding','identity').lower()!='identity':raise ValueError('unexpected content encoding')
            length=response.headers.get('Content-Length')
            if length is not None and (not length.isdecimal() or int(length)>32768):raise ValueError('declared length ceiling')
            blob=response.read(32769);receipt['observed_compressed_bytes']=len(blob)
            if len(blob)>32768:raise ValueError('compressed ceiling')
            if length is not None and len(blob)!=int(length):raise ValueError('truncated response')
        signal.setitimer(signal.ITIMER_REAL,0)
        store=m.Store(P/'actual-inspection')
        result=m.inspect_offline(blob,sri,store,acquisition_attempt_id=attempt)
        receipt['inspection']=result;receipt['state']='accepted-diagnostic' if result['test_driver_observation']['state']=='accepted-by-unchanged-policy' else 'HOLD'
    except Exception as error:
        receipt.update(state='HOLD',error_type=type(error).__name__,error=str(error)[:512])
    finally:
        signal.setitimer(signal.ITIMER_REAL,0);receipt['elapsed_seconds']=round(time.monotonic()-started,4)
        receipt['final_budget']=m.budget(8192);save('acquisition-terminal.json',receipt)
    print(json.dumps(receipt,indent=2))
    return 0 if receipt['state']=='accepted-diagnostic' else 1

if __name__=='__main__':raise SystemExit(main())

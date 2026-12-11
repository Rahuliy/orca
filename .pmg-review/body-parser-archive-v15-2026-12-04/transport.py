"""Exact verified transport snapshot; only the reviewed parent releases this entry."""
if 'BOUND' not in globals() or 'm' not in globals(): raise ValueError('verified bootstrap required')
import datetime,hashlib,json,os,pathlib,signal,ssl,time,urllib.error,urllib.request,uuid
P=BOUND.root
SOURCES=('transport.py','parser.py','legacy_policy.py','stage-budget.py','declaration-observation.py','directory-publication.py','receipt-recorder.py','capture.py')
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

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):raise ValueError('redirect refused: '+str(code))

def deadline(sig,frame):raise TimeoutError('15-second total network deadline')

def main():
    selected=BOUND.selection;attempt=str(uuid.uuid4());url=selected['url'];sri=selected['sri'];started=time.monotonic()
    if url!='https://registry.npmjs.org/@types/body-parser/-/body-parser-2.2.0.tgz':raise ValueError('literal package selection mismatch')
    if selected['compressed_cap']!=32768 or selected['outer_stream_cap']!=65536:
        raise ValueError('selected cap mismatch')
    receipt={'attempt_id':attempt,'url':url,'method':'GET','selected_sri':sri,'state':'unknown',
             'request_count':1,'retry_allowed':False,'redirects':False,'proxy':False,'credentials':False,
             'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'pid':os.getpid(),
             'network_deadline_seconds':15,'parent_deadline_seconds':20,'initial_budget':m.budget(8192),
             'source_sha256':{n:hashlib.sha256(BOUND.snapshots[n]).hexdigest() for n in SOURCES},
             'binding':BOUND.binding,'parent_attempt_id':BOUND.parent_attempt_id}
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
            chunks=[];count=0;measured=hashlib.sha256()
            while True:
                chunk=response.read(min(4096,32769-count))
                if not chunk:break
                count+=len(chunk);measured.update(chunk)
                receipt.update(observed_compressed_bytes=count,observed_compressed_sha256=measured.hexdigest())
                if count>32768:raise ValueError('compressed ceiling')
                chunks.append(chunk)
            blob=b''.join(chunks)
            receipt.update(observed_compressed_bytes=count,observed_compressed_sha256=measured.hexdigest())
            if length is not None and len(blob)!=int(length):raise ValueError('truncated response')
        signal.setitimer(signal.ITIMER_REAL,0)
        store=m.Store(P/'actual-inspection')
        result=m.inspect_offline(blob,sri,store,acquisition_attempt_id=attempt)
        receipt['inspection']=result;receipt['state']='accepted-diagnostic' if m.inspection_success(result) else 'HOLD'
    except Exception as error:
        receipt.update(state='HOLD',error_type=type(error).__name__,error=str(error)[:512])
        if isinstance(error,urllib.error.HTTPError):receipt['status']=error.code
    finally:
        signal.setitimer(signal.ITIMER_REAL,0);receipt['elapsed_seconds']=round(time.monotonic()-started,4)
        receipt['final_budget']=m.budget(8192);save('acquisition-terminal.json',receipt)
    print(json.dumps(receipt,indent=2))
    return 0 if receipt['state']=='accepted-diagnostic' else 1

def acquisition_success(expected_parent):
    try:
        # Read receipts only; never repeat transport or decompression to repair uncertainty.
        def read_row(name):
            fd=os.open(P/name,os.O_RDONLY|os.O_NOFOLLOW)
            try:
                if not m.stat.S_ISREG(os.fstat(fd).st_mode):raise ValueError('receipt not regular')
                return json.loads(m.read_bounded(fd,8192))
            finally:os.close(fd)
        row=read_row('acquisition-terminal.json');intent=read_row('acquisition-intent.json')
        if (row.get('state')!='accepted-diagnostic' or row.get('binding')!=BOUND.binding
            or row.get('parent_attempt_id')!=expected_parent or not m.inspection_success(row.get('inspection'))):return False
        source_hashes={name:hashlib.sha256(BOUND.snapshots[name]).hexdigest() for name in SOURCES}
        for record in (row,intent):
            if (record.get('attempt_id')!=row.get('attempt_id') or record.get('parent_attempt_id')!=expected_parent
                or record.get('binding')!=BOUND.binding or record.get('selected_sri')!=BOUND.selection['sri']
                or record.get('url')!=BOUND.selection['url'] or record.get('source_sha256')!=source_hashes):return False
        store=m.Store.existing(P/'actual-inspection')
        parser_intent=store.read('intent.json')
        if parser_intent.get('acquisition_attempt_id')!=row['attempt_id']:return False
        recovered=m.recover(store)
        original=row['inspection']['durable_recovery']
        return recovered==original and recovered['state']=='recorded-parser-result'
    except (OSError,ValueError,KeyError,TypeError):return False

if __name__=='__main__':raise ValueError('use verified bootstrap entry')

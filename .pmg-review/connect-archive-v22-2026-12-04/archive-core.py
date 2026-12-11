"""One verified archive response; no direct entry or retry."""
if 'BOUND' not in globals() or 'parser' not in globals():raise ValueError('verified loader required')
import base64,hashlib,hmac,json,signal,ssl,time,urllib.error,urllib.request
URL='https://registry.npmjs.org/@types/connect/-/connect-3.4.33.tgz'
SRI='sha512-2+FrkXY4zllzTNfJth7jOqEHC+enpLeGslEhpnTAkg21GkRrWV4SsAtqchtT4YS9/nODBU2/ZfsBY2X4J/dX7A=='
class Refusal(ValueError):pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):raise Refusal('REDIRECT_REFUSED')
def deadline(*args):raise TimeoutError('NETWORK_DEADLINE')
def execute(root,fixture=False):
 receipt=dict(state='unknown',relaunch_allowed=False,original_invocation=BOUND.original,url=URL,request_count=0,parser_started=False)
 BOUND.save('acquisition-intent.json',dict(receipt,state='unknown',sri=SRI,fixture_only=fixture,binding=BOUND.binding))
 old_handler=signal.getsignal(signal.SIGALRM);started=time.monotonic()
 try:
  if fixture:
   # Only a private literal loader location can reach this branch; it has no real opener.
   spec=BOUND.fixture_response();blob=base64.b64decode(spec['body'],validate=True)
   class Response:
    status=spec.get('status',200);url=spec.get('url',URL);headers=spec.get('headers',{})
    def __init__(self):self.position=0
    def read(self,n):part=blob[self.position:self.position+n];self.position+=len(part);return part
    def __enter__(self):return self
    def __exit__(self,*args):return False
   class Opener:
    def open(self,request,timeout):return Response()
   opener=Opener();sri=spec['sri']
  else:
   context=ssl.create_default_context(cafile='/private/etc/ssl/cert.pem')
   if not context.check_hostname or context.verify_mode!=ssl.CERT_REQUIRED:raise Refusal('TLS_REQUIRED')
   opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=context));sri=SRI
  request=urllib.request.Request(URL,method='GET',headers={'Accept':'application/octet-stream','Accept-Encoding':'identity','User-Agent':'Gordon-PMG-qualified-diagnostic-read'})
  signal.signal(signal.SIGALRM,deadline);signal.setitimer(signal.ITIMER_REAL,15);receipt['request_count']=1
  with opener.open(request,timeout=10) as response:
   receipt.update(status=response.status,final_url=response.url)
   if response.status!=200 or response.url!=URL:raise Refusal('RESPONSE_IDENTITY')
   if response.headers.get('Content-Encoding','identity').lower()!='identity':raise Refusal('CONTENT_ENCODING')
   length=response.headers.get('Content-Length')
   if length is not None and (not length.isdecimal() or int(length)>32768):raise Refusal('DECLARED_LENGTH_CAP')
   chunks=[];count=0;h=hashlib.sha256()
   while True:
    part=response.read(min(4096,32769-count))
    if not part:break
    count+=len(part);h.update(part);receipt.update(compressed_bytes=count,compressed_sha256=h.hexdigest())
    if count>32768:raise Refusal('COMPRESSED_CAP')
    chunks.append(part)
   body=b''.join(chunks)
   if length is not None and int(length)!=count:raise Refusal('SHORT_RESPONSE')
  actual='sha512-'+base64.b64encode(hashlib.sha512(body).digest()).decode()
  if not hmac.compare_digest(actual,sri):raise Refusal('SRI_BEFORE_RETENTION')
  signal.setitimer(signal.ITIMER_REAL,0)
  store=parser.Store(root/'actual-inspection')
  result=parser.inspect_offline(body,sri,store,acquisition_attempt_id=BOUND.original)
  receipt.update(inspection=result,parser_started=result['test_driver_observation']['parser_started'],state='accepted-diagnostic' if parser.inspection_success(result) else 'HOLD')
 except Exception as error:
  receipt.update(state='HOLD',error_type=type(error).__name__,code=str(error) if isinstance(error,Refusal) else 'TRANSPORT_OR_EVIDENCE_HOLD')
  if isinstance(error,urllib.error.HTTPError):receipt['status']=error.code
 finally:
  signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,old_handler);receipt['elapsed_seconds']=round(time.monotonic()-started,6)
  # A terminal failure propagates to the loader; it cannot turn parser visibility into success.
  BOUND.save('acquisition-terminal.json',receipt)
 return receipt

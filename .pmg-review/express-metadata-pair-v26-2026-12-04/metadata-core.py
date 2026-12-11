"""Two fixed public metadata selections; no archive or transitive request."""
if 'BOUND' not in globals() or 'SELECTOR' not in globals():raise ValueError('verified loader required')
import hashlib,json,signal,ssl,time,urllib.request,urllib.error,urllib.parse
CAP=262144
class Refusal(ValueError):
 def __init__(self,code):super().__init__(code);self.code=code
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):raise Refusal('REDIRECT_REFUSED')
def consume(response,url):
 measured=dict(status=response.status,finalURL=response.url,observedBytes=0,observedSHA256=None,cap=CAP)
 try:
  if response.status!=200 or response.url!=url:raise Refusal('HTTP_IDENTITY')
  if response.headers.get('Content-Encoding','identity').lower()!='identity':raise Refusal('CONTENT_ENCODING')
  if response.headers.get('Content-Type','').split(';')[0].strip().lower()!='application/json':raise Refusal('JSON_CONTENT_TYPE')
  length=response.headers.get('Content-Length');measured['declaredLength']=length
  if length is not None and (not length.isdecimal() or int(length)>CAP):raise Refusal('DECLARED_RESPONSE_CAP')
  parts=[];count=0;h=hashlib.sha256()
  while True:
   piece=response.read(min(8192,CAP+1-count))
   if not piece:break
   count+=len(piece);h.update(piece);measured.update(observedBytes=count,observedSHA256=h.hexdigest())
   if count>CAP:raise Refusal('OBSERVED_RESPONSE_CAP')
   parts.append(piece)
  body=b''.join(parts)
  if length is not None and len(body)!=int(length):raise Refusal('TRUNCATED_RESPONSE')
  return measured,body
 except Exception as error:error.measured=measured;raise

def request(key,store,opener,clock=time.monotonic):
 if store.consumed:return dict(state='unknown',relaunchAllowed=False,code='ORIGINAL_CONSUMED')
 store.consumed=True;p=SELECTOR.PACKAGES[key];started=clock();result=dict(state='unknown',originalInvocation=p['original'],package=p['name'],url=p['url'],method='GET',requests=0,relaunchAllowed=False)
 try:
  store.begin(result)
  req=urllib.request.Request(p['url'],method='GET',headers={'Accept':'application/json','Accept-Encoding':'identity','User-Agent':'Gordon-PMG-fixed-metadata'})
  result['requests']=1
  with opener.open(req,timeout=10) as response:measured,body=consume(response,p['url'])
  result['measured']=measured
  # Origin/status/cap verified bytes are retained once before candidate selection; no SRI of metadata is claimed.
  store.response(body);result['candidate']=SELECTOR.select(body,key,p['range']);result['state']='publisher-metadata-candidate-only'
 except Exception as error:
  result.update(state='unknown' if store.failed else 'HOLD',code=getattr(error,'code','METADATA_OR_EVIDENCE_HOLD'),errorType=type(error).__name__,measured=getattr(error,'measured',result.get('measured')))
  if isinstance(error,urllib.error.HTTPError):result['httpStatus']=error.code
 result['elapsedSeconds']=round(clock()-started,6)
 try:
  store.finish(result)
  if store.failed:result.update(state='unknown',persistence='unconfirmed')
 except Exception as error:result.update(state='unknown',persistence='unconfirmed',persistenceErrorType=type(error).__name__)
 return result

def run(key,store,fixture=False):
 p=SELECTOR.PACKAGES[key];url=urllib.parse.urlsplit(p['url'])
 if (url.scheme,url.hostname,url.path,url.query,url.fragment,url.username,url.port)!=('https','registry.npmjs.org','/@types%2F'+p['slug'],'','',None,None):raise Refusal('REGISTRY_SELECTION')
 if fixture:opener=BOUND.fixture_opener(key)
 else:
  context=ssl.create_default_context(cafile='/private/etc/ssl/cert.pem')
  if not context.check_hostname or context.verify_mode!=ssl.CERT_REQUIRED:raise Refusal('TLS_REQUIRED')
  opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=context))
 old=signal.getsignal(signal.SIGALRM)
 def expired(*args):raise TimeoutError('FIXED_METADATA_DEADLINE')
 signal.signal(signal.SIGALRM,expired);signal.setitimer(signal.ITIMER_REAL,15)
 try:return request(key,store,opener)
 finally:signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,old)

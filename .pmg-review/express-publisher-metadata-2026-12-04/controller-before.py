"""One selected public JSON read. No package body, imports or dependency fetches."""
import datetime, hashlib, json, os, pathlib, signal, ssl, time
import urllib.error, urllib.request

P = pathlib.Path(__file__).resolve().parent
W = P.parents[1]
B = pathlib.Path('/Users/rahuliyer/.orca/bots/gordon/reviews')
URL = 'https://registry.npmjs.org/@types%2fexpress/5.0.6'
CAP = 65536
STAGE_CAP = 131072
FLOOR = 5375135956
TOTAL_CAP = 67108864
CA = pathlib.Path('/private/etc/ssl/cert.pem')
ROOTS = [B / n for n in (
    'pmg-native-fixed-action-2026-12-04',
    'pmg-native-fixed-action-correction-2026-12-04',
    'pmg-native-fixed-action-v3-2026-12-04',
    'pmg-native-fixed-action-v4-2026-12-04',
    'pmg-native-fixed-action-v5-2026-12-04',
    'pmg-native-fixed-action-v6-2026-12-04',
) if (B / n).exists()] + [W / '.pmg-review']

def budget(extra):
    sizes = [x.stat().st_size for root in ROOTS for x in root.rglob('*')
             if x.is_file() and not x.is_symlink()]
    own = sum(x.stat().st_size for x in P.iterdir() if x.is_file())
    st = os.statvfs(P)
    result = {'free_bytes': st.f_bavail * st.f_frsize, 'cumulative_bytes': sum(sizes),
              'largest_bytes': max(sizes, default=0), 'own_bytes': own, 'prospective_bytes': extra,
              'launch_threshold': FLOOR, 'cumulative_cap': TOTAL_CAP, 'own_cap': STAGE_CAP}
    if result['free_bytes'] < FLOOR or sum(sizes) + extra > TOTAL_CAP or own + extra > STAGE_CAP or max(sizes, default=0) > 8388608:
        raise RuntimeError('capacity/output guard: ' + json.dumps(result, sort_keys=True))
    return result

def save(name, value):
    data = value if isinstance(value, bytes) else (json.dumps(value, indent=2) + '\n').encode()
    budget(len(data))
    fd = os.open(P / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data); stream.flush(); os.fsync(stream.fileno())
    finally:
        pass
    directory = os.open(P, os.O_RDONLY)
    try: os.fsync(directory)
    finally: os.close(directory)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError('redirect refused: ' + str(code))

def expired(signum, frame):
    raise TimeoutError('15-second total network deadline')

started = time.monotonic()
receipt = {'url': URL, 'method': 'GET', 'attempts': 1, 'response_cap': CAP,
           'redirects': False, 'retries': False, 'credentials': False, 'proxy': False,
           'alternate_registry': False, 'network_deadline_seconds': 15,
           'parent_process_deadline_seconds': 20, 'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
           'pid': os.getpid(), 'controller_sha256': hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
           'ca_path': str(CA), 'ca_sha256': hashlib.sha256(CA.read_bytes()).hexdigest()}
save('attempt.json', {**receipt, 'state': 'intent; unknown until receipt', 'initial_budget': budget(STAGE_CAP)})
try:
    context = ssl.create_default_context(cafile=str(CA))
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect(), urllib.request.HTTPSHandler(context=context))
    req = urllib.request.Request(URL, method='GET', headers={
        'Accept': 'application/json', 'Accept-Encoding': 'identity', 'User-Agent': 'Gordon-PMG-public-metadata-review'})
    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, 15)
    with opener.open(req, timeout=10) as response:
        receipt.update(status=response.status, final_url=response.url)
        if response.status != 200 or response.url != URL:
            raise ValueError('unexpected HTTP status or URL')
        if response.headers.get('Content-Encoding', 'identity').lower() != 'identity':
            raise ValueError('unexpected content encoding')
        length = response.headers.get('Content-Length')
        if length is not None and (not length.isdecimal() or int(length) > CAP):
            raise ValueError('declared response length exceeds ceiling or is malformed')
        body = response.read(CAP + 1)
        receipt['observed_body_bytes'] = len(body)
        if len(body) > CAP:
            raise ValueError('response exceeded ceiling; body not persisted')
        if length is not None and len(body) != int(length):
            raise ValueError('truncated HTTP body')
        doc = json.loads(body)
        if not isinstance(doc, dict) or doc.get('name') != '@types/express' or doc.get('version') != '5.0.6':
            raise ValueError('package name/version/schema mismatch')
        for name in ('dependencies', 'peerDependencies', 'peerDependenciesMeta', 'typesVersions'):
            if name in doc and not isinstance(doc[name], dict):
                raise ValueError('malformed ' + name)
        if not isinstance(doc.get('dist'), dict) or not isinstance(doc['dist'].get('integrity'), str) or not isinstance(doc['dist'].get('tarball'), str):
            raise ValueError('missing publisher distribution identity')
        signal.setitimer(signal.ITIMER_REAL, 0)
        save('response.json', body)
        projection = {name: doc.get(name) for name in (
            'name', 'version', 'types', 'typings', 'exports', 'dependencies', 'peerDependencies',
            'peerDependenciesMeta', 'typeScriptVersion', 'minimumTypeScriptVersion', 'typesVersions', 'engines', 'dist')}
        save('projection.json', projection)
        receipt.update(state='verified-publisher-metadata-only', response_bytes=len(body),
                       response_sha256=hashlib.sha256(body).hexdigest(), exact_name_version=True,
                       dependency_closure_qualified=False, lock_resolved_version=False)
except Exception as error:
    receipt.update(state='HOLD', error_type=type(error).__name__, error=str(error)[:1024])
    if isinstance(error, urllib.error.HTTPError): receipt['status'] = error.code
finally:
    signal.setitimer(signal.ITIMER_REAL, 0)
    receipt['elapsed_seconds'] = round(time.monotonic() - started, 4)
    receipt['final_budget'] = budget(8192)
    save('receipt.json', receipt)
print(json.dumps(receipt, indent=2))
raise SystemExit(0 if receipt['state'] == 'verified-publisher-metadata-only' else 1)

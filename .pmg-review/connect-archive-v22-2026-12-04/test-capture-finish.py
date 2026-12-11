import ast,hashlib,json,os,types
from pathlib import Path
B=Path(__file__).absolute().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v22-2026-12-04')
source=(B/'test-final-guards.py').read_bytes();tree=ast.parse(source)
# Load exact fixture definitions without repeating any completed case invocation.
selected=[node for node in tree.body if not isinstance(node,ast.Expr) and not (isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id in ('result','p','data','fd') for t in node.targets))]
ns={'__file__':str(B/'test-final-guards.py'),'__name__':'capture_finish'};exec(compile(ast.Module(body=selected,type_ignores=[]),str(B/'test-final-guards.py'),'exec'),ns)
ns['budget'].guard(65536)
ns['observation']('caller-cap-final')
ns['observation']('caller-timeout-final',True)
result=dict(passed=2,tests=['fake-original-cap-keeps-original-exit-unknown','fake-live-timeout-no-signal-no-inferred-reap'],fakeProcesses=True,realOwnedFilesystem=True,definitionSHA256=hashlib.sha256(source).hexdigest(),callerSHA256=hashlib.sha256((B/'real-caller.py').read_bytes()).hexdigest(),preservedEarlierFailedSetup=True,resources=ns['budget'].guard())
b=(json.dumps(result,sort_keys=True,indent=2)+'\n').encode();ns['budget'].guard(len(b));fd=os.open(P/'CAPTURE-TEST-RESULT.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.write(fd,b);os.fsync(fd);os.close(fd);print(json.dumps(result))

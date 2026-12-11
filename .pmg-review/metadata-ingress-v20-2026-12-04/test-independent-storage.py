import types,json,hashlib
from pathlib import Path
P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v20-2026-12-04');B=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action/.pmg-review/metadata-ingress-v20-2026-12-04')
# Reuse the exact original caller/capture functions; execute no top-level old test run.
source=(B/'test-cli.py').read_text();prefix=source[:source.index('for case in [')];begin=prefix.index('root=P/');end=prefix.index('results=[]');prefix=prefix[:begin]+"root=P/'synthetic-cli';fixture=root/'entry/ingress.py'\n"+prefix[end:]
m=types.ModuleType('original_cli_fixture');m.__dict__['__file__']=str(B/'test-cli.py');exec(compile(prefix,str(B/'test-cli.py'),'exec'),m.__dict__)
cases=[]
for case in ['zero','short','fsync','readback','slot','terminal','prejournal']:
 p=m.prepare(case);receipt,result=m.launch(case,p);assert receipt['exit']==1 and result['state']=='unknown' and not (p/'fake-request.json').exists()
 if case=='short':assert result['step']=='A20-authority' and (p/'ingress.intent.json').stat().st_size>0 and m.status(p)['rejectingStep']=='A20-authority'
 elif case=='terminal':assert result['step']=='C10-config-schema' and result.get('evidence')=='unknown; durable intent never rearms'
 else:assert result['step']=='J00-journal' and result['evidence']=='pre-journal unknown; no persistence promised'
 cases.append(dict(case=case,passed=True,exit=receipt['exit'],step=result['step'],error=result['error']['code']))
# Original caller restart on a completed refusal may not rearm from visible status.
p=P/'synthetic-cli/cases/authority';before=(p/'ingress.status.bin').read_bytes();receipt,result=m.launch('authority',p);assert result['step']=='J00-journal' and (p/'ingress.status.bin').read_bytes()==before and not (p/'fake-request.json').exists();cases.append(dict(case='original-refusal-restart',passed=True,exit=receipt['exit'],step=result['step']))
assert not (P/'ingress.intent.json').exists() and not (P/'metadata-actual').exists() and not (B/'execution-selection.json').exists()
print(json.dumps(dict(passed=True,count=len(cases),cases=cases,sourceSHA256=hashlib.sha256((B/'ingress.py').read_bytes()).hexdigest(),wholeCliSource=hashlib.sha256((B/'test-cli.py').read_bytes()).hexdigest(),blockedCoverage=['normal success/fake-HTTP','store refusal','cwd rejection','crash at admission','fixture production escape after environment'],reason='Real SDK child exact environment mismatch observed; no normalization or later dependent retry. Every case above completes before that blocker.',scope='Same whole byte-identical private CLI and direct original Popen capture, real owned I/O fixtures, no production entry or real HTTP.')))

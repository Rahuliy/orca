"""Only the last argv/interpreter delta; source/metadata checks, no native main."""
import ast,hashlib,json,os,types
from pathlib import Path
B=Path(__file__).absolute().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v30-2026-12-04');sha=lambda data:hashlib.sha256(data).hexdigest();old=(P/'fixed-caller.before-runtime-guard.py').read_text();new=(B/'fixed-caller.py').read_text();prior=json.loads((P/'STATIC-CHECKS.json').read_bytes());assert sha(old.encode())==prior['sourceHashes']['fixed-caller.py']
expected=old.replace('import ast,hashlib,json,os,re,stat,subprocess,time,types','import ast,hashlib,json,os,re,stat,subprocess,sys,time,types').replace(" try:\n  raw=read(B/'CONFIG.json',32768)"," try:\n  if sys.argv!=[str(B/'fixed-caller.py')]:raise ValueError('CALLER_LITERAL_ARGV')\n  raw=read(B/'CONFIG.json',32768)").replace("  phase='R00-inputs';snapshot(c['sdk']);snapshot(c['sandbox']);snapshot(c['profile']);command_raw=read(B/'COMMAND.json',8192)","  phase='R00-inputs'\n  if Path(sys.executable).resolve(strict=True)!=Path(c['sdk']['realPath']):raise ValueError('CALLER_INTERPRETER_PATH')\n  snapshot(c['sdk']);snapshot(c['sandbox']);snapshot(c['profile']);command_raw=read(B/'COMMAND.json',8192)")
assert new==expected;tree=ast.parse(new);compile(new,str(B/'fixed-caller.py'),'exec');config=json.loads((B/'CONFIG.json').read_bytes());constant=next(node.value.value for node in tree.body if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='CONFIG_SHA256' for target in node.targets));assert constant==sha((B/'CONFIG.json').read_bytes())
main=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=='main');guards=[]
for node in ast.walk(main):
 if isinstance(node,ast.If) and any(isinstance(item,ast.Constant) and item.value in ['CALLER_LITERAL_ARGV','CALLER_INTERPRETER_PATH'] for statement in node.body for item in ast.walk(statement)):guards.append(node)
assert len(guards)==2
for guard in guards:
 if any(isinstance(item,ast.Constant) and item.value=='CALLER_LITERAL_ARGV' for statement in guard.body for item in ast.walk(statement)):
  namespace={'sys':types.SimpleNamespace(argv=[str(B/'fixed-caller.py')]),'B':B};exec(compile(ast.Module(body=[guard],type_ignores=[]),'<source-argv-guard>','exec'),namespace)
  namespace['sys'].argv.append('unselected')
 else:
  namespace={'sys':types.SimpleNamespace(executable=config['sdk']['path']),'Path':Path,'c':config};exec(compile(ast.Module(body=[guard],type_ignores=[]),'<source-runtime-guard>','exec'),namespace)
  namespace['sys'].executable='/usr/bin/false'
 try:exec(compile(ast.Module(body=[guard],type_ignores=[]),'<source-guard-refusal>','exec'),namespace)
 except ValueError:pass
 else:raise AssertionError('wrong binding admitted')
for name,digest in prior['sourceHashes'].items():
 if name!='fixed-caller.py':assert sha((B/name).read_bytes())==digest
result=dict(passed=3,cases=['exact-argv-and-interpreter-only-source-delta','both-source-guards-positive-and-refusal-without-running-main','config-literal-and-unchanged-earlier-static-evidence'],scope='Pure AST conditions and public metadata only, no SDK process/probe or native command',oldCallerSHA256=sha(old.encode()),callerSHA256=sha(new.encode()),testSHA256=sha(Path(__file__).read_bytes()))
m=types.ModuleType('budget');exec(compile((B/'stage-budget.py').read_bytes(),str(B/'stage-budget.py'),'exec'),m.__dict__);data=json.dumps(result,sort_keys=True,separators=(',',':')).encode()+b'\n';m.guard(len(data));fd=os.open(P/'FINAL-BINDING-CHECKS.json',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
try:assert os.write(fd,data)==len(data);os.fsync(fd);assert os.pread(fd,len(data)+1,0)==data
finally:os.close(fd)
fd=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd);print(json.dumps(dict(passed=3,resources=m.guard())))

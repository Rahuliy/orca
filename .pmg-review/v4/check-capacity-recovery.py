import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('pmg_v4_controller', '.pmg-review/v4/controller.py')
controller = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controller)
observations = []
for label, fault, terminal_failure in [
    ('recovery-healthy', None, False),
    ('recovery-capacity-before-spawn', 'after-intent', False),
    ('recovery-capacity-after-owned', 'after-ownership', False),
    ('recovery-final-enospc', None, True)
]:
    controller.SYNTHETIC_CAPACITY_LOST = False
    controller.SYNTHETIC_FINAL_ENOSPC = terminal_failure
    result = controller.run_case(label, 'normal', capacity_fault=fault)
    # The test driver can persist observations using real healthy capacity; this is not a controller terminal receipt.
    controller.SYNTHETIC_CAPACITY_LOST = False
    controller.SYNTHETIC_FINAL_ENOSPC = False
    case = controller.ROOT / ('control-' + label)
    recovered = controller.inspect_case(case)
    expected = 'observed-terminal' if label == 'recovery-healthy' else 'unknown'
    assert recovered['state'] == expected and recovered['relaunchAllowed'] is False
    assert result['terminalPersisted'] == (label == 'recovery-healthy')
    assert (case / 'inputs.json').is_file()
    if fault == 'after-intent':
        assert result['rootPid'] is None
    else:
        assert result['exitAuthoritative'] and result['residual'] == {}
    try:
        controller.run_case(label, 'normal')
    except FileExistsError:
        refused = True
    else:
        refused = False
    assert refused
    observation = {'label': label, 'controllerMemoryResult': result, 'durableReadback': recovered,
                   'relaunchRefusedBeforeSpawn': refused,
                   'scope': 'Synthetic capacity/ENOSPC control. This driver observation is not the missing controller terminal record.'}
    controller.save_new(controller.ROOT / (label + '-test-observation.json'), observation)
    observations.append({'label': label, 'state': recovered['state'], 'controllerTerminalPersisted': result['terminalPersisted']})

case = controller.ROOT / 'control-recovery-final-enospc'
controller.save_new(case / 'receipt.json', b'{')
assert controller.inspect_case(case)['state'] == 'unknown'
assert controller.inspect_case(case)['relaunchAllowed'] is False
controller.save_new(controller.ROOT / 'capacity-recovery-verdict.json', {
    'passed': True, 'cases': observations,
    'malformedTerminalHolds': True,
    'design': 'Immutable fsynced pre-effect intent; terminal persistence remains guarded. Missing/failed terminal record is durable unknown and cannot relaunch.',
    'noPostFloorAllocationDependency': True,
    'limits': ['No claim that APFS preallocation prevents copy-on-write allocation.',
               'No kernel aggregate quota or descendant-containment claim.',
               'The v3 absent final receipt and failed iterations remain unchanged.']
})
print(json.dumps(observations, indent=2))

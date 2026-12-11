import importlib.util
import json
import os
from pathlib import Path
import uuid

spec = importlib.util.spec_from_file_location('controller', '.pmg-review/v5/controller.py')
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
t = c.telemetry_module
assert c.free() >= c.LAUNCH_FREE
c.budget(2 * 1024 * 1024)
results = []

for name in ['capacity', 'cumulative', 'per-file', 'extra', 'transient', 'telemetry-failure']:
    case = c.ROOT / ('dimension-' + name)
    case.mkdir()
    fixture_root = c.SCRATCH / ('dimension-' + name)
    fixture_root.mkdir()
    fixture = fixture_root / 'source-free-fixture.bin'
    fixture.write_bytes(b'X' * 5120)
    attempt = str(uuid.uuid4())
    intent = {'attemptId': attempt, 'relaunchAllowed': False, 'stateWithoutValidTerminal': 'unknown',
              'scope': 'Synthetic lowered threshold; full real cumulative guard remains intact.'}
    c.save_new(case / 'intent.json', intent)
    intent_hash = c.sha(case / 'intent.json')
    writer = t.Telemetry(case / 'telemetry.bin', attempt, intent_hash)
    measured = t.snapshot([fixture_root], c.free())
    extra = 1 if name == 'extra' else 0
    cap = 5120 if name == 'extra' else 4096 if name == 'cumulative' else c.OUTPUT_CAP
    file_cap = 4096 if name in ['per-file', 'transient'] else c.FILE_CAP
    if name == 'capacity':
        measured['freeBytes'] = c.STOP_FREE
    observation = t.classify(measured, extra, cap, file_cap, c.STOP_FREE)
    observation['synthetic'] = True
    observation['actualOperationalCapsUnchanged'] = True
    observation['requestedPath'] = str(fixture_root / 'prospective-output.bin') if extra else None
    if name == 'telemetry-failure':
        writer.fail_writes = True
        try:
            writer.observe(observation)
        except OSError as error:
            assert error.errno == 28
        else:
            raise AssertionError('injected telemetry write unexpectedly succeeded')
        recovered = t.read_telemetry(case / 'telemetry.bin', attempt, intent_hash)
        assert recovered['observation']['state'] == 'unknown'
        assert recovered['observation']['relaunchAllowed'] is False
    else:
        writer.observe(observation)
        recovered = t.read_telemetry(case / 'telemetry.bin', attempt, intent_hash)
        assert recovered['observation']['usedBytes'] == 5120
        assert recovered['observation']['largest']['path'] == str(fixture)
        assert recovered['observation']['extraBytes'] == extra
        expected = 'cumulative-output' if name in ['cumulative', 'extra'] else 'per-file' if name in ['per-file', 'transient'] else 'capacity'
        assert expected in recovered['observation']['reasons']
    if name == 'transient':
        before_identity = fixture.stat().st_ino
        # This one synthetic disappearing input is the explicitly requested control, not evidence cleanup.
        fixture.unlink()
        final_scan = t.snapshot([fixture_root], c.free())
        assert final_scan['usedBytes'] == 0
        assert recovered['observation']['largest']['inode'] == before_identity
        assert recovered['observation']['largest']['bytes'] == 5120
    else:
        final_scan = t.snapshot([fixture_root], c.free())
    writer.close()
    c.save_new(case / 'driver-observation.json', {'passed': True, 'retainedTelemetry': recovered,
                'finalScan': final_scan, 'driverScope': 'Healthy driver observation, not proof of post-floor terminal persistence.'})
    results.append({'case': name, 'passed': True})

def synthetic_capacity_loss():
    c.SYNTHETIC_CAPACITY_LOST = True

for label, mode, fail_telemetry in [
    ('owned-budget-stop', 'timeout', False),
    ('owned-budget-telemetry-failure', 'timeout', True),
    ('stream-budget-stop', 'flood', False)
]:
    c.SYNTHETIC_CAPACITY_LOST = False
    c.TEST_TELEMETRY_FAILURE = fail_telemetry
    c.TEST_AFTER_OWNERSHIP = synthetic_capacity_loss if mode != 'flood' else None
    row = c.run_case(label, mode=mode, max_seconds=6)
    c.SYNTHETIC_CAPACITY_LOST = False
    c.TEST_TELEMETRY_FAILURE = False
    c.TEST_AFTER_OWNERSHIP = None
    case = c.ROOT / ('control-' + label)
    inputs = json.loads((case / 'inputs.json').read_text())
    recovered = t.read_telemetry(case / 'budget-telemetry.bin', inputs['attemptId'], c.sha(case / 'inputs.json'))
    assert row['exitAuthoritative'] and row['residual'] == {}
    assert row['firstBudgetStop'] is not None
    assert row['owned'] and row['signals']
    for signal in row['signals']:
        assert tuple(signal['incarnation']) == c.incarnation(row['owned'][signal['pid']])
    if fail_telemetry:
        assert recovered['observation']['state'] == 'unknown'
        assert row['telemetryErrors']
    else:
        assert recovered['observation']['state'] == 'stop-observed'
        assert recovered['observation']['roots'] and recovered['observation']['freeBytes'] > c.STOP_FREE
    if mode == 'flood':
        assert row['firstBudgetStop']['reasons'] == ['stream']
        assert row['firstBudgetStop']['seenStreamBytes'] > c.STREAM_CAP
        assert row['retainedStreamBytes'] <= c.STREAM_CAP
    else:
        assert 'capacity' in row['firstBudgetStop']['reasons']
        assert row['terminalPersisted'] is False
        assert c.inspect_case(case)['state'] == 'unknown'
    c.save_new(c.ROOT / (label + '-driver-observation.json'), {'passed': True, 'controllerMemoryResult': row,
        'retainedTelemetry': recovered, 'scope': 'Synthetic capacity/stream control; healthy driver is separate from failed controller final persistence.'})
    results.append({'case': label, 'passed': True})

c.save_new(c.ROOT / 'telemetry-controls-verdict.json', {'passed': True, 'cases': results,
    'controllerSHA256': c.sha('.pmg-review/v5/controller.py'),
    'telemetrySHA256': c.sha('.pmg-review/v5/budget-telemetry.py'),
    'limits': ['Preallocated overwrite may still need APFS copy-on-write space; failed/torn/unavailable slots mean unknown, never relaunch.',
               'Sampling is not a kernel aggregate quota or descendant containment.',
               'The prior v4 missing-counter incident remains unexplained; these controls do not reconstruct its peak.']})
print(json.dumps(results))

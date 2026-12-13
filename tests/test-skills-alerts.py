import importlib.util
from pathlib import Path
import sys

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('alerts', Path(__file__).resolve().parents[1] / 'scripts' / 'skills-sync-telegram.py')
alerts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(alerts)

messages = []
send = lambda text: messages.append(text) or True
state = {}
state = alerts.update_alert(state, False, 'Windows', send)
assert not messages
state = alerts.update_alert(state, False, 'Windows', send)
assert len(messages) == 1 and state['alert_sent']
assert messages[0].startswith('⚠️')
state = alerts.update_alert(state, False, 'Windows', send)
assert len(messages) == 1
state = alerts.update_alert(state, True, 'Windows', send)
assert len(messages) == 2 and state == {'failures': 0, 'alert_sent': False}
assert messages[1].startswith('✅')
state = alerts.update_alert({'failures': 2, 'alert_sent': False}, True, 'Windows', lambda text: False)
assert state['failures'] == 2
import tempfile
with tempfile.TemporaryDirectory(prefix='skills-alert-test-') as name:
	log = Path(name) / 'sync.log'
	log.write_text('Synchronization stopped: Local and remote histories diverged; manual integration required\n', encoding='utf-8')
	assert 'divergentes' in alerts.failure_category(1, log)
	log.write_text('Synchronization already running or lock left by interrupted run\n', encoding='utf-8')
	assert 'bloqueo' in alerts.failure_category(2, log)
windows = alerts.failure_message('Windows', 'hay cambios divergentes que necesitan integración manual', "D:\\skills' test", 'C:\\logs\\sync.log')
assert "Set-Location -LiteralPath 'D:\\skills'' test'" in windows
assert 'git status --short --branch' in windows and 'push --force' in windows
vps = alerts.failure_message('VPS', 'no se ha completado la sincronización', '/opt/data/skills', '/opt/data/logs/sync.log', 'hermes-1', 'server-alias')
assert 'ssh server-alias' in vps and 'docker exec -it -u hermes hermes-1 sh' in vps
assert 'cd -- /opt/data/skills' in vps and 'tail -n 30 /opt/data/logs/sync.log' in vps
print('PASS: threshold, deduplication, recovery, retry')

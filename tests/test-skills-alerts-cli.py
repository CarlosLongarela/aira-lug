"""Exercise the original alert CLI with synthetic Git repositories.

Default: no network. Use --send --config /private/config.json for two labeled
Telegram messages. Never points the synchronizer at a real skills checkout.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import mock

sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--send', action='store_true')
parser.add_argument('--config', type=Path)
options = parser.parse_args()
if options.send and (not options.config or not options.config.is_absolute() or not options.config.is_file()):
    parser.error('--send requires --config with an existing absolute private path')
spec = importlib.util.spec_from_file_location('alerts', root / 'scripts/skills-sync-telegram.py')
alerts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(alerts)
original_send = alerts.send_alert
messages = []

def send(config, message):
    labeled = '[PRUEBA macOS — fallo controlado / recuperación]\n' + message
    if options.send and not original_send(config, labeled):
        raise RuntimeError('Telegram did not accept the test message; inspect the local alert log')
    messages.append(labeled)
    return True


def run(*args):
    subprocess.run([str(x) for x in args], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


with tempfile.TemporaryDirectory(prefix='skills-alerts-cli-') as name:
    base = Path(name)
    repo = base / 'synthetic-skills'
    origin = base / 'origin.git'
    run('git', 'init', '--bare', '--initial-branch=main', origin)
    run('git', 'clone', origin, repo)
    run('git', '-C', repo, 'config', 'user.name', 'Synthetic test')
    run('git', '-C', repo, 'config', 'user.email', 'test@example.invalid')
    (repo / 'SKILL.md').write_text('Synthetic skill\n')
    run('git', '-C', repo, 'add', 'SKILL.md')
    run('git', '-C', repo, 'commit', '-m', 'Synthetic fixture')
    run('git', '-C', repo, 'push', '-u', 'origin', 'main')
    run('git', '-C', repo, 'switch', '-c', 'controlled-failure')
    state = base / 'state.json'
    argv = ['alerts', '--sync', str(root / 'scripts/skills-sync.py'), '--repo', str(repo),
            '--sync-log', str(base / 'sync.log'), '--alert-log', str(base / 'alerts.log'),
            '--config', str(options.config or base / 'unused.json'), '--state', str(state), '--device', 'Mac']
    with mock.patch.object(alerts, 'send_alert', send), mock.patch.object(sys, 'argv', argv):
        for attempt in range(1, 4):
            assert alerts.main() == 1
            assert len(messages) == (0 if attempt == 1 else 1)
            assert json.loads(state.read_text())['failures'] == attempt
        run('git', '-C', repo, 'switch', 'main')
        assert alerts.main() == 0
        assert len(messages) == 2
        assert json.loads(state.read_text()) == {'failures': 0, 'alert_sent': False}
        assert alerts.main() == 0
        assert len(messages) == 2
    assert all(message.startswith('[PRUEBA macOS') for message in messages)
print('PASS: original CLI, threshold, deduplication and recovery; ' +
      ('two labeled messages accepted by Telegram' if options.send else 'no network or credentials used'))

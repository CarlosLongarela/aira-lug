from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile

script = Path(__file__).resolve().parents[1] / 'scripts/skills-sync-launchagent.py'
with tempfile.TemporaryDirectory(prefix='launchagent test ') as folder:
    base = Path(folder)
    repo = base / 'private skills'
    (repo / '.git').mkdir(parents=True)
    sync = base / 'sync.py'
    sync.write_text('# synthetic entry point\n')
    output = base / 'agent.plist'
    args = [sys.executable, str(script), '--python', sys.executable,
            '--script', str(sync), '--repo', str(repo), '--log', str(base / 'sync.log'),
            '--output', str(output)]
    subprocess.run(args, check=True)
    content = output.read_bytes()
    data = plistlib.loads(content)
    assert data['ProgramArguments'] == [sys.executable, str(sync), '--repo', str(repo), '--log', str(base / 'sync.log')]
    assert data['StartInterval'] == 300 and data['RunAtLoad']
    assert subprocess.run(args, capture_output=True).returncode != 0
    assert output.read_bytes() == content
    output.unlink()
    args[args.index('--log') + 1] = str(repo / 'sync.log')
    assert subprocess.run(args, capture_output=True).returncode != 0
    assert not output.exists()
print('PASS: absolute arguments with spaces, interval, overwrite protection, external log')

with tempfile.TemporaryDirectory(prefix='launchagent alerts ') as folder:
    base = Path(folder)
    repo = base / 'skills'
    (repo / '.git').mkdir(parents=True)
    sync = base / 'sync.py'
    alerts = base / 'alerts.py'
    config = base / 'private.json'
    for path in (sync, alerts, config):
        path.write_text('{}')
    output = base / 'agent.plist'
    args = [sys.executable, str(script), '--python', sys.executable,
            '--script', str(sync), '--repo', str(repo), '--log', str(base / 'sync.log'),
            '--output', str(output), '--alerts', str(alerts), '--config', str(config),
            '--state', str(base / 'state.json'), '--alert-log', str(base / 'alerts.log')]
    subprocess.run(args, check=True)
    data = plistlib.loads(output.read_bytes())
    assert data['ProgramArguments'][1] == str(alerts)
    assert data['ProgramArguments'][2:4] == ['--sync', str(sync)]
    assert data['ProgramArguments'][-2:] == ['--device', 'Mac']
    assert data['WorkingDirectory'] == '/private/tmp'
    output.unlink()
    assert subprocess.run(args[:-2], capture_output=True).returncode != 0
    assert not output.exists()
print('PASS: Telegram command, complete arguments and working directory')

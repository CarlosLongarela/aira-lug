from pathlib import Path
import importlib.util
import os
import subprocess
import sys
import tempfile
from unittest import mock

script = Path(__file__).resolve().parents[1] / 'scripts' / 'skills-sync.py'

spec = importlib.util.spec_from_file_location('skills_sync', script)
module = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(module)
with mock.patch.object(module.subprocess, 'run') as mocked_run:
	mocked_run.return_value = subprocess.CompletedProcess(args=[], returncode=0, stdout=b'', stderr=b'')
	module.git(Path('.'), 'status')
	expected_flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
	assert mocked_run.call_args.kwargs['creationflags'] == expected_flags


def run(*args, cwd=None, expected=0):
	result = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
	if result.returncode != expected:
		raise RuntimeError(f'{args}: exit {result.returncode}\n{result.stdout}\n{result.stderr}')
	return result.stdout


with tempfile.TemporaryDirectory(prefix='skills-sync-test-') as name:
	base = Path(name)
	origin = base / 'origin.git'
	first = base / 'first'
	second = base / 'second'
	run('git', 'init', '--bare', '--initial-branch=main', str(origin))
	run('git', 'clone', str(origin), str(first))
	for repo in [first]:
		run('git', 'config', 'user.name', 'Test', cwd=repo)
		run('git', 'config', 'user.email', 'test@example.invalid', cwd=repo)
	(first / 'skill.md').write_text('one\n', encoding='utf-8')
	run('git', 'add', 'skill.md', cwd=first)
	run('git', 'commit', '-m', 'initial', cwd=first)
	run('git', 'push', '-u', 'origin', 'main', cwd=first)
	run('git', 'clone', str(origin), str(second))
	run('git', 'config', 'user.name', 'Test', cwd=second)
	run('git', 'config', 'user.email', 'test@example.invalid', cwd=second)
	(first / 'skill.md').write_text('two\n', encoding='utf-8')
	run(sys.executable, str(script), '--repo', str(first), '--log', str(base / 'first.log'))
	run(sys.executable, str(script), '--repo', str(second), '--log', str(base / 'second.log'))
	assert (second / 'skill.md').read_text(encoding='utf-8') == 'two\n'
	(second / '.env').write_text('private\n', encoding='utf-8')
	run(sys.executable, str(script), '--repo', str(second), '--log', str(base / 'second.log'), expected=1)
	assert run('git', 'status', '--porcelain', cwd=second).strip() == '?? .env'
	(second / '.env').unlink()
	(first / 'skill.md').write_text('remote\n', encoding='utf-8')
	run(sys.executable, str(script), '--repo', str(first), '--log', str(base / 'first.log'))
	(second / 'skill.md').write_text('local\n', encoding='utf-8')
	run(sys.executable, str(script), '--repo', str(second), '--log', str(base / 'second.log'), expected=1)
	assert (second / 'skill.md').read_text(encoding='utf-8') == 'local\n'
	assert 'diverged' in (base / 'second.log').read_text(encoding='utf-8')
	assert run('git', 'show', 'main:skill.md', cwd=origin) == 'remote\n'
	print('PASS: push, fast-forward, sensitive filename blocked, divergent changes preserved')

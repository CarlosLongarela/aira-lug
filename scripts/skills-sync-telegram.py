#!/usr/bin/env python3
"""Run the skills synchronizer and send deduplicated Telegram alerts."""

import argparse
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request


def send_alert(config_path, message):
	try:
		config = json.loads(config_path.read_text(encoding='utf-8-sig'))
		token = str(config['bot_token']).strip()
		chat_id = str(config['chat_id']).strip()
		if not re.fullmatch(r'\d+:[A-Za-z0-9_-]+', token) or not re.fullmatch(r'-?\d+', chat_id):
			raise ValueError('Invalid notification configuration')
		url = 'https://api.telegram.org/bot' + token + '/sendMessage'
		body = urllib.parse.urlencode({'chat_id': chat_id, 'text': message}).encode('utf-8')
		request = urllib.request.Request(url, data=body, method='POST')
		with urllib.request.urlopen(request, timeout=15) as response:
			result = json.load(response)
			if result.get('ok') is not True:
				raise ValueError('Telegram did not accept the notification')
		return True
	except (OSError, ValueError, KeyError, json.JSONDecodeError, urllib.error.URLError):
		logging.error('Telegram notification could not be delivered; check credentials and connectivity.')
		return False


def failure_category(exit_code, sync_log):
	try:
		with sync_log.open('rb') as file:
			file.seek(0, os.SEEK_END)
			file.seek(max(0, file.tell() - 8192))
			last_line = file.read().decode('utf-8', 'replace').splitlines()[-1].lower()
	except (OSError, IndexError):
		return 'no se ha completado la sincronización'
	if exit_code == 2 and 'synchronization already running or lock left' in last_line:
		return 'el bloqueo del sincronizador sigue ocupado'
	if 'histories diverged' in last_line:
		return 'hay cambios divergentes que necesitan integración manual'
	if 'git failed: fetch' in last_line or 'git failed: push' in last_line:
		return 'ha fallado la conexión o el envío a GitHub'
	if 'possible secret' in last_line or 'sensitive filename' in last_line:
		return 'un archivo requiere revisión de seguridad'
	if 'staged changes' in last_line or 'operation in progress' in last_line:
		return 'hay una operación o cambios de Git pendientes'
	return 'no se ha completado la sincronización'


def failure_message(device, category, repo, sync_log, container=None, ssh_host=None):
	actions = {
		'hay cambios divergentes que necesitan integración manual': 'No hagas pull ni push --force: conserva ambos cambios y revisa cómo integrarlos.',
		'ha fallado la conexión o el envío a GitHub': 'Comprueba la conexión, la clave SSH y los permisos de GitHub. Después, la tarea volverá a intentarlo.',
		'un archivo requiere revisión de seguridad': 'Revisa el archivo indicado en el registro; no compartas credenciales ni fuerces el push.',
		'hay una operación o cambios de Git pendientes': 'Comprueba si hay una operación Git en curso o archivos preparados y revísalos antes de continuar.',
		'el bloqueo del sincronizador sigue ocupado': 'Comprueba si hay otra sincronización activa; no borres el bloqueo mientras se esté ejecutando.',
	}
	advice = actions.get(category, 'Revisa el registro y el estado de Git; corrige la causa antes de volver a intentarlo.')
	if device == 'Windows':
		quote = lambda value: "'" + str(value).replace("'", "''") + "'"
		commands = ['Abre PowerShell y ejecuta:', f'Set-Location -LiteralPath {quote(repo)}', 'git status --short --branch', f'Get-Content -LiteralPath {quote(sync_log)} -Tail 30']
	else:
		commands = []
		if device == 'VPS':
			commands.append('Conéctate al VPS y entra en el contenedor de Hermes:')
			if ssh_host:
				commands.append(f'ssh {shlex.quote(ssh_host)}')
			if container:
				commands.append(f'docker exec -it -u hermes {shlex.quote(container)} sh')
		else:
			commands.append('Abre Terminal y ejecuta:')
		commands.extend([f'cd -- {shlex.quote(str(repo))}', 'git status --short --branch', f'tail -n 30 {shlex.quote(str(sync_log))}'])
	return '\n'.join([f'⚠️ AIra Lug — {device}', f'Problema: {category}.', '', *commands, '', advice])


def update_alert(state, success, device, send, category='no se ha completado la sincronización', repo=None, sync_log=None, container=None, ssh_host=None):
	failures = int(state.get('failures', 0))
	alert_sent = bool(state.get('alert_sent', False))
	if success:
		if failures >= 2:
			message = f'✅ AIra Lug — {device}: la sincronización de skills se ha recuperado.'
			if not send(message):
				return state
		return {'failures': 0, 'alert_sent': False}
	failures += 1
	if failures >= 2 and not alert_sent:
		message = failure_message(device, category, repo, sync_log, container, ssh_host)
		alert_sent = send(message)
	return {'failures': failures, 'alert_sent': alert_sent}


def main():
	parser = argparse.ArgumentParser()
	for name in ('sync', 'repo', 'sync-log', 'alert-log', 'config', 'state'):
		parser.add_argument('--' + name, required=True, type=Path)
	parser.add_argument('--device', required=True, choices=('Windows', 'VPS', 'Mac'))
	parser.add_argument('--container')
	parser.add_argument('--ssh-host')
	args = parser.parse_args()
	args.alert_log.parent.mkdir(parents=True, exist_ok=True)
	logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s', handlers=[RotatingFileHandler(args.alert_log, maxBytes=1_000_000, backupCount=3, encoding='utf-8')])
	try:
		state = json.loads(args.state.read_text(encoding='utf-8')) if args.state.exists() else {}
		if not isinstance(state, dict):
			raise ValueError('Invalid notification state')
	except (OSError, ValueError, json.JSONDecodeError):
		logging.error('Cannot read notification state; synchronization will continue without alerts.')
		state = None
	try:
		creationflags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
		result = subprocess.run([sys.executable, str(args.sync), '--repo', str(args.repo), '--log', str(args.sync_log)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600, creationflags=creationflags, check=False)
		exit_code = result.returncode
	except (OSError, subprocess.SubprocessError):
		logging.error('Could not run the skills synchronizer.')
		exit_code = 1
	if state is not None:
		try:
			category = failure_category(exit_code, args.sync_log) if exit_code else ''
			new_state = update_alert(state, exit_code == 0, args.device, lambda message: send_alert(args.config, message), category, args.repo, args.sync_log, args.container, args.ssh_host)
			temporary = args.state.with_name(args.state.name + '.tmp')
			temporary.write_text(json.dumps(new_state), encoding='utf-8')
			os.replace(temporary, args.state)
		except (OSError, ValueError, TypeError):
			logging.error('Cannot update notification state.')
	return exit_code


if __name__ == '__main__':
	sys.exit(main())

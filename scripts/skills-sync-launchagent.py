#!/usr/bin/env python3
"""Generate a macOS LaunchAgent; installation and activation remain explicit."""
import argparse
from pathlib import Path
import plistlib


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('python', 'script', 'repo', 'log', 'output'):
        parser.add_argument('--' + name, required=True, type=Path)
    for name in ('alerts', 'config', 'state', 'alert-log'):
        parser.add_argument('--' + name, type=Path)
    parser.add_argument('--label', default='eu.longarela.aira-skills-sync')
    parser.add_argument('--interval', type=int, default=300)
    args = parser.parse_args()
    for name in ('python', 'script', 'repo', 'log', 'output'):
        if not getattr(args, name).is_absolute():
            parser.error('--' + name + ' must be absolute')
    if args.interval < 10:
        parser.error('--interval must be at least 10 seconds')
    for name in ('python', 'script'):
        if not getattr(args, name).is_file():
            parser.error('--' + name + ' must exist')
    if not (args.repo / '.git').exists():
        parser.error('--repo must be a Git checkout')
    try:
        args.log.resolve().relative_to(args.repo.resolve())
    except ValueError:
        pass
    else:
        parser.error('--log must be outside the skills checkout')
    optional = [args.alerts, args.config, args.state, args.alert_log]
    if any(optional) and not all(optional):
        parser.error('--alerts, --config, --state and --alert-log must be used together')
    command = [str(args.python), str(args.script), '--repo', str(args.repo), '--log', str(args.log)]
    if args.alerts:
        for path in optional:
            if not path.is_absolute():
                parser.error('Alert paths must be absolute')
            try:
                path.resolve().relative_to(args.repo.resolve())
            except ValueError:
                pass
            else:
                parser.error('Alert files must be outside the skills checkout')
        if not args.alerts.is_file() or not args.config.is_file():
            parser.error('The alert module and private configuration must exist')
        command = [str(args.python), str(args.alerts), '--sync', str(args.script),
                   '--repo', str(args.repo), '--sync-log', str(args.log),
                   '--alert-log', str(args.alert_log), '--config', str(args.config),
                   '--state', str(args.state), '--device', 'Mac']
    data = {
        'Label': args.label,
        'ProgramArguments': command,
        'WorkingDirectory': '/private/tmp',
        'EnvironmentVariables': {
            'PATH': '/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin',
            'GIT_SSH_COMMAND': 'ssh -o BatchMode=yes -o ControlMaster=no -o ControlPath=none',
        },
        'RunAtLoad': True,
        'StartInterval': args.interval,
        'ProcessType': 'Background',
        'StandardOutPath': str(args.log) + '.launchd.out',
        'StandardErrorPath': str(args.log) + '.launchd.err',
    }
    with args.output.open('xb') as stream:
        plistlib.dump(data, stream)


if __name__ == '__main__':
    main()

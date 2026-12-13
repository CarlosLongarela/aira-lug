#!/usr/bin/env python3
"""Generate a macOS LaunchAgent; installation and activation remain explicit."""
import argparse
from pathlib import Path
import plistlib


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('python', 'script', 'repo', 'log', 'output'):
        parser.add_argument('--' + name, required=True, type=Path)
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
    data = {
        'Label': args.label,
        'ProgramArguments': [str(args.python), str(args.script), '--repo', str(args.repo), '--log', str(args.log)],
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

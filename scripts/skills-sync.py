#!/usr/bin/env python3
"""Conservative Git synchronizer for a private skills repository."""

import argparse
import hashlib
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import subprocess
import sys
import time


SECRET_NAMES = re.compile(r"(^|/)(\.env(?:\..*)?|id_(?:rsa|dsa|ecdsa|ed25519)(?:\..*)?|.*\.(?:pem|p12|pfx|key|kdbx))$", re.I)
SECRET_CONTENT = re.compile(rb"(?:-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|github_pat_[A-Za-z0-9_]{20,}|ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{24,})")
MAX_BYTES = 10 * 1024 * 1024


class SyncError(Exception):
	pass


def git(repo, *args, check=True):
	env = os.environ.copy()
	env.update({"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "Never"})
	creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
	result = subprocess.run(["git", "-C", str(repo), *args], stdout=subprocess.PIPE,
		stderr=subprocess.PIPE, env=env, timeout=120, check=False, creationflags=creationflags)
	if check and result.returncode:
		raise SyncError("Git failed: " + " ".join(args[:2]) + "; " + result.stderr.decode("utf-8", "replace").strip()[-1000:])
	return result


def paths(repo):
	changed = git(repo, "diff", "--name-only", "--no-renames", "-z").stdout
	untracked = git(repo, "ls-files", "--others", "--exclude-standard", "-z").stdout
	return sorted({os.fsdecode(p) for p in (changed + untracked).split(b"\0") if p})


def snapshot(repo, names):
	state = {}
	for name in names:
		if SECRET_NAMES.search(name.replace("\\", "/")):
			raise SyncError("Sensitive filename requires manual review: " + name)
		file = repo / name
		if file.is_symlink():
			raise SyncError("Symlink requires manual review: " + name)
		if not file.exists():
			state[name] = None
			continue
		if not file.is_file() or file.stat().st_size > MAX_BYTES:
			raise SyncError("Non-regular or large file requires manual review: " + name)
		data = file.read_bytes()
		if b"\x00" in data:
			raise SyncError("Binary file requires manual review: " + name)
		if SECRET_CONTENT.search(data):
			raise SyncError("Possible secret requires manual review: " + name)
		state[name] = hashlib.sha256(data).hexdigest()
	return state


def main():
	parser = argparse.ArgumentParser()
	parser.add_argument("--repo", required=True, type=Path)
	parser.add_argument("--log", required=True, type=Path)
	args = parser.parse_args()
	args.log.parent.mkdir(parents=True, exist_ok=True)
	logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=[RotatingFileHandler(args.log, maxBytes=1_000_000, backupCount=3, encoding="utf-8")])
	repo = args.repo.resolve()
	lock = None
	lock_acquired = False
	try:
		root = Path(os.fsdecode(git(repo, "rev-parse", "--show-toplevel").stdout.strip())).resolve()
		if root != repo:
			raise SyncError("Configured path is not the repository root")
		common = Path(os.fsdecode(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()))
		lock = common / "skills-sync.lock"
		try:
			lock.mkdir()
			lock_acquired = True
		except FileExistsError:
			logging.warning("Synchronization already running or lock left by interrupted run: %s", lock)
			return 2
		if git(repo, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip() != b"main":
			raise SyncError("Not on main; refusing to synchronize")
		for marker in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply"):
			path = Path(os.fsdecode(git(repo, "rev-parse", "--path-format=absolute", "--git-path", marker).stdout.strip()))
			if path.exists():
				raise SyncError("Git operation in progress: " + marker)
		if git(repo, "diff", "--cached", "--quiet", check=False).returncode != 0:
			raise SyncError("Staged changes already exist; manual review required")
		git(repo, "fetch", "--no-tags", "origin", "main")
		git(repo, "rev-parse", "--verify", "refs/remotes/origin/main")
		names = paths(repo)
		if names:
			before = snapshot(repo, names)
			time.sleep(5)
			if names != paths(repo) or before != snapshot(repo, names):
				raise SyncError("Files changed during inspection; retry on next run")
			git(repo, "add", "-A", "--", ".")
			if names != sorted(os.fsdecode(p) for p in git(repo, "diff", "--cached", "--name-only", "--no-renames", "-z").stdout.split(b"\0") if p):
				raise SyncError("Staged file list changed unexpectedly; manual review required")
			if before != snapshot(repo, names):
				raise SyncError("Files changed after staging; manual review required")
			git(repo, "diff", "--cached", "--check")
			git(repo, "commit", "-m", "Sincroniza skills personales")
			logging.info("Created commit %s", git(repo, "rev-parse", "--short", "HEAD").stdout.decode().strip())
		ahead, behind = map(int, git(repo, "rev-list", "--left-right", "--count", "HEAD...origin/main").stdout.split())
		if ahead and behind:
			raise SyncError("Local and remote histories diverged; manual integration required")
		if behind:
			if git(repo, "status", "--porcelain", "-z").stdout:
				raise SyncError("Working tree changed before update; retry later")
			git(repo, "merge", "--ff-only", "origin/main")
			logging.info("Applied %d remote commit(s)", behind)
		if ahead:
			git(repo, "push", "origin", "HEAD:refs/heads/main")
			logging.info("Pushed %d local commit(s)", ahead)
		if not names and not ahead and not behind:
			logging.info("Already synchronized")
		return 0
	except (SyncError, OSError, subprocess.SubprocessError, ValueError) as error:
		logging.error("Synchronization stopped: %s", error)
		return 1
	finally:
		if lock_acquired:
			try:
				lock.rmdir()
			except OSError as error:
				logging.error("Could not remove synchronization lock: %s", error)


if __name__ == "__main__":
	sys.exit(main())

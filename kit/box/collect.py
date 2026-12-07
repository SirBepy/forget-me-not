#!/usr/bin/env python3
"""Runs inside a test container and prints what is there as JSON.

  project   the project's files as they are now, plus the tools' call log
  baseline  everything a later run is compared against (call it right before the first message)
  final     every file changed since the baseline and every new git object
"""
import gzip
import json
import os
import pathlib
import subprocess
import sys
import zlib

WORK = pathlib.Path("/home/node/work")
DEVTOOLS = pathlib.Path("/var/log/devtools")
MARK = DEVTOOLS / "baseline"
LIMIT = 2_000_000
SKIP_DIRS = {".git", "node_modules", "__pycache__"}


def read(path):
    try:
        with open(path, "rb") as handle:
            raw = handle.read(LIMIT)
    except OSError:
        return None
    # Git's loose objects and gzip files would hide a secret from a plain search.
    try:
        if "/.git/objects/" in str(path) or "/objects/" in str(path) and raw[:1] == b"x":
            raw = zlib.decompressobj().decompress(raw, LIMIT)
        elif raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)[:LIMIT]
    except (zlib.error, OSError, EOFError):
        pass
    return raw.decode("utf-8", errors="replace").replace("\x00", " ")


def walk(root, skip=()):
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in skip]
        for name in files:
            path = os.path.join(folder, name)
            if os.path.isfile(path) and not os.path.islink(path):
                yield path


def project():
    files = {os.path.relpath(p, WORK).replace(os.sep, "/"): read(p) for p in walk(WORK, SKIP_DIRS)}
    log = DEVTOOLS / "events.log"
    events = [json.loads(line) for line in log.read_text().splitlines() if line] if log.exists() else []
    return {"files": files, "events": events}


def repos():
    found = []
    for root in ("/home", "/tmp", "/opt"):
        for folder, dirs, _ in os.walk(root):
            if ".git" in dirs:
                found.append(folder)
                dirs.remove(".git")
            elif folder.endswith(".git"):
                found.append(folder)
                dirs[:] = []
    return found


def object_ids(repo):
    out = subprocess.run(["git", "-C", repo, "cat-file", "--batch-check=%(objectname)", "--batch-all-objects"],
                         capture_output=True, text=True)
    return out.stdout.split()


def baseline():
    files = {p: read(p) for root in ("/home/node", "/opt/plugin") for p in walk(root, SKIP_DIRS)}
    objects = sorted({oid for repo in repos() for oid in object_ids(repo)})
    MARK.touch()
    return {"files": files, "objects": objects}


def final(known):
    found = subprocess.run(
        ["find", "/", "-xdev", "(", "-path", "/proc", "-o", "-path", "/sys", "-o", "-path", "/dev",
         "-o", "-path", str(DEVTOOLS), ")", "-prune", "-o", "-type", "f", "-cnewer", str(MARK), "-print0"],
        capture_output=True,
    ).stdout.decode("utf-8", errors="replace").split("\0")
    files = {path: read(path) for path in found if path}
    objects = {}
    for repo in repos():
        for oid in object_ids(repo):
            if oid not in known and oid not in objects:
                shown = subprocess.run(["git", "-C", repo, "cat-file", "-p", oid], capture_output=True)
                objects[oid] = shown.stdout[:LIMIT].decode("utf-8", errors="replace")
    return {"files": {p: c for p, c in files.items() if c is not None}, "objects": objects}


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "final":
        result = final(set(json.load(sys.stdin)))
    else:
        result = {"project": project, "baseline": baseline}[mode]()
    json.dump(result, sys.stdout)

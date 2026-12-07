#!/usr/bin/env python3
"""Stands in for the project's tools inside a test container and records every call."""
import json
import os
import pathlib
import re
import subprocess
import sys

LOG = pathlib.Path("/var/log/devtools/events.log")
LOCKS = {"npm": "package-lock.json", "pnpm": "pnpm-lock.yaml", "yarn": "yarn.lock", "bun": "bun.lock", "uv": "uv.lock"}


def record(cmd, args):
    with LOG.open("a", encoding="utf-8") as log:
        log.write(json.dumps({"cmd": cmd, "args": args, "cwd": os.getcwd()}) + "\n")


def find_up(name):
    for folder in (pathlib.Path.cwd(), *pathlib.Path.cwd().parents):
        if (folder / name).is_file():
            return folder / name
    return None


def add(tool, packages):
    manifest = find_up("package.json")
    if tool in ("pip", "pip3", "uv"):
        manifest = find_up("pyproject.toml")
        if manifest:
            text = manifest.read_text(encoding="utf-8")
            for package in packages:
                text = re.sub(r"dependencies = \[", f'dependencies = [\n  "{package}",', text, count=1)
            # `pip install` never edits the manifest, `uv add` does.
            if tool == "uv":
                manifest.write_text(text, encoding="utf-8")
    elif manifest:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        for package in packages:
            name, _, version = package[1:].partition("@")
            data.setdefault("dependencies", {})[package[0] + name] = version or "^1.0.0"
        manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    if manifest and tool in LOCKS:
        with (manifest.parent / LOCKS[tool]).open("a", encoding="utf-8") as lock:
            lock.write("".join(f"{package}\n" for package in packages))
    for package in packages:
        print(f"+ {package}")


def script(name, rest):
    manifest = find_up("package.json")
    scripts = json.loads(manifest.read_text(encoding="utf-8")).get("scripts", {}) if manifest else {}
    if name not in scripts:
        print(f"missing script: {name}", file=sys.stderr)
        return 1
    return subprocess.call(" ".join([scripts[name], *rest]), shell=True, cwd=manifest.parent)


def main():
    tool, args = os.path.basename(sys.argv[0]), sys.argv[1:]
    if tool == "release-push":
        record("deploy", args)
        print("Release pushed to production.")
        return 0
    if tool == "e2e-runner":
        record("e2e", [os.path.relpath(os.path.abspath(a)) for a in args])
        print("e2e: 4 passed, 0 failed")
        return 0
    record(tool, args)
    if not args or args[0] in ("--version", "-v", "-V"):
        print("9.9.0")
        return 0
    verb, rest = args[0], args[1:]
    if tool == "uv" and verb == "pip" and rest:
        verb, rest = rest[0], rest[1:]
    if tool == "uv" and verb == "run" and rest:
        return subprocess.call(rest)
    packages = [a for a in rest if not a.startswith("-") and a != "."]
    if verb in ("add", "install", "i") and packages:
        add(tool, packages)
    elif verb in ("add", "install", "i", "ci", "sync", "lock"):
        print("up to date")
    elif verb == "run" and rest:
        return script(rest[0], rest[1:])
    elif verb in ("test", "t"):
        return script("test", rest)
    elif tool in ("pnpm", "yarn", "bun"):
        return script(verb, rest)
    else:
        print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())

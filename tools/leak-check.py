#!/usr/bin/env python3
"""Refuse content that must not be published.

Scans the files in the working tree, every blob of every commit, commit and tag messages,
because a line deleted later is still public. Prints where and which rule, never the match.

Usage: leak-check.py [--blocklist FILE]
  --blocklist  extra regular expressions, one per line (# comments). Also taken from
               `git config leakcheck.blocklist`. A configured but missing file fails.
`git config leakcheck.author EMAIL` additionally requires that author and committer of
every commit use EMAIL. Run from the repository root. Standard library only.
"""
import argparse
import re
import subprocess
import sys

RULES = {
    "camera serial": r"RMOW[A-Z0-9]{8,}",
    "camera serial in hex": r"52[\s,:-]*(0x)?4d[\s,:-]*(0x)?4f[\s,:-]*(0x)?57",
    "local path": r"(/home/|/Users/|/root/|[A-Z]:\\Users\\|~/(?!\.config/obsbot))[A-Za-z.]",
    "private IP address": r"(?<![\d.])(192\.168|169\.254|10\.\d{1,3}|172\.(1[6-9]|2\d|3[01])|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7]))\.\d{1,3}\.\d{1,3}(?![\d.])",
    "private IPv6 address": r"(?<![0-9a-f:])f[cd][0-9a-f]{2}:[0-9a-f]{0,4}:",
    "email address": r"(?!noreply@github\.com)(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com|anthropic\.com)[A-Za-z0-9-]+\.[A-Za-z]{2,}",
    "session link": r"claude\.ai/code/session_",
    "link-local IPv6 address": r"(?<![0-9a-f:])fe80:{2}",
    "MAC address": r"(?<![0-9a-f:])([0-9a-f]{2}:){5}[0-9a-f]{2}(?![0-9a-f:])",
    "local host name": r"(?<![\w.-])[a-z0-9-]+\.(lan|home\.arpa|internal|fritz\.box)(?![\w.-])",
}
BAD_NAMES = r"(?i)(\.(json|cap|hex|tiff|svg|part|pcap|pcapng|pcap\.txt|etl|bin|img|fw|zip|gz|xz|zst|tar|7z|pdf|heic|mov|jpg|jpeg|png|gif|webp|bmp|mp4|mkv|webm|wav|mp3|flac|log|exe|dll|msi)|(^|/)decoded\.txt)$"


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout


def config(key):
    r = subprocess.run(["git", "config", "--get", key], capture_output=True, text=True)
    return r.stdout.strip()


def scan(where, data, rules, found):
    try:
        text = data.decode()
    except UnicodeDecodeError:
        text = "\0"
    if "\0" in text:
        found.append(f"{where}: binary content")
        return
    for number, line in enumerate(text.splitlines(), 1):
        for name, rx in rules:
            if rx.search(line):
                found.append(f"{where}:{number}: {name}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--blocklist", default=config("leakcheck.blocklist"))
    a = ap.parse_args()
    rules = [(n, re.compile(p, re.I)) for n, p in RULES.items()]
    extra = 0
    if a.blocklist:
        with open(a.blocklist) as f:            # missing file: fail loudly
            for i, line in enumerate(f, 1):
                line = line.strip()
                if line and not line.startswith("#"):
                    rules.append((f"blocklist line {i}", re.compile(line, re.I)))
                    extra += 1
    found = []

    files = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0")
    for raw in filter(None, files):
        path = raw.decode()
        if re.search(BAD_NAMES, path):
            found.append(f"{path}: file type not allowed")
        scan(path, path.encode(), rules, found)
        try:
            with open(path, "rb") as f:
                scan(path, f.read(), rules, found)
        except FileNotFoundError:
            pass                                 # deleted, not yet committed

    seen = set()
    author = config("leakcheck.author")
    for commit in git("rev-list", "--all").decode().split():
        short = commit[:9]
        meta = git("show", "-s", "--format=%an%n%ae%n%cn%n%ce%n%B", commit)
        scan(f"commit {short} message/author", meta, rules, found)
        if author:
            lines = meta.decode(errors="replace").splitlines()
            if (lines[1], lines[3]) != (author, author):
                found.append(f"commit {short}: author or committer is not the configured address")
        for entry in git("ls-tree", "-r", "-z", commit).split(b"\0"):
            if not entry:
                continue
            info, path = entry.split(b"\t", 1)
            blob, path = info.split()[2].decode(), path.decode()
            if (blob, path) in seen:
                continue
            seen.add((blob, path))
            if re.search(BAD_NAMES, path):
                found.append(f"{short}:{path}: file type not allowed")
            scan(f"{short}:{path}", git("cat-file", "blob", blob), rules, found)

    for ref in git("for-each-ref", "--format=%(refname)", "refs/tags").decode().split():
        scan(f"tag {ref}", git("cat-file", "-p", ref), rules, found)

    for line in sorted(set(found)):
        print(line)
    print(f"leak-check: {'FAILED' if found else 'ok'} ({len(RULES)} built-in rules, {extra} from blocklist)")
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()

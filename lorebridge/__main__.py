import argparse
import json
import os
import re
import secrets
import sys
from pathlib import Path

from .context import (stable, digest, safe_file, snapshot, verify_snapshot,
                      load_snapshot, compare_snapshots, render_markdown, init_project)

def read_ledger(path):
    records = []
    previous = "0" * 64
    if not path.exists():
        return records
    with path.open("r", encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            actual = record.pop("hash")
            if record.get("prev") != previous or actual != digest(record):
                raise ValueError("ledger hash chain mismatch")
            previous = actual
            records.append({**record, "hash": actual})
    if len(records) % 2:
        raise ValueError("incomplete roll; manual investigation required, do not reroll")
    seen = set()
    for plan, result in zip(records[::2], records[1::2]):
        if plan["kind"] != "plan" or result["kind"] != "result" or plan["id"] != result["id"] or plan["id"] in seen:
            raise ValueError("invalid roll sequence")
        seen.add(plan["id"])
        d20 = result["d20"]
        if type(d20) is not int or not 1 <= d20 <= 20 or result["total"] != d20 + plan["bonus"] or result["outcome"] != (plan["success"] if result["total"] >= plan["dc"] else plan["failure"]):
            raise ValueError("invalid roll calculation")
    return records

def append_record(stream, record, previous):
    payload = {**record, "prev": previous}
    entry = {**payload, "hash": digest(payload)}
    stream.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
    stream.flush()
    os.fsync(stream.fileno())
    return entry

def roll(root, event, question, dc, bonus, success, failure):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", event):
        raise ValueError("invalid event identifier")
    if not all(x.strip() for x in (question, success, failure)) or success == failure or not 1 + bonus < dc <= 20 + bonus:
        raise ValueError("provide two distinct possible outcomes")
    root = root.resolve()
    lock = root / ".lorebridge-roll.lock"
    try:
        lock.mkdir()
    except FileExistsError:
        raise ValueError("journal locked; investigate competing writer or interrupted process")
    try:
        path = root / "rolls.jsonl"
        if path.is_symlink() or path.resolve() != path.absolute():
            raise ValueError("journal must be a local regular file")
        records = read_ledger(path)
        plan = dict(kind="plan", id=event, question=question, dc=dc, bonus=bonus, success=success, failure=failure)
        for old, result in zip(records[::2], records[1::2]):
            if old["id"] == event:
                if {k:v for k,v in old.items() if k not in ("prev","hash")} != plan:
                    raise ValueError("event already has a different plan; no reroll")
                return result
        with path.open("a", encoding="utf-8", newline="\n") as stream:
            saved = append_record(stream, plan, records[-1]["hash"] if records else "0"*64)
            die = 1 + secrets.randbelow(20)
            total = die + bonus
            return append_record(stream, dict(kind="result", id=event, d20=die, total=total, outcome=success if total >= dc else failure), saved["hash"])
    finally:
        lock.rmdir()

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__ or "Local cross-agent project handoffs and optional RPG d20 journal")
    p.add_argument("--root", type=Path, default=Path("."))
    sub = p.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="Create a new context notes directory")
    init.add_argument("--name", required=True, help="Project display name")
    handoff = sub.add_parser("handoff", help="Create reviewable JSON package")
    handoff.add_argument("--profile", help="Explicit context profile (default: default)")
    handoff.add_argument("--output", type=Path, help="Write a new UTF-8 file (no overwrite)")
    check = sub.add_parser("check", help="Reject stale or conflicting handoff")
    check.add_argument("snapshot", type=Path)
    diff = sub.add_parser("diff", help="List changed documents without their contents")
    diff.add_argument("snapshot", type=Path)
    render = sub.add_parser("render", help="Render verified JSON as portable Markdown")
    render.add_argument("snapshot", type=Path)
    render.add_argument("--output", type=Path, help="Write a new UTF-8 file (no overwrite)")
    r = sub.add_parser("roll")
    r.add_argument("id")
    r.add_argument("--question", required=True)
    r.add_argument("--dc", type=int, required=True)
    r.add_argument("--bonus", type=int, default=0)
    r.add_argument("--success", required=True)
    r.add_argument("--failure", required=True)
    sub.add_parser("verify-rolls")
    args = p.parse_args(argv)
    try:
        if args.command == "init":
            result = init_project(args.root, args.name)
        elif args.command == "handoff":
            result = snapshot(args.root, args.profile)
        elif args.command in ("check", "diff"):
            old = load_snapshot(args.snapshot)
            current = snapshot(args.root, old.get("profile"))
            result = ({"current": verify_snapshot(old, current)} if args.command == "check"
                      else compare_snapshots(old, current))
        elif args.command == "render":
            # Emit UTF-8 explicitly even when Windows console defaults to a code page.
            data = render_markdown(load_snapshot(args.snapshot)).encode("utf-8")
            if args.output:
                with args.output.open("xb") as stream:
                    stream.write(data)
            else:
                sys.stdout.buffer.write(data)
            return 0
        elif args.command == "roll":
            result = roll(args.root, args.id, args.question, args.dc, args.bonus, args.success, args.failure)
        else:
            records = read_ledger(args.root.resolve() / "rolls.jsonl")
            result = {"events": len(records)//2, "tail": records[-1]["hash"] if records else None}
        output = json.dumps(result, indent=2, ensure_ascii=True)
        if args.command == "handoff" and args.output:
            with args.output.open("xb") as stream:
                stream.write((output + "\n").encode("utf-8"))
        else:
            print(output)
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())

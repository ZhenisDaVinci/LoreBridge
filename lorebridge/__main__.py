import argparse
import hashlib
import json
import os
import re
import secrets
import sys
from pathlib import Path

def stable(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

def digest(value):
    return hashlib.sha256(stable(value)).hexdigest()

def safe_file(root, relative):
    p = Path(relative)
    if p.is_absolute() or p.drive or not p.parts or any(x in ("..", ".") or x.startswith(".") for x in p.parts):
        raise ValueError("only ordinary relative paths are allowed")
    target = root.joinpath(p)
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError("path escapes campaign directory")
    for part in [target, *target.parents]:
        if part == root:
            break
        if part.is_symlink() or (hasattr(part, "is_junction") and part.is_junction()):
            raise ValueError("links are not accepted")
    if target.absolute() != target.resolve():
        raise ValueError("redirected paths are not accepted")
    if not target.is_file() or target.suffix.lower() != ".md":
        raise ValueError("allowlist entries must be existing Markdown files")
    return target

def snapshot(root):
    root = root.resolve()
    config = json.loads((root / "lorebridge.json").read_text(encoding="utf-8"))
    files = config["allow"]
    if not isinstance(files, list) or not files or not all(isinstance(x, str) for x in files):
        raise ValueError("allow must be a nonempty list of Markdown paths")
    names = [str(Path(f)).casefold() for f in files]
    if len(names) != len(set(names)):
        raise ValueError("duplicate allowlist entries")
    documents = []
    total = 0
    for relative in files:
        p = safe_file(root, relative)
        with p.open("rb") as stream:
            raw = stream.read(131073)
        total += len(raw)
        if len(raw) > 131072 or total > 524288:
            raise ValueError("handoff size limit exceeded: curate smaller files")
        documents.append({"path": Path(relative).as_posix(), "sha256": hashlib.sha256(raw).hexdigest(), "text": raw.decode("utf-8")})
    content = {"schema": 1, "campaign": config["campaign"], "documents": documents}
    return {"version": digest(content), **content}

def verify_snapshot(previous, current):
    version = previous["version"]
    if digest({k:v for k,v in previous.items() if k != "version"}) != version:
        raise ValueError("handoff fingerprint mismatch")
    if version != current["version"]:
        raise ValueError("stale handoff: generate a new snapshot before writing")
    return version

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
    p = argparse.ArgumentParser(description=__doc__ or "Local RPG state handoffs and d20 journal")
    p.add_argument("--root", type=Path, default=Path("."))
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("handoff")
    check = sub.add_parser("check")
    check.add_argument("snapshot", type=Path)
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
        if args.command == "handoff":
            result = snapshot(args.root)
        elif args.command == "check":
            old = json.loads(args.snapshot.read_text(encoding="utf-8-sig"))
            result = {"current": verify_snapshot(old, snapshot(args.root))}
        elif args.command == "roll":
            result = roll(args.root, args.id, args.question, args.dc, args.bonus, args.success, args.failure)
        else:
            records = read_ledger(args.root.resolve() / "rolls.jsonl")
            result = {"events": len(records)//2, "tail": records[-1]["hash"] if records else None}
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())

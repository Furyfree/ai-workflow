#!/usr/bin/env python3
"""Read old chats from T3 Code, Claude Code and Codex, read-only.

Usage: chats.py list [--limit N] [--all]
       chats.py show ID [--last N] [--max-chars N]
       chats.py search WORDS [--limit N] [--days N]
       chats.py agents ID
Standard library only. The stores are internal to the apps and may change.
"""

# pyright: reportExplicitAny=false, reportUnknownVariableType=false
# pyright: reportUnknownMemberType=false, reportUnknownArgumentType=false
# pyright: reportUnknownLambdaType=false
import argparse
import itertools
import json
import sqlite3
import sys
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

T3, CLAUDE, CODEX = "T3 Code", "Claude Code", "Codex"
DB = ".t3/userdata/statev2.sqlite"
TABLE = "orchestration_v2_projection_"
MESSAGES = "type in ('user_message', 'assistant_message')"
INJECTED = ("# AGENTS.md instructions", "<environment_context>", "<user_instr")
HEAD_LINES = 300
bad_lines = 0

type Record = dict[str, Any]
type Hit = tuple[datetime, Chat, str]


class Incompatible(Exception):
    pass


@dataclass(frozen=True)
class Chat:
    app: str
    id: str
    title: str
    model: str
    updated: datetime
    path: Path | None = None
    hidden: bool = False


@dataclass(frozen=True)
class Message:
    time: datetime
    role: str
    text: str


@dataclass(frozen=True)
class Agent:
    start: datetime
    end: datetime | None
    model: str
    status: str
    title: str


def warn(text: str) -> None:
    print(text, file=sys.stderr)


def one_line(text: str) -> str:
    return " ".join(text.split())


def when(text: str) -> datetime:
    return datetime.fromisoformat(text)


def stamp(time: datetime) -> str:
    return time.astimezone().strftime("%Y-%m-%d %H:%M")


@contextmanager
def guard(app: str) -> Generator[None]:
    """Turn a changed format into one clear error."""
    try:
        yield
    except (KeyError, TypeError, ValueError, sqlite3.Error) as error:
        raise Incompatible(f"{app}: unexpected format ({error!r})") from error


# T3 Code: one SQLite database, opened read-only.


def query(home: Path, sql: str, *args: object) -> list[tuple[Any, ...]]:
    path = home / DB
    if not path.exists():
        warn(f"{T3}: {path} not found, skipped")
        return []
    with guard(T3):
        con = sqlite3.connect(f"file:{quote(str(path))}?mode=ro", uri=True)
        con.create_function("fold", 1, lambda s: s.casefold(), deterministic=True)
        try:
            return con.execute(sql, args).fetchall()
        finally:
            con.close()


def t3_chats(home: Path) -> list[Chat]:
    rows = query(
        home,
        "select thread_id, title, provider_instance_id, updated_at,"
        " json_extract(payload_json, '$.modelSelection.model'),"
        " json_extract(payload_json, '$.lineage'),"
        " json_extract(payload_json, '$.lineage.parentThreadId')"
        f" from {TABLE}threads where deleted_at is null",
    )
    with guard(T3):
        if any(row[5] is None for row in rows):
            raise KeyError("lineage")
        return [
            Chat(
                T3, i, one_line(t), f"{p}:{m or '?'}", when(u), None, parent is not None
            )
            for i, t, p, u, m, _, parent in rows
        ]


def t3_messages(chat: Chat, home: Path) -> list[Message]:
    rows = query(
        home,
        "select type, coalesce(json_extract(payload_json, '$.startedAt'), updated_at),"
        f" json_extract(payload_json, '$.text') from {TABLE}turn_items"
        f" where thread_id = ? and {MESSAGES} order by ordinal",
        chat.id,
    )
    with guard(T3):
        return [Message(when(t), k.split("_")[0], text) for k, t, text in rows]


def t3_hits(home: Path, needle: str, cutoff: datetime | None) -> list[Hit]:
    rows = query(
        home,
        "select t.thread_id, t.title, i.updated_at, json_extract(i.payload_json, '$.text')"
        f" from {TABLE}turn_items i join {TABLE}threads t using (thread_id)"
        f" where i.{MESSAGES} and t.deleted_at is null and i.updated_at >= ?"
        " and json_extract(t.payload_json, '$.lineage.parentThreadId') is null"
        " and instr(fold(json_extract(i.payload_json, '$.text')), ?) > 0",
        cutoff.isoformat() if cutoff else "",
        needle,
    )
    with guard(T3):
        return [
            (when(u), Chat(T3, i, one_line(t), "", when(u)), text)
            for i, t, u, text in rows
        ]


def t3_agents(chat: Chat, home: Path) -> list[Agent]:
    rows = query(
        home,
        "select coalesce(started_at, updated_at), completed_at, provider,"
        " json_extract(payload_json, '$.model'), status,"
        f" json_extract(payload_json, '$.title') from {TABLE}subagents"
        " where thread_id = ? order by 1",
        chat.id,
    )
    with guard(T3):
        return [
            Agent(
                when(s), when(e) if e else None, f"{p}:{m}", st, one_line(title or "")
            )
            for s, e, p, m, st, title in rows
        ]


# Claude Code and Codex: one JSON object per line; files can be hundreds of MB.


def parse(line: str) -> Record | None:
    global bad_lines
    try:
        record = json.loads(line)
    except ValueError:
        if line.strip() and line.endswith("\n"):  # no newline: still being written
            bad_lines += 1
        return None
    return record if isinstance(record, dict) else None


def head(path: Path) -> Iterator[Record]:
    with path.open(encoding="utf-8", errors="replace") as file:
        for line in itertools.islice(file, HEAD_LINES):
            if record := parse(line):
                yield record


def tail(path: Path, size: int) -> list[Record]:
    """Records in the last `size` bytes."""
    total = path.stat().st_size
    with path.open("rb") as file:
        file.seek(max(0, total - size))
        parts = file.read().decode("utf-8", "replace").split("\n")
    lines = [part + "\n" for part in parts[:-1]] + parts[-1:]
    if total > size:
        lines = lines[1:]  # the first line is cut off
    return [r for line in lines if (r := parse(line))]


def message(app: str, record: Record) -> Message | None:
    """The chat text of one line, or None for tool output and injected text."""
    role: Any
    body: Any
    if app == CLAUDE:
        role, body = record.get("type"), (record.get("message") or {}).get("content")
        if role not in ("user", "assistant") or any(
            record.get(f) for f in ("isMeta", "isCompactSummary", "isSidechain")
        ):
            return None
        if isinstance(body, list):  # tool calls and results are other block types
            body = "\n".join(b.get("text", "") for b in body if b["type"] == "text")
    else:
        item = record.get("payload") or {}
        role, body = item.get("role"), item.get("content")
        if record.get("type") != "response_item" or item.get("type") != "message":
            return None
        if role not in ("user", "assistant"):
            return None
        kinds = ("input_text", "output_text")
        body = "".join(b.get("text", "") for b in body if b["type"] in kinds)
    if not isinstance(body, str) or not body.strip() or body.startswith(INJECTED):
        return None
    return Message(when(record["timestamp"]), role, body)


def file_chat(path: Path, app: str) -> Chat | None:
    title: Any = None
    first: Any = None
    model: Any = None
    ident = path.stem
    updated = datetime.fromtimestamp(path.stat().st_mtime, UTC)
    with guard(app):
        records = head(path)
        if app == CODEX:
            meta = next(records, None)
            if meta is None:
                return None
            if meta["type"] != "session_meta":
                raise KeyError("session_meta")
            ident = meta["payload"]["id"]
            if meta["payload"]["originator"] == "T3 Code":
                return None
        for record in records:
            if record.get("entrypoint") == "t3-code":
                return None  # already in T3's database
            if record.get("type") == "custom-title":
                title = record["customTitle"]
            model = model or (record.get("message") or record.get("payload") or {}).get(
                "model"
            )
            if (m := message(app, record)) and m.role == "user":
                if not m.text.startswith("<"):  # slash commands make poor titles
                    first = first or m.text
        if app == CLAUDE:  # the newest title is near the end
            for record in tail(path, 1 << 16):
                if record.get("type") == "custom-title":
                    title = record["customTitle"]
    title = one_line(title or first or "(no messages)")[:80]
    return Chat(app, ident, title, model or "?", updated, path)


def file_chats(home: Path, app: str) -> list[Chat]:
    root, pattern = home / ".claude/projects", "*/*.jsonl"
    if app == CODEX:
        root, pattern = home / ".codex/sessions", "*/*/*/rollout-*.jsonl"
    if not root.is_dir():
        warn(f"{app}: {root} not found, skipped")
        return []
    return [c for path in root.glob(pattern) if (c := file_chat(path, app))]


def file_messages(chat: Chat) -> list[Message]:
    assert chat.path
    with chat.path.open(encoding="utf-8", errors="replace") as file, guard(chat.app):
        records = (r for line in file if (r := parse(line)))
        return [m for r in records if (m := message(chat.app, r))]


def file_hits(chat: Chat, needle: str, cutoff: datetime | None) -> list[Hit]:
    assert chat.path
    hits: list[Hit] = []
    if cutoff and chat.updated < cutoff:
        return hits
    with chat.path.open(encoding="utf-8", errors="replace") as file, guard(chat.app):
        for line in file:  # cheap text test first: most lines are not messages
            if needle in line.casefold() and (record := parse(line)):
                m = message(chat.app, record)
                if (
                    m
                    and needle in m.text.casefold()
                    and (not cutoff or m.time >= cutoff)
                ):
                    hits.append((m.time, chat, m.text))
    return hits


def claude_agents(chat: Chat) -> list[Agent]:
    assert chat.path
    agents: list[Agent] = []
    for path in (chat.path.with_suffix("") / "subagents").glob("agent-*.jsonl"):
        meta_path = path.with_suffix(".meta.json")
        with guard(CLAUDE):
            meta: dict[str, Any] = {}
            if meta_path.exists():
                meta = json.loads(meta_path.read_text())
            records = itertools.chain(head(path), tail(path, 1 << 16))
            times = sorted(when(r["timestamp"]) for r in records if "timestamp" in r)
            done = "finished" if meta.get("finished") else "unfinished"
            title = one_line(meta.get("description", ""))
            agents.append(
                Agent(times[0], times[-1], meta.get("model", "?"), done, title)
            )
    return sorted(agents, key=lambda a: a.start)


# Commands


def load(home: Path) -> tuple[list[Chat], bool]:
    """Every chat, newest first. Sources that fail are reported and skipped."""
    chats: list[Chat] = []
    failed = False
    reads: list[Callable[[Path], list[Chat]]] = [
        t3_chats,
        lambda h: file_chats(h, CLAUDE),
        lambda h: file_chats(h, CODEX),
    ]
    for read in reads:
        try:
            chats += read(home)
        except Incompatible as error:
            warn(f"{error}. chats.py needs an update.")
            failed = True
    return sorted(chats, key=lambda c: c.updated, reverse=True), failed


def row(c: Chat) -> str:
    return f"{stamp(c.updated)}  {c.app:<11}  {c.model:<26}  {c.title:<60}  {c.id}"


def pick(chats: list[Chat], ident: str) -> Chat | None:
    part = [c for c in chats if ident.casefold() in c.id.casefold()]
    # a subagent's thread ID contains its parent's ID: prefer the user's own chats
    found = [c for c in part if c.id == ident] or [c for c in part if not c.hidden]
    found = found or part
    if len(found) != 1:
        warn(
            f"{len(found)} chats match '{ident}':"
            if found
            else f"No chat matches '{ident}'."
        )
        for c in found[:20]:
            warn(row(c))
        return None
    return found[0]


def show(chat: Chat, home: Path, last: int, max_chars: int) -> None:
    everything = t3_messages(chat, home) if chat.app == T3 else file_messages(chat)
    shown = everything[len(everything) - last :]
    before = len(everything) - len(shown)
    print(f"{chat.title}\n{chat.app}, {chat.model}, {chat.id}")
    if not shown:
        print(
            "No recognised messages. If the chat is not empty, the format may have changed."
        )
    elif before:
        print(f"[{before} earlier messages left out]")
    for m in shown:
        text = m.text
        if len(text) > max_chars:
            text = (
                f"{text[:max_chars]}\n[... {len(text) - max_chars} more characters cut]"
            )
        print(f"\n[{stamp(m.time)}] {m.role}:\n{text}")


def search(home: Path, words: str, limit: int, days: int | None) -> bool:
    global bad_lines
    needle = words.casefold()
    cutoff = datetime.now(UTC) - timedelta(days=days) if days else None
    chats, failed = load(home)
    bad_lines = 0  # the scan below reads the same lines again
    hits: list[Hit] = []
    try:
        hits += t3_hits(home, needle, cutoff)
        for chat in chats:
            hits += file_hits(chat, needle, cutoff) if chat.path else []
    except Incompatible as error:
        warn(f"{error}. chats.py needs an update.")
        failed = True
    for time, chat, text in sorted(hits, key=lambda h: h[0], reverse=True)[:limit]:
        at = text.casefold().find(needle)
        snippet = one_line(text[max(0, at - 40) : at + len(needle) + 60])
        print(f"{stamp(time)}  {chat.title}  {chat.id}\n    ...{snippet}...")
    return failed


def agents(chat: Chat, home: Path) -> None:
    if chat.app == CODEX:
        print("Codex does not store subagents in its session files.")
        return
    found = t3_agents(chat, home) if chat.app == T3 else claude_agents(chat)
    now = datetime.now(UTC)
    for a in found:
        seconds = int(((a.end or now) - a.start).total_seconds())
        end = f"{a.end.astimezone():%H:%M:%S}" if a.end else "running "
        print(
            f"{a.start.astimezone():%m-%d %H:%M:%S}  {end}  "
            f"{seconds // 60}m{seconds % 60:02d}s  {a.model}  {a.status}  {a.title}"
        )
    overlapping = sum(
        any(
            o is not a and a.start < (o.end or now) and o.start < (a.end or now)
            for o in found
        )
        for a in found
    )
    print(
        f"{len(found)} subagents: {overlapping} overlapped with another, "
        f"{len(found) - overlapping} ran alone."
    )


def main(argv: list[str] | None = None, home: Path | None = None) -> int:
    global bad_lines
    bad_lines = 0
    home = home or Path.home()
    cli = argparse.ArgumentParser(description="Read old chats, read-only.")
    sub = cli.add_subparsers(dest="command", required=True)
    p = sub.add_parser("list", help="newest chats first")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--all", action="store_true", help="include subagent threads")
    p = sub.add_parser("show", help="print messages")
    p.add_argument("id")
    p.add_argument("--last", type=int, default=20)
    p.add_argument("--max-chars", type=int, default=2000)
    p = sub.add_parser("search", help="plain-text search in all messages")
    p.add_argument("words", nargs="+")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--days", type=int)
    p = sub.add_parser("agents", help="subagents a chat started")
    p.add_argument("id")
    args = cli.parse_args(argv)
    failed = False
    try:
        if args.command == "search":
            failed = search(home, " ".join(args.words), args.limit, args.days)
        else:
            chats, failed = load(home)
            if args.command == "list":
                for c in [c for c in chats if args.all or not c.hidden][: args.limit]:
                    print(row(c))
            elif chat := pick(chats, args.id):
                bad_lines = 0  # only lines of this chat matter now
                if args.command == "show":
                    show(chat, home, args.last, args.max_chars)
                else:
                    agents(chat, home)
            else:
                return 1
    except Incompatible as error:
        warn(f"{error}. chats.py needs an update.")
        return 1
    if bad_lines:
        warn(f"{bad_lines} lines could not be read as JSON and were skipped.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

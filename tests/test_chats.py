"""Check the chat reader against a made-up home folder, never the real chats."""

import importlib.util
import io
import json
import sqlite3
import tempfile
import unittest
from collections.abc import Sequence
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, datetime, timedelta
from functools import cached_property
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "skills" / "chats" / "chats.py"
spec = importlib.util.spec_from_file_location("chats", SCRIPT)
assert spec and spec.loader
chats = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chats)

NOW = datetime.now(UTC).replace(microsecond=0)


def iso(minutes: float) -> str:
    return (NOW + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def write_jsonl(path: Path, lines: Sequence[object], tail: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{json.dumps(x)}\n" for x in lines) + tail)


def claude_lines(entrypoint: str, texts: list[str]) -> list[object]:
    lines: list[object] = [{"type": "permission-mode"}]
    for n, text in enumerate(texts):
        role = "user" if n % 2 == 0 else "assistant"
        lines.append(
            {
                "type": role,
                "entrypoint": entrypoint,
                "timestamp": iso(-60 + n),
                "message": {"role": role, "content": [{"type": "text", "text": text}]},
            }
        )
        lines.append(  # tool results and thinking are not chat text
            {
                "type": "user",
                "timestamp": iso(-60 + n),
                "message": {"content": [{"type": "tool_result", "content": text}]},
            }
        )
    return lines


class Home:
    """A temporary home folder with the three stores."""

    path: Path

    def __init__(self, directory: str) -> None:
        self.path = Path(directory)

    def t3(self, threads: list[dict[str, str]], extra_column: bool = True) -> None:
        db = self.path / chats.DB
        db.parent.mkdir(parents=True)
        con = sqlite3.connect(db)
        provider = ", provider_instance_id TEXT" if extra_column else ""
        con.execute(
            "create table orchestration_v2_projection_threads (thread_id TEXT,"
            f" title TEXT, updated_at TEXT, deleted_at TEXT, payload_json TEXT{provider})"
        )
        con.execute(
            "create table orchestration_v2_projection_turn_items (thread_id TEXT,"
            " ordinal INTEGER, type TEXT, updated_at TEXT, payload_json TEXT)"
        )
        con.execute(
            "create table orchestration_v2_projection_subagents (thread_id TEXT,"
            " provider TEXT, status TEXT, started_at TEXT, completed_at TEXT,"
            " updated_at TEXT, payload_json TEXT)"
        )
        for n, thread in enumerate(threads):
            payload = {
                "lineage": {"parentThreadId": thread.get("parent")},
                "createdBy": thread.get("by", "user"),
                "modelSelection": {"model": "m1"},
            }
            values = [thread["id"], thread["title"], iso(-n), None, json.dumps(payload)]
            marks = "?, ?, ?, ?, ?"
            if extra_column:
                values.append("claudeAgent")
                marks += ", ?"
            con.execute(
                f"insert into orchestration_v2_projection_threads values ({marks})",
                values,
            )
            for k, text in enumerate(thread.get("messages", "").split("|")):
                if text:
                    kind = "user_message" if k % 2 == 0 else "assistant_message"
                    con.execute(
                        "insert into orchestration_v2_projection_turn_items values (?, ?, ?, ?, ?)",
                        (thread["id"], k, kind, iso(-n), json.dumps({"text": text})),
                    )
        con.commit()
        con.close()

    def subagents(self, thread: str, spans: list[tuple[float, float | None]]) -> None:
        con = sqlite3.connect(self.path / chats.DB)
        for n, (start, end) in enumerate(spans):
            con.execute(
                "insert into orchestration_v2_projection_subagents values (?, ?, ?, ?, ?, ?, ?)",
                (
                    thread,
                    "codex",
                    "completed" if end is not None else "running",
                    iso(start),
                    iso(end) if end is not None else None,
                    iso(0),
                    json.dumps({"title": f"agent {n}", "model": "g1"}),
                ),
            )
        con.commit()
        con.close()

    def claude(self, name: str, lines: list[object], tail: str = "") -> Path:
        path = self.path / ".claude" / "projects" / "-p" / f"{name}.jsonl"
        write_jsonl(path, lines, tail)
        return path

    def codex(self, name: str, originator: str, texts: list[str]) -> None:
        lines: list[object] = [
            {
                "type": "session_meta",
                "timestamp": iso(-30),
                "payload": {"id": name, "originator": originator},
            },
            {
                "type": "response_item",
                "timestamp": iso(-30),
                "payload": {
                    "type": "message",
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": "# AGENTS.md instructions for x"}
                    ],
                },
            },
        ]
        for n, text in enumerate(texts):
            role = "user" if n % 2 == 0 else "assistant"
            kind = "input_text" if role == "user" else "output_text"
            lines.append(
                {
                    "type": "response_item",
                    "timestamp": iso(-29 + n),
                    "payload": {
                        "type": "message",
                        "role": role,
                        "content": [{"type": kind, "text": text}],
                    },
                }
            )
            lines.append(  # the same text again as an event: must not print twice
                {
                    "type": "event_msg",
                    "timestamp": iso(-29 + n),
                    "payload": {"type": "agent_message", "message": text},
                }
            )
        write_jsonl(
            self.path / ".codex/sessions/2026/12/01" / f"rollout-{name}.jsonl", lines
        )


def run(home: Home, *args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = chats.main(list(args), home=home.path)
    return code, out.getvalue(), err.getvalue()


class ChatReader(unittest.TestCase):
    @cached_property
    def home(self) -> Home:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return Home(directory.name)

    def test_apps_owned_by_t3_are_not_listed_twice(self) -> None:
        self.home.t3([{"id": "t3-thread", "title": "In T3", "messages": "hello"}])
        self.home.claude("c-own", claude_lines("t3-code", ["from t3"]))
        self.home.claude("c-cli", claude_lines("cli", ["plain claude chat"]))
        self.home.codex("x-own", "T3 Code", ["from t3"])
        self.home.codex("x-tui", "codex_exec", ["plain codex chat"])
        code, out, _ = run(self.home, "list")
        self.assertEqual(code, 0)
        listed = [line.split()[-1] for line in out.splitlines()]
        self.assertCountEqual(listed, ["t3-thread", "c-cli", "x-tui"])

    def test_subagent_threads_need_all(self) -> None:
        self.home.t3(
            [
                {"id": "parent", "title": "Mine"},
                {"id": "child-of-parent", "title": "Helper", "parent": "parent"},
            ]
        )
        self.assertNotIn("child-of-parent", run(self.home, "list")[1])
        self.assertIn("child-of-parent", run(self.home, "list", "--all")[1])

    def test_agent_created_thread_without_parent_is_the_users_own(self) -> None:
        self.home.t3(
            [
                {
                    "id": "launched",
                    "title": "Launched",
                    "by": "agent",
                    "messages": "needle",
                },
                {
                    "id": "child",
                    "title": "Child",
                    "parent": "launched",
                    "messages": "needle",
                },
            ]
        )
        self.assertIn("launched", run(self.home, "list")[1])
        self.assertNotIn("child", run(self.home, "list")[1])
        found = run(self.home, "search", "needle")[1]
        self.assertIn("Launched", found)
        self.assertNotIn("Child", found)

    def test_search_treats_percent_and_underscore_literally(self) -> None:
        self.home.t3(
            [
                {"id": "a", "title": "Literal", "messages": "it is 100% done|a_b"},
                {"id": "b", "title": "Other", "messages": "it is 1000 done|axb"},
            ]
        )
        self.home.claude("c1", claude_lines("cli", ["claude says 100% too", "axb"]))
        _, out, _ = run(self.home, "search", "100%")
        self.assertIn("Literal", out)
        self.assertNotIn("Other", out)
        self.assertEqual(out.count("\n    ..."), 2)  # one T3 hit, one Claude hit
        _, out, _ = run(self.home, "search", "a_b")
        self.assertIn("Literal", out)
        self.assertNotIn("Other", out)

    def test_search_is_case_insensitive(self) -> None:
        self.home.t3([{"id": "a", "title": "Doc", "messages": "Der er ÆBLER her"}])
        self.assertIn("Doc", run(self.home, "search", "æbler")[1])

    def test_agents_counts_overlapping_sequential_and_running(self) -> None:
        self.home.t3([{"id": "parent", "title": "Mine"}])
        self.home.subagents("parent", [(0, 10), (5, 15), (15, 20), (30, None)])
        code, out, _ = run(self.home, "agents", "parent")
        self.assertEqual(code, 0)
        self.assertIn("4 subagents: 2 overlapped with another, 2 ran alone.", out)
        self.assertIn("running", out)

    def test_agents_reads_claude_subagent_files(self) -> None:
        path = self.home.claude("c1", claude_lines("cli", ["hi"]))
        folder = path.with_suffix("") / "subagents"
        for name, span in {"a1": (0, 10), "a2": (5, 15)}.items():
            lines = [{"timestamp": iso(span[0])}, {"timestamp": iso(span[1])}]
            write_jsonl(folder / f"agent-{name}.jsonl", lines)
            meta = {"description": name, "model": "sonnet", "finished": True}
            (folder / f"agent-{name}.meta.json").write_text(json.dumps(meta))
        _, out, _ = run(self.home, "agents", "c1")
        self.assertIn("2 subagents: 2 overlapped with another, 0 ran alone.", out)

    def test_agents_says_codex_has_none(self) -> None:
        self.home.codex("x1", "codex_exec", ["hi"])
        code, out, _ = run(self.home, "agents", "x1")
        self.assertEqual(code, 0)
        self.assertIn("does not store subagents", out)

    def test_ambiguous_id_part_is_refused(self) -> None:
        self.home.t3([{"id": "abc-1", "title": "One"}, {"id": "abc-2", "title": "Two"}])
        code, out, err = run(self.home, "show", "abc")
        self.assertNotEqual(code, 0)
        self.assertEqual(out, "")
        self.assertIn("One", err)
        self.assertIn("Two", err)
        self.assertEqual(run(self.home, "show", "abc-1")[0], 0)

    def test_missing_column_is_a_clear_error(self) -> None:
        self.home.t3([{"id": "a", "title": "T3 chat"}], extra_column=False)
        self.home.claude("c1", claude_lines("cli", ["plain claude chat"]))
        code, out, err = run(self.home, "list")
        self.assertNotEqual(code, 0)
        self.assertIn("plain claude chat", out)  # other sources still listed
        self.assertIn("T3 Code", err)
        self.assertIn("provider_instance_id", err)
        self.assertIn("needs an update", err)
        code, _, err = run(self.home, "show", "a")
        self.assertNotEqual(code, 0)
        self.assertIn("T3 Code", err)

    def test_half_written_last_line_is_harmless(self) -> None:
        self.home.claude(
            "c1", claude_lines("cli", ["first", "second"]), tail='{"type": "assi'
        )
        code, out, err = run(self.home, "show", "c1")
        self.assertEqual(code, 0)
        self.assertNotIn("could not be read", err)
        self.assertIn("second", out)

    def test_broken_middle_line_is_counted(self) -> None:
        lines = claude_lines("cli", ["first", "second"])
        path = self.home.claude("c1", lines)
        path.write_text(
            path.read_text().replace('{"type": "user"', '{broken\n{"type": "user"', 1)
        )
        code, out, err = run(self.home, "show", "c1")
        self.assertEqual(code, 0)
        self.assertIn("second", out)
        self.assertIn("1 lines could not be read", err)

    def test_show_keeps_text_only_once_and_clips(self) -> None:
        self.home.codex("x1", "codex_exec", ["question", "an answer " * 50])
        _, out, _ = run(self.home, "show", "x1", "--max-chars", "20")
        self.assertEqual(out.count("user:"), 1)
        self.assertNotIn("AGENTS.md", out)
        self.assertIn("more characters cut", out)

    def test_show_reports_earlier_messages_left_out(self) -> None:
        self.home.t3([{"id": "a", "title": "Long", "messages": "one|two|three"}])
        _, out, _ = run(self.home, "show", "a", "--last", "1")
        self.assertIn("2 earlier messages left out", out)
        self.assertIn("three", out)
        self.assertNotIn("two", out)

    def test_file_without_recognised_messages_is_said_plainly(self) -> None:
        self.home.claude("c1", [{"type": "permission-mode"}, {"type": "summary"}])
        code, out, _ = run(self.home, "show", "c1")
        self.assertEqual(code, 0)
        self.assertIn("No recognised messages", out)

    def test_missing_stores_are_skipped_with_a_note(self) -> None:
        code, out, err = run(self.home, "list")
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertEqual(err.count("not found, skipped"), 3)


if __name__ == "__main__":
    unittest.main()

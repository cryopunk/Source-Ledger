"""Synthetic CLI tests: temporary files, reserved example domains, no network."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "source-ledger"
URL = "https://example.org/article"


class CLITest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ledger = self.root / "ledger.json"
        self.artifact = self.root / "snapshot.txt"
        self.artifact.write_bytes(b"synthetic evidence\n")

    def cli(self, *args, ledger=None, status=0, input=None):
        r = subprocess.run([str(CLI), "--ledger", str(ledger or self.ledger), *args],
                           text=True, input=input, capture_output=True, timeout=10)
        self.assertEqual(r.returncode, status, r.stderr + r.stdout)
        return r.stdout

    def init(self):
        self.cli("init")

    def record(self, with_file=True, extra=()):
        args = ["record", "--url", URL, *extra]
        if with_file:
            args += ["--file", str(self.artifact)]
        return self.cli(*args)

    def test_private_no_clobber_initialization(self):
        self.init()
        self.assertEqual(stat.S_IMODE(self.ledger.stat().st_mode), 0o600)
        before = self.ledger.read_bytes()
        self.cli("init", status=2)
        self.assertEqual(before, self.ledger.read_bytes())
        self.assertEqual(stat.S_IMODE((self.root / "ledger.json.lock").stat().st_mode), 0o600)

    def test_record_digest_timestamp_note_path_redaction(self):
        self.init()
        self.record(extra=("--observed-at", "2026-12-20T14:05:00+02:00", "--note", "Synthetic observation"))
        report = json.loads(self.cli("export"))
        row = report["entries"][0]
        self.assertEqual(row["id"], 1)
        self.assertEqual(row["observed_at"], "2026-12-20T12:05:00Z")
        self.assertRegex(row["recorded_at"], r"T\d\d:\d\d:\d\dZ$")
        self.assertEqual(row["note"], "Synthetic observation")
        self.assertEqual(row["file"]["sha256"], hashlib.sha256(self.artifact.read_bytes()).hexdigest())
        self.assertEqual(row["file"]["size"], self.artifact.stat().st_size)
        self.assertNotIn("path", row["file"])
        self.assertEqual(json.loads(self.cli("export", "--include-paths"))["entries"][0]["file"]["path"],
                         str(self.artifact.resolve()))
        self.assertIn("do not establish truth", report["caveat"])

    def test_verify_match_changed_missing_alternate(self):
        self.init()
        self.record()
        original = self.artifact.read_bytes()
        r = json.loads(self.cli("verify"))
        self.assertEqual(r["checks"][0]["status"], "match")
        self.artifact.write_bytes(b"changed")
        r = json.loads(self.cli("verify", status=1))
        self.assertEqual(r["checks"][0]["status"], "mismatch")
        self.artifact.unlink()
        r = json.loads(self.cli("verify", status=1))
        self.assertEqual(r["checks"][0]["status"], "missing_or_unreadable")
        alt = self.root / "copy.txt"
        alt.write_bytes(original)
        self.assertEqual(json.loads(self.cli("verify", "--id", "1", "--file", str(alt)))["checks"][0]["status"],
                         "match")
        self.cli("verify", "--file", str(alt), status=2)

    def test_url_only_not_integrity_confirmation(self):
        self.init()
        self.record(with_file=False)
        self.assertEqual(json.loads(self.cli("verify", status=1))["checks"][0]["status"], "no_file_hash")
        self.record()
        r = json.loads(self.cli("verify"))
        self.assertEqual([x["status"] for x in r["checks"]], ["no_file_hash", "match"])

    def test_invalid_url_time_and_self_are_nonmutating(self):
        self.init()
        old = self.ledger.read_bytes()
        for url in ("file:///tmp/a", "https://user:pw@example.org/path", "https://", "https://example.org/a b"):
            self.cli("record", "--url", url, status=2)
        self.cli("record", "--url", URL, "--observed-at", "2026-12-20T14:00:00", status=2)
        self.cli("record", "--url", URL, "--file", str(self.ledger), status=2)
        self.assertEqual(self.ledger.read_bytes(), old)

    def test_private_note_stdin_markdown_escaped(self):
        self.init()
        payload = "<script>alert(1)</script>\n" + "`" * 9 + "\n# fake heading"
        self.cli("record", "--url", URL, "--note-stdin", input=payload)
        result = self.cli("export", "--format", "markdown")
        self.assertIn("`" * 10 + "json\n", result)
        self.assertIn("## Entry 1", result)
        self.assertIn("Private report", result)
        self.assertNotIn("\n# fake heading", result)
        self.assertEqual(json.loads(self.cli("export"))["entries"][0]["note"], payload)

    def test_bad_ledger_permissions_and_symlink_refused(self):
        self.init()
        self.ledger.chmod(0o644)
        self.cli("export", status=2)
        self.ledger.chmod(0o600)
        link = self.root / "alias.json"
        link.symlink_to(self.ledger)
        self.cli("export", ledger=link, status=2)
        public = self.root / "public"
        public.mkdir(mode=0o755)
        self.cli("init", ledger=public / "new.json", status=2)

    def test_concurrent_record_ids_remain_sequential(self):
        self.init()
        procs = [subprocess.Popen([str(CLI), "--ledger", str(self.ledger), "record", "--url",
                                  f"{URL}/{i}"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                 for i in range(6)]
        for p in procs:
            out, err = p.communicate(timeout=10)
            self.assertEqual(p.returncode, 0, out + err)
        entries = json.loads(self.cli("export"))["entries"]
        self.assertEqual([x["id"] for x in entries], list(range(1, 7)))
        self.assertEqual({x["url"] for x in entries}, {f"{URL}/{i}" for i in range(6)})

    def test_refuse_broken_schema_and_nonregular_file(self):
        self.init()
        self.ledger.write_text('{"schema":1,"entries":[{"id":9}]}')
        self.cli("export", status=2)
        self.ledger.write_text('{"schema":1,"entries":[]}')
        self.cli("record", "--url", URL, "--file", str(self.root), status=2)
        self.assertEqual(json.loads(self.cli("export"))["entries"], [])

    def test_filter_entry_by_id(self):
        self.init()
        self.record(False)
        self.record()
        self.assertEqual([row["id"] for row in json.loads(self.cli("export", "--id", "2"))["entries"]], [2])
        self.cli("export", "--id", "0", status=2)
        self.cli("verify", "--id", "3", status=2)


if __name__ == "__main__":
    unittest.main()

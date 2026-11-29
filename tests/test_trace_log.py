# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 ReBotCoft

import logging
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

import support

support.install_uno_stubs()

ROOT = Path(__file__).resolve().parents[1]
TOOLS = str(ROOT / "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import read_log

from sdbc_pysqlite import logger

LINE = re.compile(r"^(?P<time>[^|]+) \| (?P<level>\w+) \| (?P<code>[0-9a-f]*) \| (?P<label>[^|]+) \| (?P<message>.*)$")


def make_class(name, methods):
    cls = type(name, (), methods)
    cls.__module__ = "sdbc_pysqlite.sdbc.fake"
    return logger.traced(cls)


class TraceCase(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.path = os.path.join(self._dir.name, "t.log")
        self.handler = logger._Handler(self.path, when="midnight", backupCount=1, encoding="utf-8", delay=True)
        self.handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(code)s | %(label)s | %(message)s"))
        self.saved = dict(logger._state)
        self.saved_level = logger._logger.level
        logger._logger.addHandler(self.handler)
        logger._logger.setLevel(logger.TRACE)
        logger._state["trace"] = True

    def tearDown(self):
        logger._logger.removeHandler(self.handler)
        self.handler.close()
        logger._logger.setLevel(self.saved_level)
        logger._state.update(self.saved)

    def lines(self):
        self.handler.flush()
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8") as handle:
            return read_log.parse(handle)


class TraceTests(TraceCase):
    def test_call_and_returned_value_are_two_lines_with_the_object_number(self):
        Thing = make_class("Thing", {"double": lambda self, x: x * 2})
        thing = Thing()
        self.assertEqual(thing.double(21), 42)
        lines = self.lines()
        self.assertEqual([line["message"] for line in lines], ["(21)", "-> 42"])
        number = thing._log_number
        for line in lines:
            self.assertEqual(line["label"].strip(), "sdbc.fake.Thing#%d.double" % number)

    def test_each_object_has_its_own_number_and_keeps_it(self):
        Thing = make_class("Thing", {"ping": lambda self: 1})
        a, b = Thing(), Thing()
        a.ping()
        b.ping()
        a.ping()
        labels = [line["label"].strip() for line in self.lines() if line["message"] == "()"]
        self.assertNotEqual(labels[0], labels[1])
        self.assertEqual(labels[0], labels[2])

    def test_returned_driver_object_is_shown_with_its_number(self):
        Child = make_class("Child", {"name": lambda self: "x"})
        Parent = make_class("Parent", {"make": lambda self: Child()})
        child = Parent().make()
        message = [line["message"] for line in self.lines() if line["message"].startswith("->")][0]
        self.assertEqual(message, "-> <Child#%d>" % child._log_number)
        child.name()
        self.assertIn("Child#%d.name" % child._log_number, [line["label"].strip().split(".", 2)[-1]
                                                            for line in self.lines()][-1])

    def test_static_and_class_methods_are_not_traced_and_still_work(self):
        Thing = make_class("Thing", {"find": staticmethod(lambda url: url.upper()),
                                     "make": classmethod(lambda cls, x: x + 1),
                                     "ping": lambda self: 1})
        self.assertEqual(Thing.find("abc"), "ABC")
        self.assertEqual(Thing().find("abc"), "ABC")
        self.assertEqual(Thing.make(1), 2)
        Thing().ping()
        labels = [line["label"].strip() for line in self.lines()]
        self.assertEqual(len(labels), 2)
        self.assertTrue(all(label.endswith(".ping") for label in labels))
        self.assertFalse(any("str#" in label for label in labels))

    def test_none_is_written_so_that_every_call_has_a_closing_line(self):
        Thing = make_class("Thing", {"nothing": lambda self: None})
        Thing().nothing()
        self.assertEqual([line["message"] for line in self.lines()], ["()", "-> None"])

    def test_calls_made_by_the_driver_to_itself_are_marked_and_the_depth_is_restored(self):
        Inner = make_class("Inner", {"value": lambda self: 5})
        Outer = make_class("Outer", {"run": lambda self, inner: inner.value() + 1})
        self.assertEqual(Outer().run(Inner()), 6)
        Inner().value()
        messages = [line["message"] for line in self.lines()]
        self.assertTrue(messages[0].startswith("("))
        self.assertEqual(messages[1:], ["~()", "~-> 5", "-> 6", "()", "-> 5"])

    def test_the_depth_is_restored_after_an_error(self):
        def boom(self):
            raise ValueError("boom")
        Thing = make_class("Thing2", {"boom": boom, "ok": lambda self: 1})
        with self.assertRaises(ValueError):
            Thing().boom()
        Thing().ok()
        self.assertEqual([line["message"] for line in self.lines()][-2:], ["()", "-> 1"])

    def test_a_property_set_argument_is_written_with_its_name(self):
        class Wrapper:
            def getPropertySetInfo(self):
                return None

            def getPropertyValue(self, name):
                return "nuova"

        cls = make_class("Box", {"append": lambda self, descriptor: None})
        cls().append(Wrapper())
        self.assertEqual(self.lines()[0]["message"], "(PropertySet(Name='nuova'))")

    def test_long_values_are_cut_and_binary_values_show_the_length(self):
        Thing = make_class("Thing", {"text": lambda self: "a" * 2000, "data": lambda self: b"\x00" * 7})
        thing = Thing()
        thing.text()
        thing.data()
        results = [line["message"] for line in self.lines() if line["message"].startswith("->")]
        self.assertEqual(len(results[0]), len("-> ") + 500 + len("..."))
        self.assertTrue(results[0].endswith("..."))
        self.assertEqual(results[1], "-> <bytes 7>")

    def test_trace_off_writes_nothing_and_returns_the_value(self):
        logger._state["trace"] = False
        Thing = make_class("Thing", {"double": lambda self, x: x * 2})
        self.assertEqual(Thing().double(4), 8)
        self.assertEqual(self.lines(), [])

    def test_unrepresentable_value_does_not_break_the_call(self):
        class Bad:
            def __repr__(self):
                raise RuntimeError("no")
        Thing = make_class("Thing", {"bad": lambda self: Bad()})
        self.assertIsInstance(Thing().bad(), Bad)
        self.assertEqual([line["message"] for line in self.lines()][-1], "-> <Bad>")

    def test_exception_closes_the_call_with_a_line_that_starts_with_two_exclamation_marks(self):
        def fail(self):
            raise ValueError("boom")
        Thing = make_class("Thing", {"fail": fail})
        with self.assertRaises(ValueError):
            Thing().fail()
        lines = self.lines()
        self.assertEqual([line["level"] for line in lines], ["TRACE", "ERROR", "TRACE"])
        self.assertEqual(lines[-1]["message"], "!! ValueError: boom")
        self.assertNotIn("\n", lines[-1]["message"])


class EveryDriverMethodIsTracedTests(unittest.TestCase):

    def test_public_methods_of_driver_objects_are_wrapped(self):
        import importlib
        import pkgutil
        import sdbc_pysqlite.sdbc as sdbc_package
        import sdbc_pysqlite.sdbcx as sdbcx_package
        missing = []
        for package in (sdbc_package, sdbcx_package):
            for info in pkgutil.iter_modules(package.__path__):
                module = importlib.import_module("%s.%s" % (package.__name__, info.name))
                for name, cls in vars(module).items():
                    if not isinstance(cls, type) or cls.__module__ != module.__name__:
                        continue
                    for method, member in vars(cls).items():
                        if not method.startswith("_") and callable(member) and not hasattr(member, "__wrapped__"):
                            missing.append("%s.%s.%s" % (module.__name__, name, method))
        self.assertEqual(missing, [])


class SessionStartTests(unittest.TestCase):
    def test_session_line_is_written_once_per_process_when_trace_is_on(self):
        from test_uno_layer import make_context
        with tempfile.TemporaryDirectory() as folder:
            saved = dict(logger._state)
            logger._state["session_pid"] = None
            try:
                logger.configure(make_context(folder))
                logger.configure(make_context(folder))
                handler = logger._state["handler"]
                handler.flush()
                with open(os.path.join(folder, "sdbc-pysqlite.log"), encoding="utf-8") as handle:
                    text = handle.read()
            finally:
                handler = logger._state["handler"]
                if handler is not None:
                    logger._logger.removeHandler(handler)
                    handler.close()
                logger._state.update(saved)
        self.assertEqual(text.count("session start pid=%d" % os.getpid()), 1)


SAMPLE = """\
2026-11-28 10:00:00,000 | TRACE |  | logger.configure | session start pid=10
2026-11-28 10:00:01,000 | TRACE | aaaaaa | sdbc.connection.Connection#1.getMetaData | ()
2026-11-28 10:00:01,100 | TRACE | aaaaaa | sdbc.databasemetadata.DatabaseMetaData#2.getTypeInfo | ()
2026-11-28 10:00:01,200 | TRACE | aaaaaa | sdbc.databasemetadata.DatabaseMetaData#2.getTypeInfo | ()
2026-11-28 10:00:02,000 | MARK |  | harness | inserisco un record
2026-11-28 10:00:03,000 | TRACE | aaaaaa | sdbc.prepared.PreparedStatement#3.setInt | (1, 5)
2026-11-28 10:00:03,100 | TRACE | aaaaaa | sdbc.prepared.PreparedStatement#3.setInt | (1, 5)
2026-11-28 10:00:04,000 | MARK |  | harness | cancello il record
2026-11-28 10:00:05,000 | TRACE | aaaaaa | sdbc.prepared.PreparedStatement#3.executeUpdate | ()
2026-11-28 10:00:05,100 | TRACE | aaaaaa | sdbc.prepared.PreparedStatement#3.executeUpdate | ()
2026-11-28 11:00:00,000 | TRACE |  | logger.configure | session start pid=20
2026-11-28 11:00:01,000 | TRACE | bbbbbb | sdbc.connection.Connection#1.getMetaData | ()
"""


class ReadLogTests(unittest.TestCase):
    def entries(self):
        return read_log.parse(SAMPLE.splitlines())

    def test_sessions_are_split_at_the_start_lines(self):
        found = read_log.sessions(self.entries())
        self.assertEqual([len(s) for s in found], [10, 2])

    def test_marks_are_listed_in_order(self):
        self.assertEqual(read_log.marks(read_log.sessions(self.entries())[0]),
                         ["inserisco un record", "cancello il record"])

    def test_after_mark_stops_at_the_next_mark(self):
        chosen = read_log.after_mark(read_log.sessions(self.entries())[0], "inserisco un record")
        self.assertEqual(len(chosen), 3)
        self.assertEqual(chosen[0]["level"], "MARK")

    def test_metadata_noise_is_hidden_with_a_count_and_repeats_are_merged(self):
        lines = read_log.compact(read_log.sessions(self.entries())[0])
        self.assertIn("... 2 chiamate ai metadati nascoste", lines)
        self.assertTrue(any(line.endswith("(x 2)") and "setInt" in line for line in lines))
        self.assertFalse(any("getTypeInfo" in line for line in lines))

    def test_all_keeps_the_metadata_lines(self):
        lines = read_log.compact(read_log.sessions(self.entries())[0], hide_noise=False)
        self.assertTrue(any("getTypeInfo" in line and line.endswith("(x 2)") for line in lines))

    def test_main_prints_the_last_session_by_default(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "l.log")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(SAMPLE)
            import contextlib
            import io
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(read_log.main([path]), 0)
            self.assertIn("pid=20", out.getvalue())
            self.assertNotIn("pid=10", out.getvalue())
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(read_log.main([path, "--list"]), 0)
            self.assertIn("marcatore: cancello il record", out.getvalue())


if __name__ == "__main__":
    unittest.main()

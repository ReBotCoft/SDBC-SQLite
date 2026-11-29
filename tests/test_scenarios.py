# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 ReBotCoft

import gc
import os
import sys
import tempfile
import unittest
from pathlib import Path

import support

support.install_uno_stubs()

ROOT = Path(__file__).resolve().parents[1]
for extra in (str(ROOT / "tools"), str(ROOT / "tests" / "sandbox")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import read_log
import scenario_from_log
import scenario_runner as runner

from sdbc_pysqlite import logger
from sdbc_pysqlite.sdbc import driver as driver_module
from test_uno_layer import make_context

SCENARIOS = ROOT / "tests" / "sandbox" / "scenarios"


class DriverCase(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.dir = self._dir.name
        log_dir = os.path.join(self.dir, "log")
        os.makedirs(log_dir)
        self.driver = driver_module.Driver(make_context(log_dir, "en", Trace=False))
        self.addCleanup(self._close_log)
        self.addCleanup(gc.collect)

    def _close_log(self):
        handler = logger._state["handler"]
        if handler is not None:
            logger._logger.removeHandler(handler)
            handler.close()
        logger._state.update(file=None, days=None, handler=None)

    def connect(self, url):
        return self.driver.connect(url, ())

    def run_one(self, scenario):
        return runner.run_scenario(scenario, self.connect, self.dir, lambda url: self.driver)


class RunnerTests(DriverCase):
    BASE = {"id": "T-1", "title": "prova", "setup": ["CREATE TABLE t(a INTEGER, b TEXT)"]}

    def scenario(self, steps, **extra):
        data = dict(self.BASE, steps=steps)
        data.update(extra)
        return data

    def test_passing_scenario(self):
        result = self.run_one(self.scenario([
            ("conn", "prepareStatement", ["INSERT INTO t VALUES (?, ?)"], "<object>", "ps"),
            ("ps", "setInt", [1, 5], None),
            ("ps", "setString", [2, "x"], None),
            ("ps", "executeUpdate", [], 1),
        ]))
        self.assertTrue(result.ok, result.failures)
        self.assertEqual(result.steps, 4)

    def test_the_log_object_counts_the_lines_written_since_the_mark(self):
        result = self.run_one(self.scenario([
            ("log", "mark", [], None),
            ("conn", "createStatement", [], "<object>", "st"),
            ("st", "executeQuery", ["SELECT * FROM manca"], {"raises": 1}),
            ("log", "count", ["ERROR"], 1),
            ("log", "has", ["ERROR", "no such table: manca"], True),
            ("log", "has", ["WARNING", "no such table"], False),
            ("log", "mark", [], None),
            ("log", "count", ["ERROR"], 0),
        ]))
        self.assertTrue(result.ok, result.failures)

    def test_the_folder_object_gives_the_address_of_another_file(self):
        result = self.run_one(self.scenario([
            ("driver", "connect", ["$folder+manca.db3?CreateIfMissing=false", ()], {"raises": 50001}),
        ]))
        self.assertTrue(result.ok, result.failures)

    def test_url_options_are_added_to_the_address_of_the_database(self):
        seen = []

        def connect(url):
            seen.append(url)
            return self.driver.connect(url, ())

        scenario = self.scenario([("conn", "createStatement", [], "<object>")], url_options="AutoIncrementReuse=true")
        runner.run_scenario(scenario, connect, self.dir, lambda url: self.driver)
        self.assertTrue(seen[0].endswith("?CreateIfMissing=true&AutoIncrementReuse=true"), seen[0])

    def test_an_object_argument_is_passed_as_it_is(self):
        result = self.run_one(self.scenario([
            ("conn", "createStatement", [], "<object>", "st"),
            ("st", "getConnection", [], "$conn"),
        ]))
        self.assertTrue(result.ok, result.failures)

    def test_the_address_can_be_extended_in_an_argument_to_open_the_same_database_read_only(self):
        result = self.run_one(self.scenario([
            ("conn", "createStatement", [], "<object>", "st"),
            ("st", "executeUpdate", ["INSERT INTO t VALUES (1, 'a')"], 1),
            ("driver", "connect", ["$url+&ReadOnly=true", ()], "<object>", "ro"),
            ("ro", "createStatement", [], "<object>", "st2"),
            ("st2", "executeUpdate", ["INSERT INTO t VALUES (2, 'b')"], {"raises": "<any>"}),
            ("st2", "close", [], None),
            ("ro", "close", [], None),
        ]))
        self.assertTrue(result.ok, result.failures)

    DATE_SETUP = ["CREATE TABLE d (n INTEGER, x DATE)"]

    def test_dates_and_times_of_uno_are_arguments_and_expected_results(self):
        result = self.run_one(self.scenario([
            ("conn", "prepareStatement", ["INSERT INTO d VALUES (?, ?)"], "<object>", "ps"),
            ("ps", "setInt", [1, 5], None),
            ("ps", "setDate", [2, {"uno": "Date", "Year": 2026, "Month": 11, "Day": 28}], None),
            ("ps", "executeUpdate", [], 1),
            ("conn", "prepareStatement", ["SELECT x FROM d"], "<object>", "q"),
            ("q", "executeQuery", [], "<object>", "rs"),
            ("rs", "next", [], True),
            ("rs", "getDate", [1], {"uno": "Date", "Year": 2026, "Month": 11, "Day": 28}),
        ], setup=self.DATE_SETUP))
        self.assertTrue(result.ok, result.failures)

    def test_a_wrong_date_is_reported(self):
        result = self.run_one(self.scenario([
            ("conn", "prepareStatement", ["INSERT INTO d VALUES (?, ?)"], "<object>", "ps"),
            ("ps", "setInt", [1, 5], None),
            ("ps", "setDate", [2, {"uno": "Date", "Year": 2026, "Month": 11, "Day": 28}], None),
            ("ps", "executeUpdate", [], 1),
            ("conn", "prepareStatement", ["SELECT x FROM d"], "<object>", "q"),
            ("q", "executeQuery", [], "<object>", "rs"),
            ("rs", "next", [], True),
            ("rs", "getDate", [1], {"uno": "Date", "Year": 2020, "Month": 1, "Day": 1}),
        ], setup=self.DATE_SETUP))
        self.assertFalse(result.ok)

    def test_run_all_announces_each_scenario_when_it_starts_and_ends(self):
        path = os.path.join(self.dir, "x.py")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(repr({"id": "X-1", "title": "uno", "steps": [("conn", "createStatement", [], "<object>")]}).join(["SCENARIO = ", "\n"]))
        lines = []
        runner.run_all([path], self.connect, None, lambda url: self.driver, None, lines.append)
        self.assertEqual(len(lines), 2)
        self.assertIn("X-1", lines[0])
        self.assertIn("inizio", lines[0])
        self.assertIn("RIUSCITA", lines[1])

    def test_wrong_value_is_reported_with_the_step(self):
        result = self.run_one(self.scenario([
            ("conn", "createStatement", [], "<object>", "st"),
            ("st", "executeUpdate", ["INSERT INTO t VALUES (1, 'a')"], 2),
        ]))
        self.assertFalse(result.ok)
        self.assertIn("passo 2 st.executeUpdate", result.failures[0])
        self.assertIn("restituito 1, atteso 2", result.failures[0])

    def test_any_accepts_every_value_and_a_missing_expectation_too(self):
        result = self.run_one(self.scenario([
            ("conn", "createStatement", [], "<object>", "st"),
            ("st", "executeUpdate", ["INSERT INTO t VALUES (1, 'a')"], "<any>"),
            ("st", "close", []),
        ]))
        self.assertTrue(result.ok, result.failures)

    def test_expected_error_by_code(self):
        open_statement = ("conn", "createStatement", [], "<object>", "st")
        failing = ("st", "executeUpdate", ["SELEC 1"])
        result = self.run_one(self.scenario([open_statement, failing + ({"raises": "<any>"},)]))
        self.assertTrue(result.ok, result.failures)
        result = self.run_one(self.scenario([open_statement, failing + ({"raises": 99999},)]))
        self.assertFalse(result.ok)
        self.assertIn("errore", result.failures[0])

    def test_unexpected_error_fails_the_scenario(self):
        result = self.run_one(self.scenario([("conn", "createStatement", [], "<object>", "st"),
                                             ("st", "executeUpdate", ["SELEC 1"], 0)]))
        self.assertFalse(result.ok)
        self.assertIn("errore inatteso", result.failures[0])

    def test_error_expected_but_not_raised(self):
        result = self.run_one(self.scenario([("conn", "getMetaData", [], {"raises": "<any>"})]))
        self.assertIn("doveva sollevare un errore", result.failures[0])

    def test_unknown_object_stops_the_scenario(self):
        result = self.run_one(self.scenario([("nessuno", "close", []), ("conn", "close", [])]))
        self.assertFalse(result.ok)
        self.assertIn("sconosciuto", result.failures[0])
        self.assertEqual(len(result.failures), 1)

    def test_saved_objects_are_used_by_the_following_steps(self):
        result = self.run_one(self.scenario([
            ("conn", "createStatement", [], "<object>", "st"),
            ("st", "executeQuery", ["SELECT a FROM t"], "<object>", "rs"),
            ("rs", "next", [], False),
            ("rs", "getMetaData", [], "<object>", "md"),
            ("md", "getColumnCount", [], 1),
        ]))
        self.assertTrue(result.ok, result.failures)

    def test_bad_setup_is_reported(self):
        result = self.run_one(self.scenario([], setup=["CREATE TABL x"]))
        self.assertFalse(result.ok)
        self.assertTrue(result.failures[0].startswith("preparazione"))

    def test_bool_and_int_are_not_mixed_up(self):
        self.assertFalse(runner._matches(1, True))
        self.assertTrue(runner._matches(True, True))
        self.assertTrue(runner._matches(2, 2.0))
        self.assertTrue(runner._matches((1, "a"), [1, "a"]))
        self.assertFalse(runner._matches((1,), (1, 2)))

    def test_report_lists_failures_and_the_total(self):
        good = runner.Result("A", "uno", True, [], 3)
        bad = runner.Result("B", "due", False, ["passo 1 conn.x: male"], 1)
        text = runner.format_report([good, bad], ["Intestazione"])
        self.assertIn("RIUSCITA  A", text)
        self.assertIn("FALLITA   B", text)
        self.assertIn("    - passo 1 conn.x: male", text)
        self.assertIn("Scenari: 2, riusciti: 1, falliti: 1", text)
        self.assertTrue(text.startswith("Intestazione"))


class LoaderTests(unittest.TestCase):
    def write(self, text):
        folder = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        path = os.path.join(folder, "s.py")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def test_loads_literals_and_ignores_the_rest(self):
        path = self.write('"""doc"""\n# commento\nSCENARIO = {"id": "X", "title": "t", "steps": [("conn", "close", [])]}\n')
        self.assertEqual(runner.load_scenario(path)["id"], "X")

    def test_does_not_run_code(self):
        path = self.write('import os\nSCENARIO = {"id": os.getcwd(), "title": "t", "steps": []}\n')
        with self.assertRaises(ValueError):
            runner.load_scenario(path)

    def test_missing_scenario_and_bad_step(self):
        with self.assertRaises(ValueError):
            runner.load_scenario(self.write("X = 1\n"))
        with self.assertRaises(ValueError):
            runner.load_scenario(self.write('SCENARIO = {"id": "X", "title": "t", "steps": [("conn",)]}\n'))

    def test_real_scenarios_are_well_formed_and_have_unique_ids(self):
        paths = runner.find_scenarios(str(SCENARIOS))
        self.assertTrue(paths)
        ids = [runner.load_scenario(p)["id"] for p in paths]
        self.assertEqual(len(ids), len(set(ids)))


class RealScenarioTests(DriverCase):
    def test_every_real_scenario_passes_on_the_driver_in_this_process(self):
        results = runner.run_all(runner.find_scenarios(str(SCENARIOS)), self.connect, None, lambda url: self.driver,
                                 skip_office=True)
        failed = [(r.id, r.failures) for r in results if not r.ok]
        self.assertEqual(failed, [])


TRACE_LOG = """\
2026-11-28 13:00:00,001 | TRACE |  | logger.configure | session start pid=1
2026-11-28 13:00:01,000 | TRACE | aaaaaa | sdbc.connection.Connection#2.prepareStatement | ('INSERT INTO t VALUES (?, ?)')
2026-11-28 13:00:01,001 | TRACE | aaaaaa | sdbc.connection.Connection#2.getMetaData | ()
2026-11-28 13:00:01,002 | TRACE | aaaaaa | sdbc.connection.Connection#2.getMetaData | -> <DatabaseMetaData#3>
2026-11-28 13:00:01,003 | TRACE | aaaaaa | sdbc.connection.Connection#2.prepareStatement | -> <PreparedStatement#4>
2026-11-28 13:00:02,000 | TRACE | aaaaaa | sdbc.preparedstatement.PreparedStatement#4.setInt | (1, 5)
2026-11-28 13:00:02,001 | TRACE | aaaaaa | sdbc.preparedstatement.PreparedStatement#4.setInt | -> None
2026-11-28 13:00:03,000 | TRACE | aaaaaa | sdbc.preparedstatement.PreparedStatement#4.setObjectWithInfo | (2, '7.75', 2, 2)
2026-11-28 13:00:03,001 | TRACE | aaaaaa | sdbc.preparedstatement.PreparedStatement#4.setObjectWithInfo | -> None
2026-11-28 13:00:04,000 | TRACE | aaaaaa | sdbc.preparedstatement.PreparedStatement#4.executeUpdate | ()
2026-11-28 13:00:04,005 | TRACE | aaaaaa | sdbc.preparedstatement.PreparedStatement#4.executeUpdate | -> 1
2026-11-28 13:00:05,000 | TRACE | aaaaaa | sdbc.sdbcx.Table#9.getName | ()
2026-11-28 13:00:05,001 | TRACE | aaaaaa | sdbc.sdbcx.Table#9.getName | -> 'x'
2026-11-28 13:00:06,000 | TRACE | aaaaaa | sdbc.connection.Connection#2.prepareStatement | ('SELEC 1')
2026-11-28 13:00:06,001 | ERROR | aaaaaa | sdbc.connection.Connection.prepareStatement | syntax error
2026-11-28 13:00:06,002 | TRACE | aaaaaa | sdbc.connection.Connection#2.prepareStatement | !! code=50301 SQLException: syntax error
2026-11-28 13:00:07,000 | TRACE | aaaaaa | sdbc.connection.Connection#2.getTypeInfo | ()
2026-11-28 13:00:07,001 | TRACE | aaaaaa | sdbc.connection.Connection#2.getTypeInfo | -> (com.sun.star.beans.Property){ Name = (string)"Name" }
"""


class GeneratorTests(unittest.TestCase):
    def entries(self):
        return read_log.parse(TRACE_LOG.splitlines())

    def test_pairs_only_top_level_calls_and_skips_metadata(self):
        calls = scenario_from_log.pair_calls(self.entries())
        self.assertEqual([c["method"] for c in calls],
                         ["prepareStatement", "setInt", "setObjectWithInfo", "executeUpdate", "getName",
                          "prepareStatement", "getTypeInfo"])
        self.assertEqual(calls[0]["result"], "<PreparedStatement#4>")

    def test_builds_steps_with_saved_objects_and_expected_values(self):
        scenario, notes = scenario_from_log.build_scenario(self.entries(), "G-1", "bozza")
        steps = scenario["steps"]
        self.assertEqual(steps[0], ("conn", "prepareStatement", ["INSERT INTO t VALUES (?, ?)"], "<object>",
                                    "preparedstatement_4"))
        self.assertEqual(steps[1], ("preparedstatement_4", "setInt", [1, 5], None))
        self.assertEqual(steps[2][2], [2, "7.75", 2, 2])
        self.assertEqual(steps[3], ("preparedstatement_4", "executeUpdate", [], 1))

    def test_error_becomes_an_expected_error_code(self):
        scenario, _notes = scenario_from_log.build_scenario(self.entries(), "G-1", "bozza")
        failing = [s for s in scenario["steps"] if s[2] == ["SELEC 1"]][0]
        self.assertEqual(failing[3], {"raises": 50301})

    def test_what_cannot_be_replayed_is_flagged(self):
        scenario, notes = scenario_from_log.build_scenario(self.entries(), "G-1", "bozza")
        self.assertTrue(any("Table#9.getName" in n and "prima dell'inizio" in n for n in notes))
        self.assertTrue(any("getTypeInfo" in n and "non letterale" in n for n in notes))
        self.assertFalse(any(s[1] == "getName" for s in scenario["steps"]))

    def test_metadata_calls_are_kept_unless_skipped(self):
        extra = (
            "2026-11-28 13:00:08,000 | TRACE | aaaaaa | sdbc.connection.Connection#2.getMetaData | ()\n"
            "2026-11-28 13:00:08,001 | TRACE | aaaaaa | sdbc.connection.Connection#2.getMetaData | -> <DatabaseMetaData#7>\n"
            "2026-11-28 13:00:08,002 | TRACE | aaaaaa | sdbc.databasemetadata.DatabaseMetaData#7.getURL | ()\n"
            "2026-11-28 13:00:08,003 | TRACE | aaaaaa | sdbc.databasemetadata.DatabaseMetaData#7.getURL | -> 'x'\n")
        entries = read_log.parse((TRACE_LOG + extra).splitlines())
        kept, _ = scenario_from_log.build_scenario(entries, "G-1", "b")
        skipped, _ = scenario_from_log.build_scenario(entries, "G-1", "b", skip_metadata=True)
        self.assertTrue(any(s[1] == "getURL" for s in kept["steps"]))
        self.assertFalse(any(s[1] == "getURL" for s in skipped["steps"]))

    DRIVER_LOG = (
        "2026-11-28 14:00:00,000 | TRACE |  | sdbc.driver.Driver#1.acceptsURL | ('sdbc:external:pysqlite:C:\\\\x\\\\a.db3?CreateIfMissing=true')\n"
        "2026-11-28 14:00:00,001 | TRACE |  | sdbc.driver.Driver#1.acceptsURL | -> True\n"
        "2026-11-28 14:00:00,002 | TRACE |  | sdbc.driver.Driver#1.connect | ('sdbc:external:pysqlite:C:\\\\x\\\\a.db3?CreateIfMissing=true', ((com.sun.star.beans.PropertyValue){ Name = (string)\"a\" }))\n"
        "2026-11-28 14:00:00,003 | TRACE |  | sdbc.driver.Driver#1.connect | -> <Connection#2>\n"
        "2026-11-28 14:00:00,004 | TRACE |  | sdbc.driver.Driver#1.getDataDefinitionByConnection | (pyuno object (com.sun.star.sdbc.XConnection)0x1c{implementationName=x, supportedServices={a}})\n"
        "2026-11-28 14:00:00,005 | TRACE |  | sdbc.driver.Driver#1.getDataDefinitionByConnection | -> <Catalog#8>\n"
        "2026-11-28 14:00:00,006 | TRACE |  | sdbcx.catalog.Catalog#8.getTables | ()\n"
        "2026-11-28 14:00:00,007 | TRACE |  | sdbcx.catalog.Catalog#8.getTables | -> <TableContainer#10>\n"
        "2026-11-28 14:00:00,008 | TRACE |  | sdbcx.table.TableContainer#10.addContainerListener | (pyuno object (com.sun.star.container.XContainerListener)0x1{a})\n"
        "2026-11-28 14:00:00,009 | TRACE |  | sdbcx.table.TableContainer#10.addContainerListener | -> None\n")

    def test_driver_calls_use_the_driver_and_the_connection_opened_by_the_script(self):
        entries = read_log.parse(self.DRIVER_LOG.splitlines())
        scenario, notes = scenario_from_log.build_scenario(entries, "G-2", "driver")
        self.assertEqual(notes, [])
        self.assertEqual(scenario["steps"], [
            ("driver", "acceptsURL", ["$url"], True),
            ("driver", "getDataDefinitionByConnection", ["$conn"], "<object>", "catalog_8"),
            ("catalog_8", "getTables", [], "<object>", "tablecontainer_10"),
        ])

    DESCRIPTOR_LOG = (
        "2026-11-28 14:00:00,000 | TRACE |  | sdbcx.column.ColumnContainer#5.createDataDescriptor | ()\n"
        "2026-11-28 14:00:00,001 | TRACE |  | sdbcx.column.ColumnContainer#5.createDataDescriptor | -> <ColumnDescriptor#9>\n"
        "2026-11-28 14:00:00,002 | TRACE |  | sdbcx.column.ColumnDescriptor#9.setPropertyValue | ('Name', 'x')\n"
        "2026-11-28 14:00:00,003 | TRACE |  | sdbcx.column.ColumnDescriptor#9.setPropertyValue | -> None\n"
        "2026-11-28 14:00:00,004 | TRACE |  | sdbcx.column.ColumnContainer#5.appendByDescriptor | (pyuno object (com.sun.star.beans.XPropertySet)0x1{implementationName=w})\n"
        "2026-11-28 14:00:00,005 | TRACE |  | sdbcx.column.ColumnDescriptor#9.getPropertyValue | ('Name')\n"
        "2026-11-28 14:00:00,006 | TRACE |  | sdbcx.column.ColumnDescriptor#9.getPropertyValue | -> 'x'\n"
        "2026-11-28 14:00:00,007 | TRACE |  | sdbcx.column.ColumnContainer#5.appendByDescriptor | -> None\n")

    def test_the_wrapper_passed_by_base_becomes_the_descriptor_created_just_before(self):
        entries = read_log.parse(("2026-11-28 14:00:00,000 | TRACE |  | sdbc.connection.Connection#2.getMetaData | ()\n"
                                  "2026-11-28 14:00:00,000 | TRACE |  | sdbc.connection.Connection#2.getMetaData | -> <ColumnContainer#5>\n"
                                  + self.DESCRIPTOR_LOG).splitlines())
        scenario, notes = scenario_from_log.build_scenario(entries, "G-3", "descrittore")
        steps = [s for s in scenario["steps"] if s[1] == "appendByDescriptor"]
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0][2], ["$columndescriptor_9"])

    def test_labels_become_comments_before_the_steps_of_that_test(self):
        lines = ["2026-11-28 14:00:00,000 | TRACE |  | sdbc.connection.Connection#2.getMetaData | ()",
                 "2026-11-28 14:00:00,001 | TRACE |  | sdbc.connection.Connection#2.getMetaData | -> <DatabaseMetaData#3>",
                 "2026-11-28 14:00:01,000 | TRACE |  | sdbc.databasemetadata.DatabaseMetaData#3.getURL | ()",
                 "2026-11-28 14:00:01,001 | TRACE |  | sdbc.databasemetadata.DatabaseMetaData#3.getURL | -> 'x'"]
        entries = read_log.parse(lines)
        scenario, notes = scenario_from_log.build_scenario(entries, "G-5", "t", labels={entries[2]["number"]: "1.2 seconda prova"})
        text = scenario_from_log.render(scenario, notes)
        self.assertIn("        # --- 1.2 seconda prova\n        ('databasemetadata_3', 'getURL'", text)
        folder = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        path = os.path.join(folder, "g5.py")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        self.assertEqual(len(runner.load_scenario(path)["steps"]), 2)

    def test_a_multiline_note_stays_a_single_comment_line(self):
        scenario = {"id": "G-6", "title": "t", "source": "", "setup": [], "steps": []}
        text = scenario_from_log.render(scenario, ["prima riga\nseconda riga → freccia"])
        self.assertIn("# DA COMPLETARE: prima riga seconda riga → freccia\n", text)

    def test_the_wrapper_goes_back_to_the_container_that_created_the_descriptor(self):
        lines = ["2026-11-28 14:00:00,000 | TRACE |  | sdbc.connection.Connection#2.getMetaData | ()",
                 "2026-11-28 14:00:00,001 | TRACE |  | sdbc.connection.Connection#2.getMetaData | -> <Keys#5>",
                 "2026-11-28 14:00:00,002 | TRACE |  | sdbc.connection.Connection#2.getTypeInfo | ()",
                 "2026-11-28 14:00:00,003 | TRACE |  | sdbc.connection.Connection#2.getTypeInfo | -> <Columns#6>",
                 "2026-11-28 14:00:01,000 | TRACE |  | sdbcx.collection.Keys#5.createDataDescriptor | ()",
                 "2026-11-28 14:00:01,001 | TRACE |  | sdbcx.collection.Keys#5.createDataDescriptor | -> <KeyDescriptor#7>",
                 "2026-11-28 14:00:02,000 | TRACE |  | sdbcx.collection.Columns#6.createDataDescriptor | ()",
                 "2026-11-28 14:00:02,001 | TRACE |  | sdbcx.collection.Columns#6.createDataDescriptor | -> <KeyColumnDescriptor#8>",
                 "2026-11-28 14:00:03,000 | TRACE |  | sdbcx.collection.Keys#5.appendByDescriptor | (PropertySet(Name=''))",
                 "2026-11-28 14:00:03,001 | TRACE |  | sdbcx.collection.Keys#5.appendByDescriptor | -> None"]
        scenario, _notes = scenario_from_log.build_scenario(read_log.parse(lines), "G-9", "chiavi")
        append = [s for s in scenario["steps"] if s[1] == "appendByDescriptor"][0]
        self.assertEqual(append[2], ["$keydescriptor_7"])

    def test_the_name_of_the_wrapper_becomes_a_step_on_the_descriptor(self):
        log = self.DESCRIPTOR_LOG.replace("pyuno object (com.sun.star.beans.XPropertySet)0x1{implementationName=w}",
                                          "PropertySet(Name='nuova')")
        entries = read_log.parse(("2026-11-28 14:00:00,000 | TRACE |  | sdbc.connection.Connection#2.getMetaData | ()\n"
                                  "2026-11-28 14:00:00,000 | TRACE |  | sdbc.connection.Connection#2.getMetaData | -> <ColumnContainer#5>\n"
                                  + log).splitlines())
        scenario, notes = scenario_from_log.build_scenario(entries, "G-7", "nome")
        steps = scenario["steps"]
        append = [i for i, s in enumerate(steps) if s[1] == "appendByDescriptor"][0]
        self.assertEqual(steps[append - 1], ("columndescriptor_9", "setPropertyValue", ["Name", "nuova"], None))
        self.assertEqual(notes, [])

    def test_the_database_address_in_results_becomes_the_script_address(self):
        entries = read_log.parse((self.DRIVER_LOG +
            "2026-11-28 14:00:01,000 | TRACE |  | sdbc.connection.Connection#2.getMetaData | ()\n"
            "2026-11-28 14:00:01,001 | TRACE |  | sdbc.connection.Connection#2.getMetaData | -> <DatabaseMetaData#3>\n"
            "2026-11-28 14:00:01,002 | TRACE |  | sdbc.databasemetadata.DatabaseMetaData#3.getURL | ()\n"
            "2026-11-28 14:00:01,003 | TRACE |  | sdbc.databasemetadata.DatabaseMetaData#3.getURL | -> "
            "'sdbc:external:pysqlite:C:\\\\x\\\\a.db3?CreateIfMissing=true'\n").splitlines())
        scenario, _notes = scenario_from_log.build_scenario(entries, "G-8", "url")
        self.assertIn(("databasemetadata_3", "getURL", [], "$url"), scenario["steps"])

    def test_marked_log_keeps_the_calls_of_base_even_when_threads_interleave(self):
        lines = [
            "2026-11-28 14:00:00,000 | TRACE |  | sdbc.connection.Connection#2.getMetaData | ()",
            "2026-11-28 14:00:00,001 | TRACE |  | sdbc.connection.Connection#2.getMetaData | -> <DatabaseMetaData#3>",
            "2026-11-28 14:00:01,000 | TRACE |  | sdbc.databasemetadata.DatabaseMetaData#3.getIdentifierQuoteString | ()",
            "2026-11-28 14:00:01,001 | TRACE |  | sdbc.databasemetadata.DatabaseMetaData#3.getImportedKeys | (None, '', 'A')",
            "2026-11-28 14:00:01,002 | TRACE |  | sdbc.databasemetadata.DatabaseMetaData#3.getURL | ~()",
            "2026-11-28 14:00:01,003 | TRACE |  | sdbc.databasemetadata.DatabaseMetaData#3.getURL | ~-> 'x'",
            "2026-11-28 14:00:01,004 | TRACE |  | sdbc.databasemetadata.DatabaseMetaData#3.getIdentifierQuoteString | -> '\"'",
            "2026-11-28 14:00:01,005 | TRACE |  | sdbc.databasemetadata.DatabaseMetaData#3.getImportedKeys | -> <ResultSet#9>",
            "2026-11-28 14:00:02,000 | TRACE |  | sdbc.resultset.ResultSet#9.next | ()",
            "2026-11-28 14:00:02,001 | TRACE |  | sdbc.resultset.ResultSet#9.next | -> False"]
        scenario, notes = scenario_from_log.build_scenario(read_log.parse(lines), "G-10", "thread")
        self.assertEqual([s[1] for s in scenario["steps"]],
                         ["getMetaData", "getIdentifierQuoteString", "getImportedKeys", "next"])
        self.assertEqual(notes, [])

    def test_the_thread_pairs_each_answer_with_its_request_when_calls_overlap(self):
        head = "2026-11-28 14:00:0%d,000 | TRACE |  | sdbc.databasemetadata.DatabaseMetaData#3.getImportedKeys | "
        lines = [
            "2026-11-28 14:00:00,000 | TRACE |  | sdbc.connection.Connection#2.getMetaData | @a ()",
            "2026-11-28 14:00:00,001 | TRACE |  | sdbc.connection.Connection#2.getMetaData | @a -> <DatabaseMetaData#3>",
            head % 1 + "@a (None, '', 'Con')", head % 1 + "@b (None, '', 'Senza')",
            head % 2 + "@b -> <ResultSet#8>", head % 2 + "@a -> <ResultSet#9>"]
        scenario, _notes = scenario_from_log.build_scenario(read_log.parse(lines), "G-11", "thread")
        keys = [(s[2][2], s[4]) for s in scenario["steps"] if s[1] == "getImportedKeys"]
        self.assertEqual(keys, [("Con", "resultset_9"), ("Senza", "resultset_8")])

    def test_a_failed_attempt_to_open_does_not_set_the_database_address(self):
        lines = [
            "2026-11-28 14:00:00,000 | TRACE |  | sdbc.driver.Driver#1.connect | ('sdbc:external:pysqlite:r', ())",
            "2026-11-28 14:00:00,001 | TRACE |  | sdbc.driver.Driver#1.connect | !! code=50001 SQLException: no",
            "2026-11-28 14:00:01,000 | TRACE |  | sdbc.driver.Driver#1.connect | ('sdbc:external:pysqlite:C:\\\\x\\\\a.db3', ())",
            "2026-11-28 14:00:01,001 | TRACE |  | sdbc.driver.Driver#1.connect | -> <Connection#2>",
            "2026-11-28 14:00:02,000 | TRACE |  | sdbc.connection.Connection#2.getMetaData | ()",
            "2026-11-28 14:00:02,001 | TRACE |  | sdbc.connection.Connection#2.getMetaData | -> <DatabaseMetaData#3>",
            "2026-11-28 14:00:03,000 | TRACE |  | sdbc.databasemetadata.DatabaseMetaData#3.getURL | ()",
            "2026-11-28 14:00:03,001 | TRACE |  | sdbc.databasemetadata.DatabaseMetaData#3.getURL | -> "
            "'sdbc:external:pysqlite:C:\\\\x\\\\a.db3'"]
        scenario, _notes = scenario_from_log.build_scenario(read_log.parse(lines), "G-12", "url")
        self.assertIn(("databasemetadata_3", "getURL", [], "$url"), scenario["steps"])

    def test_dates_and_times_of_uno_in_the_log_become_literal_dictionaries(self):
        lines = [
            "2026-11-28 14:00:00,000 | TRACE |  | sdbc.connection.Connection#2.prepareStatement | @a ('SELECT ?')",
            "2026-11-28 14:00:00,001 | TRACE |  | sdbc.connection.Connection#2.prepareStatement | @a -> <PreparedStatement#5>",
            "2026-11-28 14:00:01,000 | TRACE |  | sdbc.preparedstatement.PreparedStatement#5.setDate | @a (1, "
            "(com.sun.star.util.Date){ Day = (unsigned short)0x1c, Month = (unsigned short)0xb, Year = (short)0x7ea })",
            "2026-11-28 14:00:01,001 | TRACE |  | sdbc.preparedstatement.PreparedStatement#5.setDate | @a -> None",
            "2026-11-28 14:00:02,000 | TRACE |  | sdbc.preparedstatement.PreparedStatement#5.setTime | @a (1, "
            "(com.sun.star.util.Time){ NanoSeconds = (unsigned long)0x0, Seconds = (unsigned short)0x0, "
            "Minutes = (unsigned short)0x1e, Hours = (unsigned short)0xa, IsUTC = (boolean)false })",
            "2026-11-28 14:00:02,001 | TRACE |  | sdbc.preparedstatement.PreparedStatement#5.setTime | @a -> None"]
        scenario, notes = scenario_from_log.build_scenario(read_log.parse(lines), "G-13", "date")
        steps = [s for s in scenario["steps"] if s[1] in ("setDate", "setTime")]
        self.assertEqual(steps[0][2], [1, {"uno": "Date", "Day": 28, "Month": 11, "Year": 2026}])
        self.assertEqual(steps[1][2][1], {"uno": "Time", "NanoSeconds": 0, "Seconds": 0, "Minutes": 30, "Hours": 10, "IsUTC": False})
        self.assertEqual(notes, [])

    def test_binary_data_in_the_log_becomes_hexadecimal_text(self):
        sequence = "<ByteSequence instance '" + repr(b"\x00\x01\xff") + "'>"
        empty = "<ByteSequence instance '" + repr(b"") + "'>"
        lines = [
            "2026-11-28 14:00:00,000 | TRACE |  | sdbc.connection.Connection#2.prepareStatement | @a ('SELECT 1')",
            "2026-11-28 14:00:00,001 | TRACE |  | sdbc.connection.Connection#2.prepareStatement | @a -> <PreparedStatement#5>",
            "2026-11-28 14:00:00,500 | TRACE |  | sdbc.preparedstatement.PreparedStatement#5.executeQuery | @a ()",
            "2026-11-28 14:00:00,501 | TRACE |  | sdbc.preparedstatement.PreparedStatement#5.executeQuery | @a -> <ResultSet#6>",
            "2026-11-28 14:00:01,000 | TRACE |  | sdbc.resultset.ResultSet#6.getBytes | @a (1)",
            "2026-11-28 14:00:01,001 | TRACE |  | sdbc.resultset.ResultSet#6.getBytes | @a -> " + sequence,
            "2026-11-28 14:00:02,000 | TRACE |  | sdbc.resultset.ResultSet#6.getBytes | @a (2)",
            "2026-11-28 14:00:02,001 | TRACE |  | sdbc.resultset.ResultSet#6.getBytes | @a -> " + empty]
        scenario, notes = scenario_from_log.build_scenario(read_log.parse(lines), "G-14", "byte")
        expected = [s[3] for s in scenario["steps"] if s[1] == "getBytes"]
        self.assertEqual(expected, [{"bytes": "0001ff"}, {"bytes": ""}])
        self.assertEqual(notes, [])

    def test_identical_consecutive_calls_are_written_once(self):
        lines = ["2026-11-28 14:00:00,000 | TRACE |  | sdbc.connection.Connection#2.getMetaData | ()",
                 "2026-11-28 14:00:00,001 | TRACE |  | sdbc.connection.Connection#2.getMetaData | -> <DatabaseMetaData#3>"]
        for number in range(3):
            lines += ["2026-11-28 14:00:01,00%d | TRACE |  | sdbc.databasemetadata.DatabaseMetaData#3.isReadOnly | ()" % number,
                      "2026-11-28 14:00:01,00%d | TRACE |  | sdbc.databasemetadata.DatabaseMetaData#3.isReadOnly | -> False" % number]
        scenario, _notes = scenario_from_log.build_scenario(read_log.parse(lines), "G-4", "doppie")
        self.assertEqual([s[1] for s in scenario["steps"]], ["getMetaData", "isReadOnly"])

    def test_rendered_draft_loads_back_as_a_scenario(self):
        scenario, notes = scenario_from_log.build_scenario(self.entries(), "G-1", "bozza", "registro x")
        text = scenario_from_log.render(scenario, notes)
        self.assertIn("# DA COMPLETARE: scrivere «setup»", text)
        folder = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        path = os.path.join(folder, "bozza.py")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        loaded = runner.load_scenario(path)
        self.assertEqual(loaded["id"], "G-1")
        self.assertEqual(len(loaded["steps"]), len(scenario["steps"]))


if __name__ == "__main__":
    unittest.main()

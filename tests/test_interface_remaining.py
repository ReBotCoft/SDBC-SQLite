# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 ReBotCoft

import unittest

import support

support.install_uno_stubs()

from test_sdbcx import SdbcxCase, Recorder
from sdbc_pysqlite import errors


class Stream:

    def __init__(self, data):
        self._data = data

    def readBytes(self, buffer, count):
        chunk, self._data = self._data[:count], self._data[count:]
        return len(chunk), chunk


class ListenerTests(SdbcxCase):
    def test_container_listener_removed_does_not_hear_changes(self):
        listener = Recorder()
        self.tables.addContainerListener(listener)
        self.sql("CREATE TABLE a(x)")
        self.tables.refresh()
        self.tables.removeContainerListener(listener)
        self.sql("CREATE TABLE b(x)")
        self.tables.refresh()
        self.assertNotIn(("inserted", "b"), listener.events)

    def test_refresh_listener_added_and_removed(self):
        class Refreshed:
            count = 0

            def refreshed(self, event):
                Refreshed.count += 1

            def disposing(self, event):
                pass

        listener = Refreshed()
        self.tables.addRefreshListener(listener)
        self.tables.removeRefreshListener(listener)
        self.tables.removeRefreshListener(listener)
        self.tables.refresh()
        self.assertEqual(Refreshed.count, 0)

    def test_event_and_property_listeners_are_accepted(self):
        table = self.tables.getByName("t")
        listener = Recorder()
        self.tables.addEventListener(listener)
        self.tables.removeEventListener(listener)
        table.addPropertyChangeListener("Name", listener)
        table.removePropertyChangeListener("Name", listener)
        table.addVetoableChangeListener("Name", listener)
        table.removeVetoableChangeListener("Name", listener)
        self.assertEqual(listener.events, [])

    def test_property_set_info_by_name(self):
        info = self.tables.getByName("t").getPropertySetInfo()
        self.assertEqual(info.getPropertyByName("Name").Name, "Name")
        self.assertTrue(info.hasPropertyByName("Type"))
        with self.assertRaises(Exception):
            info.getPropertyByName("Inesistente")

    def test_table_set_name_renames_the_table(self):
        self.tables.getByName("t").setName("t2")
        self.tables.refresh()
        self.assertEqual(self.tables.getElementNames(), ("t2",))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM t2"), [(2,)])


class StreamTests(SdbcxCase):
    def setUp(self):
        super().setUp()
        self.sql("CREATE TABLE u(id INTEGER PRIMARY KEY, b BLOB, s TEXT)")

    def test_binary_and_character_streams_are_read_whole(self):
        statement = self.connection.prepareStatement("INSERT INTO u VALUES (?, ?, ?)")
        statement.setInt(1, 1)
        statement.setBinaryStream(2, Stream(b"\x01\x02\x03"), 3)
        statement.setCharacterStream(3, Stream("ciao".encode("utf-8")), 4)
        self.assertEqual(statement.executeUpdate(), 1)
        self.assertEqual(self.rows("SELECT hex(b), s FROM u"), [("010203", "ciao")])

    def test_streams_without_length_are_read_to_the_end(self):
        statement = self.connection.prepareStatement("INSERT INTO u VALUES (?, ?, ?)")
        statement.setInt(1, 2)
        statement.setBinaryStream(2, Stream(b"\xff" * 70000), 0)
        statement.setCharacterStream(3, Stream("è".encode("utf-8")), 0)
        statement.executeUpdate()
        self.assertEqual(self.rows("SELECT length(b), s FROM u"), [(70000, "è")])

    def test_result_set_update_bytes_and_streams_are_read_only(self):
        result = self.statement.executeQuery("SELECT id, n FROM t")
        result.next()
        self.assertEqual(self.code(result.updateBytes, 2, b"x"), errors.RESULT_READ_ONLY)
        self.assertEqual(self.code(result.updateBinaryStream, 2, Stream(b"x"), 1), errors.RESULT_READ_ONLY)
        self.assertEqual(self.code(result.updateCharacterStream, 2, Stream(b"x"), 1), errors.RESULT_READ_ONLY)


class EmptyMetadataListTests(SdbcxCase):

    def test_lists_without_uno_interface_are_empty(self):
        meta = self.connection.getMetaData()
        calls = [("getFunctionColumns", (None, "%", "%", "%")), ("getPseudoColumns", (None, "%", "t", "%")),
                 ("getSchemasFiltered", (None, "%")), ("getSuperTables", (None, "%", "t")),
                 ("getSuperTypes", (None, "%", "%")), ("getAttributes", (None, "%", "%", "%"))]
        for name, arguments in calls:
            result = getattr(meta, name)(*arguments)
            self.assertFalse(result.next(), name)


if __name__ == "__main__":
    unittest.main()

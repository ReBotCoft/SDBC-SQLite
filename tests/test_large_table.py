# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 ReBotCoft

import os
import time
import unittest

from test_scenarios import DriverCase

ROWS = 100000


class LargeTableTests(DriverCase):
    def test_reading_a_table_of_100000_rows_one_by_one_reaches_the_end(self):
        connection = self.connect("sdbc:external:pysqlite:" + os.path.join(self.dir, "grande.db3") + "?CreateIfMissing=true")
        statement = connection.createStatement()
        statement.executeUpdate('CREATE TABLE "Enorme" ("id" INTEGER PRIMARY KEY, "nome" TEXT)')
        statement.executeUpdate("WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n WHERE x < %d) "
                                "INSERT INTO \"Enorme\" (\"id\", \"nome\") SELECT x, 'riga ' || x FROM n" % ROWS)
        started = time.monotonic()
        result = connection.prepareStatement('SELECT * FROM "Enorme"').executeQuery()
        count, last = 0, None
        while result.next():
            count += 1
            last = result.getLong(1)
            self.assertFalse(result.wasNull())
        self.assertEqual((count, last), (ROWS, ROWS))
        self.assertLess(time.monotonic() - started, 60)
        result.close()
        connection.close()


if __name__ == "__main__":
    unittest.main()

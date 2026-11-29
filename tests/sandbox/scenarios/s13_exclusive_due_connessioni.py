# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 ReBotCoft

SCENARIO = {
    'id': 'S13',
    'title': 'Sessione 9: modo exclusive, due connessioni',
    'source': 'scritto a mano, 2026-11-28',
    'url_options': 'TransactionMode=exclusive',
    "setup": [
        'CREATE TABLE "T" ("id" INTEGER PRIMARY KEY, "v" TEXT)',
        'INSERT INTO "T" VALUES (1, \'a\')',
    ],
    "steps": [
        ('conn', 'setAutoCommit', [False], None),
        ('conn', 'createStatement', [], '<object>', 'u1'),
        ('u1', 'executeUpdate', ['UPDATE "T" SET "v" = \'b\' WHERE "id" = 1'], 1),
        ('u1', 'close', [], None),
        ('driver', 'connect', ['$url', ()], {'raises': 5}),
        ('conn', 'commit', [], None),
        ('driver', 'connect', ['$url', ()], '<object>', 'conn2'),
        ('conn2', 'createStatement', [], '<object>', 'q2'),
        ('q2', 'executeQuery', ['SELECT "v" FROM "T" WHERE "id" = 1'], '<object>', 'r2'),
        ('r2', 'next', [], True),
        ('r2', 'getString', [1], 'b'),
        ('r2', 'close', [], None),
        ('q2', 'close', [], None),
        ('conn2', 'close', [], None),
    ],
}

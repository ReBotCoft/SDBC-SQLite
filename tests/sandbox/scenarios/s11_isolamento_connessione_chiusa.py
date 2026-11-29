# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 ReBotCoft

SCENARIO = {
    'id': 'S11',
    'title': 'Sessione 9: livello di isolamento e connessione chiusa',
    'source': 'scritto a mano, 2026-11-28',
    "setup": [
        'CREATE TABLE "T" ("id" INTEGER PRIMARY KEY, "v" TEXT)',
        'INSERT INTO "T" VALUES (1, \'a\')',
    ],
    "steps": [
        ('conn', 'getTransactionIsolation', [], 8),
        ('conn', 'setTransactionIsolation', [1], None),
        ('conn', 'getTransactionIsolation', [], 8),
        ('conn', 'setTransactionIsolation', [2], None),
        ('conn', 'getTransactionIsolation', [], 8),
        ('conn', 'setTransactionIsolation', [4], None),
        ('conn', 'getTransactionIsolation', [], 8),
        ('conn', 'setTransactionIsolation', [8], None),
        ('conn', 'getTransactionIsolation', [], 8),
        ('conn', 'isClosed', [], False),
        ('conn', 'close', [], None),
        ('conn', 'isClosed', [], True),
        ('conn', 'createStatement', [], {'raises': '<any>'}),
        ('conn', 'prepareStatement', ['SELECT 1'], {'raises': '<any>'}),
        ('conn', 'getMetaData', [], {'raises': '<any>'}),
        ('conn', 'getAutoCommit', [], {'raises': '<any>'}),
        ('conn', 'commit', [], {'raises': '<any>'}),
        ('conn', 'close', [], None),
    ],
}

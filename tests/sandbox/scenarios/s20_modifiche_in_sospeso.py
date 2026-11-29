# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 ReBotCoft

SCENARIO = {
    'id': 'S20',
    'title': 'Sessione 12: struttura con modifiche in sospeso (19.35)',
    'source': 'scritto a mano, 2026-11-29',
    "setup": [
        'CREATE TABLE "s_clienti" ("id" INTEGER PRIMARY KEY AUTOINCREMENT, "nome" LO_VARCHAR(30))',
        'INSERT INTO "s_clienti" ("nome") VALUES (\'a\'), (\'b\'), (\'c\'), (\'d\'), (\'e\')',
        'CREATE TABLE "s_ordini" ("id" INTEGER PRIMARY KEY AUTOINCREMENT, "cliente" INTEGER, "codice" LO_VARCHAR(10))',
    ],
    "steps": [
        ('driver', 'getDataDefinitionByConnection', ['$conn'], '<object>', 'catalog'),
        ('conn', 'setAutoCommit', [False], None),
        ('conn', 'createStatement', [], '<object>', 'st'),
        ('st', 'executeUpdate', ['INSERT INTO "s_clienti" ("nome") VALUES (\'f\')'], 1),
        ('catalog', 'getTables', [], '<object>', 'tables'),
        ('tables', 'getByName', ['s_ordini'], '<object>', 'tab'),
        ('tab', 'getColumns', [], '<object>', 'cols'),
        ('cols', 'createDataDescriptor', [], '<object>', 'desc'),
        ('desc', 'setPropertyValue', ['Name', 'codice'], None),
        ('desc', 'setPropertyValue', ['TypeName', 'LO_VARCHAR'], None),
        ('desc', 'setPropertyValue', ['Type', 12], None),
        ('desc', 'setPropertyValue', ['Precision', 20], None),
        ('tab', 'alterColumnByName', ['codice', '$desc'], {'raises': 50409}),
        ('conn', 'createStatement', [], '<object>', 'q1'),
        ('q1', 'executeQuery', ['SELECT COUNT(*) FROM "s_clienti"'], '<object>', 'r1'),
        ('r1', 'next', [], True),
        ('r1', 'getInt', [1], 6),
        ('r1', 'close', [], None),
        ('conn', 'rollback', [], None),
        ('conn', 'setAutoCommit', [True], None),
        ('q1', 'executeQuery', ['SELECT COUNT(*) FROM "s_clienti"'], '<object>', 'r2'),
        ('r2', 'next', [], True),
        ('r2', 'getInt', [1], 5),
        ('r2', 'close', [], None),
    ],
}

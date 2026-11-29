# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 ReBotCoft

SCENARIO = {
    "id": "N-001",
    "title": "Numerici: 7,75 inserito da Base si salva intero e la scala dichiarata e' giusta",
    "source": "Registro del 2026-11-28 13:17, inserimento nella tabella TestNumNuovo (r057)",
    "setup": [
        'CREATE TABLE "TestNumNuovo" ("id" LO_INTEGER PRIMARY KEY, "d" DECIMAL(12,2), "n" NUMERIC, '
        '"ln" LO_NUMERIC(10,3), "m" MONEY, "r" REAL)',
    ],
    "steps": [
        ("conn", "prepareStatement",
         ['INSERT INTO "TestNumNuovo" ( "d","id","ln","m","n","r") VALUES ( ?,?,?,?,?,?)'], "<object>", "ps"),
        ("ps", "setObjectWithInfo", [1, "7.75", 2, 2], None),
        ("ps", "setInt", [2, 2], None),
        ("ps", "setObjectWithInfo", [3, "7.75", 2, 3], None),
        ("ps", "setObjectWithInfo", [4, "7.75", 2, 18], None),
        ("ps", "setObjectWithInfo", [5, "7.75", 2, 18], None),
        ("ps", "setDouble", [6, 7.75], None),
        ("ps", "executeUpdate", [], 1),
        ("conn", "createStatement", [], "<object>", "st"),
        ("st", "executeQuery", ['SELECT "d","n","ln","m","r" FROM "TestNumNuovo" WHERE "id" = 2'], "<object>", "rs"),
        ("rs", "next", [], True),
        ("rs", "getString", [1], "7.75"),
        ("rs", "getString", [2], "7.75"),
        ("rs", "getString", [3], "7.75"),
        ("rs", "getString", [4], "7.75"),
        ("rs", "getString", [5], "7.75"),
        ("rs", "getMetaData", [], "<object>", "md"),
        ("md", "getPrecision", [1], 12),
        ("md", "getScale", [1], 2),
        ("md", "getPrecision", [2], 38),
        ("md", "getScale", [2], 18),
        ("md", "getPrecision", [3], 10),
        ("md", "getScale", [3], 3),
        ("md", "getPrecision", [4], 38),
        ("md", "getScale", [4], 18),
        ("md", "getScale", [5], 0),
    ],
}

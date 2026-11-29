# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 ReBotCoft

SCENARIO = {
    'id': 'S26',
    'title': 'Sessione 12: apertura, file mancante, parametri sbagliati',
    'source': 'scritto a mano, 2026-11-29',
    "setup": [],
    "steps": [
        ('driver', 'connect', ['$folder+non_esiste.db3?CreateIfMissing=false', ()], {'raises': 50001}),
        ('driver', 'connect', ['$folder+nuovo14.db3?CreateIfMissing=true', ()], '<object>', 'c14'),
        ('c14', 'getWarnings', [], '<object>'),
        ('c14', 'clearWarnings', [], None),
        ('c14', 'getWarnings', [], None),
        ('c14', 'close', [], None),
        ('driver', 'connect', ['$folder+nuovo14.db3', ()], '<object>', 'c14b'),
        ('c14b', 'getWarnings', [], None),
        ('c14b', 'close', [], None),
        ('driver', 'connect', ['$folder+nuovo14.db3?DateTimeZone=local&DateTimeFormat=unix', ()], {'raises': 50102}),
        ('driver', 'connect', ['$folder+nuovo14.db3?Boh=1', ()], {'raises': 50103}),
    ],
}

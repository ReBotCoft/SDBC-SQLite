# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 ReBotCoft

SCENARIO = {
    'id': 'S39',
    'title': 'Sessione 13: versione del driver (1.3.0)',
    'source': 'scritto a mano, voce 10 del Pending Work Vault',
    'needs_office': True,
    "setup": [],
    "steps": [
        ('driver', 'getMajorVersion', [], 1),
        ('driver', 'getMinorVersion', [], 3),
        ('conn', 'getMetaData', [], '<object>', 'dm'),
        ('dm', 'getDriverVersion', [], '1.3.0'),
        ('dm', 'getDriverMajorVersion', [], 1),
        ('dm', 'getDriverMinorVersion', [], 3),
    ],
}

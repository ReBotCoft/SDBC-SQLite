# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 ReBotCoft

import json
import os
import sys
import time
import traceback


def esegui(*args):
    settings = json.load(open(os.environ["SDBC_SCENARI_IMPOSTAZIONI"], encoding="utf-8"))
    context = None
    status = open(settings["status"], "a", encoding="utf-8", buffering=1)
    progress = open(settings["progress"], "w", encoding="utf-8", buffering=1) if settings.get("progress") else None
    try:
        sys.path.insert(0, settings["sandbox"])
        import scenario_runner
        context = XSCRIPTCONTEXT.getComponentContext()
        manager = context.ServiceManager.createInstanceWithContext("com.sun.star.sdbc.DriverManager", context)

        def connect(url):
            return manager.getConnectionWithInfo(url, ())

        def write_status(text):
            status.write(text + "\n")
            status.flush()

        def write_progress(text):
            progress.write(text + "\n")
            progress.flush()

        paths = scenario_runner.find_scenarios(settings["scenarios"])
        results = scenario_runner.run_all(paths, connect, settings.get("only"), manager.getDriverByURL,
                                          write_progress if progress else None, write_status)
        text = scenario_runner.format_report(results, ["LibreOffice %s" % _version(context)])
        outcome = {"ok": all(r.ok for r in results), "report": text}
    except Exception:
        outcome = {"ok": False, "report": "ERRORE nella macro:\n" + traceback.format_exc()}
    with open(settings["result"], "w", encoding="utf-8") as handle:
        json.dump(outcome, handle)
    status.close()
    if progress:
        progress.close()
    try:
        context.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", context).terminate()
    except Exception:
        pass


def _version(context):
    try:
        from com.sun.star.beans import PropertyValue
        provider = context.ServiceManager.createInstanceWithContext("com.sun.star.configuration.ConfigurationProvider", context)
        argument = PropertyValue()
        argument.Name = "nodepath"
        argument.Value = "/org.openoffice.Setup/Product"
        node = provider.createInstanceWithArguments("com.sun.star.configuration.ConfigurationAccess", (argument,))
        return node.getByName("ooSetupVersion")
    except Exception:
        return "sconosciuta"


g_exportedScripts = (esegui,)

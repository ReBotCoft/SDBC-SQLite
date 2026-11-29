# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 ReBotCoft

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
MACRO_NAME = "sdbc_scenari.py"
MACRO_URL = "vnd.sun.star.script:%s$esegui?language=Python&location=user" % MACRO_NAME


def office_is_running():
    if os.name != "nt":
        return False
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq soffice.bin", "/NH"],
                         capture_output=True, text=True).stdout
    return "soffice.bin" in out


def default_profile():
    return os.path.join(os.environ.get("APPDATA", ""), "LibreOffice", "4", "user")


def start_office(soffice):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(
        [soffice, "--headless", "--invisible", "--norestore", "--nologo", "--nodefault", MACRO_URL],
        creationflags=flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def show_new_lines(path, offset):
    if not os.path.exists(path):
        return offset
    with open(path, encoding="utf-8", errors="replace") as handle:
        handle.seek(offset)
        text = handle.read()
        offset = handle.tell()
    if text:
        print(text, end="", flush=True)
    return offset


def main(argv=None):
    parser = argparse.ArgumentParser(description="Esegue gli scenari sul driver installato in LibreOffice.")
    parser.add_argument("--only", help="identificativo di uno scenario (piu' identificativi separati da virgole)")
    parser.add_argument("--scenarios", default=os.path.join(HERE, "scenarios"), help="cartella degli scenari")
    parser.add_argument("--report-dir", default=os.path.join(os.path.dirname(os.path.dirname(HERE)), "sandbox"))
    parser.add_argument("--soffice", default=os.environ.get("SOFFICE", DEFAULT_SOFFICE))
    parser.add_argument("--profile", default=default_profile(), help="cartella `user` del profilo di LibreOffice")
    parser.add_argument("--timeout", type=int, default=3600, help="secondi massimi per l'esecuzione")
    parser.add_argument("--progress", metavar="FILE",
                        help="scrive in questo file una riga per passo (per trovare dove un lancio va in blocco)")
    args = parser.parse_args(argv)

    if not os.listdir(args.scenarios):
        print("Nessuno scenario in %s" % args.scenarios)
        return 1
    if office_is_running():
        print("ERRORE: LibreOffice e' aperto. Chiudilo (anche l'avvio veloce) e rilancia.")
        return 1
    if not os.path.exists(args.soffice):
        print("ERRORE: soffice non trovato: %s (si puo' indicare con --soffice)" % args.soffice)
        return 1

    work = tempfile.mkdtemp(prefix="sdbc-lancio-")
    scripts = os.path.join(args.profile, "Scripts", "python")
    macro = os.path.join(scripts, MACRO_NAME)
    paths = {name: os.path.join(work, name) for name in ("impostazioni.json", "stato.txt", "risultato.json")}
    settings = {"sandbox": HERE, "scenarios": os.path.abspath(args.scenarios), "only": args.only,
                "status": paths["stato.txt"], "result": paths["risultato.json"],
                "progress": os.path.abspath(args.progress) if args.progress else None}
    with open(paths["impostazioni.json"], "w", encoding="utf-8") as handle:
        json.dump(settings, handle)
    os.environ["SDBC_SCENARI_IMPOSTAZIONI"] = paths["impostazioni.json"]
    process = None
    try:
        os.makedirs(scripts, exist_ok=True)
        shutil.copy(os.path.join(HERE, "office_macro.py"), macro)
        process = start_office(args.soffice)
        offset, deadline = 0, time.time() + args.timeout
        while process.poll() is None:
            offset = show_new_lines(paths["stato.txt"], offset)
            if time.time() > deadline:
                print("ERRORE: LibreOffice non ha finito entro %d secondi: lo chiudo" % args.timeout)
                process.kill()
                break
            time.sleep(0.5)
        show_new_lines(paths["stato.txt"], offset)
        if not os.path.exists(paths["risultato.json"]):
            print("ERRORE: LibreOffice si e' chiuso senza dare il risultato (codice %s). "
                  "Con --progress FILE si vede l'ultimo passo eseguito." % process.returncode)
            return 1
        with open(paths["risultato.json"], encoding="utf-8") as handle:
            outcome = json.load(handle)
    finally:
        if process is not None and process.poll() is None:
            process.kill()
        if os.path.exists(macro):
            os.remove(macro)
        shutil.rmtree(work, ignore_errors=True)
    text = "Rapporto degli scenari - %s\n%s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), outcome["report"])
    print()
    print(text)
    os.makedirs(args.report_dir, exist_ok=True)
    report = os.path.join(args.report_dir, "rapporto-scenari-%s.txt" % datetime.now().strftime("%Y-%m-%d-%H%M"))
    with open(report, "w", encoding="utf-8") as handle:
        handle.write(text)
    print("Rapporto scritto in %s" % report)
    return 0 if outcome["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

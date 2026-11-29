# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 ReBotCoft

import argparse
import ast
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import read_log

LABEL = re.compile(r"^(?:.+\.)?(?P<cls>\w+)#(?P<num>\d+)\.(?P<method>\w+)$")
OBJECT_RESULT = re.compile(r"^<(?P<cls>\w+)#(?P<num>\d+)>$")
CODE_IN_EXCEPTION = re.compile(r"^code=(\d+)")
DEFAULT_SKIPPED = ("PropertyInfo",)
SKIPPED_METHODS = ("addContainerListener", "removeContainerListener")
XCONNECTION_ARGUMENT = re.compile(r"pyuno object \(com\.sun\.star\.sdbc\.XConnection\).*$", re.S)
PROPERTYSET_NAMED = re.compile(r"PropertySet\(Name=('[^']*'|\"[^\"]*\")\)")
XPROPERTYSET_ARGUMENT = re.compile(r"pyuno object \(com\.sun\.star\.beans\.XPropertySet\).*$", re.S)


def _pair_marked(entries):
    open_calls, calls = {}, []
    for entry in entries:
        if entry["level"] != "TRACE" or entry["message"].startswith("~"):
            continue
        match = LABEL.match(entry["label"].strip())
        if not match:
            continue
        key = (entry.get("thread", ""), match["cls"], int(match["num"]), match["method"])
        message = entry["message"]
        if message.startswith("(") and message.endswith(")"):
            call = {"line": entry.get("number", 0), "cls": match["cls"], "num": int(match["num"]),
                    "method": match["method"], "args": message[1:-1], "result": None, "raised": None,
                    "top": True, "closed": False}
            open_calls.setdefault(key, []).append(call)
            calls.append(call)
        elif (message.startswith("-> ") or message.startswith("!! ")) and open_calls.get(key):
            call = open_calls[key].pop()
            call["result" if message.startswith("-> ") else "raised"] = message[3:]
            call["closed"] = True
    return [c for c in calls if c["closed"]]


def pair_calls(entries):
    if any(e["level"] == "TRACE" and (e["message"].startswith("~") or e.get("thread")) for e in entries):
        return _pair_marked(entries)
    stack, calls = [], []
    for entry in entries:
        if entry["level"] != "TRACE":
            continue
        match = LABEL.match(entry["label"].strip())
        if not match:
            continue
        message = entry["message"]
        if message.startswith("(") and message.endswith(")"):
            call = {"line": entry.get("number", 0), "cls": match["cls"], "num": int(match["num"]), "method": match["method"],
                    "args": message[1:-1], "result": None, "raised": None, "top": not stack, "closed": False}
            stack.append(call)
            if call["top"]:
                calls.append(call)
        elif message.startswith("-> ") or message.startswith("!! "):
            key = (match["cls"], int(match["num"]), match["method"])
            for index in range(len(stack) - 1, -1, -1):
                candidate = stack[index]
                if (candidate["cls"], candidate["num"], candidate["method"]) == key:
                    if message.startswith("-> "):
                        candidate["result"] = message[3:]
                    else:
                        candidate["raised"] = message[3:]
                    candidate["closed"] = True
                    del stack[index:]
                    break
    return [c for c in calls if c["closed"]]


UNO_STRUCT = re.compile(r"\(com\.sun\.star\.util\.(?P<name>Date|Time|DateTime)\)\{(?P<fields>[^}]*)\}")
UNO_FIELD = re.compile(r"(?P<field>\w+) = \((?P<type>[\w ]+)\)(?P<value>\w+)")


def _uno_structs(text):
    def one(match):
        fields = {"uno": match["name"]}
        for found in UNO_FIELD.finditer(match["fields"]):
            raw = found["value"]
            fields[found["field"]] = (raw == "true") if found["type"] == "boolean" else int(raw, 16)
        return repr(fields)
    return UNO_STRUCT.sub(one, text)


BYTE_SEQUENCE = re.compile(r"^<ByteSequence instance '(?P<bytes>b.*)'>$", re.S)


def _literal(text):
    found = BYTE_SEQUENCE.match(text.strip())
    if found:
        try:
            return True, {"bytes": ast.literal_eval(found["bytes"]).hex()}
        except (ValueError, SyntaxError):
            return False, None
    try:
        return True, ast.literal_eval(_uno_structs(text))
    except (ValueError, SyntaxError):
        return False, None


def build_scenario(entries, scenario_id, title, source="", skip_metadata=False, labels=None):
    pending = sorted((labels or {}).items())
    placed = {}
    skipped = DEFAULT_SKIPPED + (("DatabaseMetaData",) if skip_metadata else ())
    names = {("Driver", 1): "driver"}
    connections = []
    descriptor = None
    created_by = {}
    database_url = None
    steps, notes = [], []
    for call in pair_calls(entries):
        if call["cls"] in skipped or call["method"] in SKIPPED_METHODS:
            continue
        if call["cls"] == "Driver" and call["method"] == "connect":
            produced = OBJECT_RESULT.match(call["result"] or "")
            found_url = re.match(r"'(sdbc:external:pysqlite:[^']*)'", call["args"])
            if found_url and produced and database_url is None:
                database_url = ast.literal_eval("'%s'" % found_url.group(1))
            if produced and not connections:
                names[(produced["cls"], int(produced["num"]))] = "conn"
                connections.append((produced["cls"], int(produced["num"])))
            continue
        key = (call["cls"], call["num"])
        if key not in names:
            if call["cls"] == "Connection" and not connections:
                names[key] = "conn"
                connections.append(key)
            elif call["cls"] == "Connection":
                notes.append("chiamata %s.%s su una seconda connessione (Connection#%d): non ripetibile" % (
                    call["cls"], call["method"], call["num"]))
                continue
            else:
                notes.append("chiamata %s#%d.%s su un oggetto creato prima dell'inizio dei passi: non ripetibile" % (
                    call["cls"], call["num"], call["method"]))
                continue
        text = call["args"]
        if call["cls"] == "Driver":
            text = re.sub(r"'sdbc:external:pysqlite:[^']*'", "'$url'", text, count=1)
            if call["method"] == "getPropertyInfo":
                text = "'$url', ()"
        text = XCONNECTION_ARGUMENT.sub("'$conn'", text)
        named = PROPERTYSET_NAMED.search(text)
        wrapped = created_by.get(names[key], descriptor)
        if wrapped and named:
            if named.group(1) not in ("''", '""'):
                steps.append((wrapped, "setPropertyValue", ["Name", ast.literal_eval(named.group(1))], None))
            text = PROPERTYSET_NAMED.sub("'$%s'" % wrapped, text, count=1)
        elif wrapped and "pyuno object (com.sun.star.beans.XPropertySet)" in text:
            text = XPROPERTYSET_ARGUMENT.sub("'$%s'" % wrapped, text, count=1)
            notes.append("%s.%s: il nome della colonna passato da Base non e' nel registro: aggiungere un passo "
                         "setPropertyValue('Name', ...) sul descrittore" % (call["cls"], call["method"]))
        ok, args = _literal("[%s]" % text)
        if not ok:
            notes.append("%s.%s: argomenti non letterali: (%s)" % (call["cls"], call["method"], call["args"]))
            continue
        arguments = list(args)
        save = None
        if call["raised"] is not None:
            found = CODE_IN_EXCEPTION.match(call["raised"])
            expected = {"raises": int(found.group(1)) if found else "<any>"}
        else:
            produced = OBJECT_RESULT.match(call["result"] or "")
            if produced:
                expected = "<object>"
                save = "%s_%s" % (produced["cls"].lower(), produced["num"])
                names[(produced["cls"], int(produced["num"]))] = save
                if produced["cls"].endswith("Descriptor"):
                    descriptor = save
                    created_by[names[key]] = save
            else:
                ok, value = _literal(call["result"] if call["result"] is not None else "None")
                if ok:
                    expected = "$url" if database_url is not None and value == database_url else value
                else:
                    expected = "<any>"
                    notes.append("%s.%s: risultato non letterale: %s" % (call["cls"], call["method"], call["result"]))
        while pending and call["line"] >= pending[0][0]:
            placed.setdefault(len(steps), []).append(pending.pop(0)[1])
        step = [names[key], call["method"], arguments, expected]
        if save:
            step.append(save)
        if steps and tuple(step) == steps[-1]:
            continue
        steps.append(tuple(step))
    scenario = {"id": scenario_id, "title": title, "source": source, "setup": [], "steps": steps}
    if placed:
        scenario["labels"] = placed
    return scenario, notes


def render(scenario, notes):
    lines = ["# SPDX-License-Identifier: LGPL-3.0-or-later", "# Copyright (c) 2026 ReBotCoft",
             '"""Bozza ricavata dal registro: da controllare e completare."""', ""]
    for note in notes:
        lines.append("# DA COMPLETARE: " + " ".join(note.split())[:300])
    lines.append("# DA COMPLETARE: scrivere «setup» (i comandi che preparano il database)")
    lines.append("")
    lines.append("SCENARIO = {")
    for key in ("id", "title", "source"):
        lines.append("    %r: %r," % (key, scenario[key]))
    lines.append('    "setup": [],')
    lines.append('    "steps": [')
    labels = scenario.get("labels", {})
    for index, step in enumerate(scenario["steps"]):
        for text in labels.get(index, []):
            lines.append("        # --- " + text)
        lines.append("        %r," % (step,))
    lines.append("    ],")
    lines.append("}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Ricava la bozza di uno scenario dal registro.")
    parser.add_argument("file")
    parser.add_argument("--id", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--session", type=int, help="numero della sessione (predefinita: l'ultima)")
    parser.add_argument("--mark", help="prende le righe dopo questo marcatore")
    parser.add_argument("--from-line", type=int)
    parser.add_argument("--to-line", type=int)
    parser.add_argument("--skip-lines", action="append", default=[], metavar="DA-A",
                        help="esclude le righe del registro da DA ad A (ripetibile): per le letture molto lunghe")
    parser.add_argument("--skip-metadata", action="store_true", help="salta le chiamate ai metadati")
    parser.add_argument("--label", action="append", default=[], metavar="RIGA:TESTO",
                        help="commento prima dei passi da quella riga del registro (ripetibile)")
    parser.add_argument("--out", help="file da scrivere (predefinito: lo mostra)")
    args = parser.parse_args(argv)
    with open(args.file, encoding="utf-8", errors="replace") as handle:
        entries = read_log.parse(handle)
    if args.from_line or args.to_line:
        low, high = args.from_line or 0, args.to_line or 10 ** 12
        entries = [e for e in entries if low <= e["number"] <= high]
    else:
        found = read_log.sessions(entries)
        if not found:
            print("Registro vuoto.", file=sys.stderr)
            return 1
        entries = found[(args.session - 1) if args.session else -1]
        if args.mark:
            entries = read_log.after_mark(entries, args.mark)
    for span in args.skip_lines:
        first, last = (int(n) for n in span.split("-", 1))
        entries = [e for e in entries if not first <= e["number"] <= last]
    scenario, notes = build_scenario(entries, args.id, args.title, "registro %s" % os.path.basename(args.file),
                                     args.skip_metadata,
                                     {int(l.split(":", 1)[0]): l.split(":", 1)[1] for l in args.label})
    text = render(scenario, notes)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text)
        print("Scritto %s: %d passi, %d da completare" % (args.out, len(scenario["steps"]), len(notes) + 1))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())

# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 ReBotCoft

import argparse
import re
import sys

LINE = re.compile(r"^(?P<time>[^|]+) \| (?P<level>\w+) \| (?P<code>[0-9a-f]*) \| (?P<label>[^|]+) \| (?P<message>.*)$")
THREAD = re.compile(r"^@(?P<id>[0-9a-f]+) ")
SESSION_START = "session start"
NOISE = ("DatabaseMetaData", "ResultSetMetaData")


def parse(lines):
    entries = []
    for number, text in enumerate(lines, 1):
        text = text.rstrip("\n")
        if not text.strip():
            continue
        match = LINE.match(text)
        if match:
            entry = match.groupdict()
            entry["thread"] = ""
            thread = THREAD.match(entry["message"])
            if thread:
                entry["thread"] = thread["id"]
                entry["message"] = entry["message"][thread.end():]
            entry["number"] = number
            entry["text"] = text
            entries.append(entry)
        elif entries:
            entries[-1]["message"] += "\n" + text
            entries[-1]["text"] += "\n" + text
    return entries


def sessions(entries):
    result = [[]]
    for entry in entries:
        if entry["message"].startswith(SESSION_START) and result[-1]:
            result.append([])
        result[-1].append(entry)
    return [session for session in result if session]


def marks(entries):
    return [e["message"] for e in entries if e["level"] == "MARK"]


def after_mark(entries, name):
    result, inside = [], False
    for entry in entries:
        if entry["level"] == "MARK":
            inside = entry["message"] == name
            if inside:
                result.append(entry)
            continue
        if inside:
            result.append(entry)
    return result


def is_noise(entry):
    return entry["level"] == "TRACE" and any(name in entry["label"] for name in NOISE)


def compact(entries, hide_noise=True):
    out, hidden = [], 0
    previous, repeats = None, 0

    def flush():
        nonlocal previous, repeats
        if previous is not None:
            out.append(previous + (" (x %d)" % repeats if repeats > 1 else ""))
        previous, repeats = None, 0

    for entry in entries:
        if hide_noise and is_noise(entry):
            hidden += 1
            continue
        if hidden:
            flush()
            out.append("... %d chiamate ai metadati nascoste" % hidden)
            hidden = 0
        body = entry["text"].split(" | ", 1)[1]
        if body == previous_body(previous):
            repeats += 1
            continue
        flush()
        previous, repeats = entry["text"], 1
    flush()
    if hidden:
        out.append("... %d chiamate ai metadati nascoste" % hidden)
    return out


def previous_body(text):
    return None if text is None else text.split(" | ", 1)[1]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Legge il registro diagnostico del driver.")
    parser.add_argument("file", help="file del registro")
    parser.add_argument("--list", action="store_true", help="elenca sessioni e marcatori")
    parser.add_argument("--session", type=int, help="numero della sessione (1 = la prima); predefinita: l'ultima")
    parser.add_argument("--mark", help="solo le righe dopo questo marcatore")
    parser.add_argument("--all", action="store_true", help="non nascondere le chiamate ai metadati")
    args = parser.parse_args(argv)
    with open(args.file, encoding="utf-8", errors="replace") as handle:
        entries = parse(handle)
    found = sessions(entries)
    if not found:
        print("Registro vuoto.")
        return 0
    if args.list:
        for number, session in enumerate(found, 1):
            print("Sessione %d: %s - %s, %d righe" % (number, session[0]["time"].strip(),
                                                     session[-1]["time"].strip(), len(session)))
            for name in marks(session):
                print("    marcatore: %s" % name)
        return 0
    index = (args.session - 1) if args.session else len(found) - 1
    if not 0 <= index < len(found):
        print("Sessione inesistente: ce ne sono %d." % len(found), file=sys.stderr)
        return 1
    chosen = found[index]
    if args.mark:
        chosen = after_mark(chosen, args.mark)
        if not chosen:
            print("Marcatore non trovato in questa sessione.", file=sys.stderr)
            return 1
    for line in compact(chosen, hide_noise=not args.all):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())

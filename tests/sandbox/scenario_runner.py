# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 ReBotCoft

import ast
import os
import re
import sys
import shutil
import tempfile
import time
from types import SimpleNamespace
from collections import namedtuple

ANY = "<any>"
OBJECT = "<object>"
URL_PREFIX = "sdbc:external:pysqlite:"

Result = namedtuple("Result", "id title ok failures steps")

_PRIMITIVES = (str, int, float, bool, bytes, tuple, list, dict)


class LogView:

    _LINE = re.compile(r"^\d{4}-\d\d-\d\d [\d:,]+ \| (\w+) \|")

    def __init__(self):
        self.offset = 0

    @staticmethod
    def _path():
        module = sys.modules.get("sdbc_pysqlite.logger")
        if module is None:
            raise RuntimeError("il registro del driver non e' ancora attivo (nessuna connessione aperta)")
        return os.path.join(module.log_folder(), module.LOG_FILE_NAME)

    def mark(self):
        path = self._path()
        self.offset = os.path.getsize(path) if os.path.exists(path) else 0

    def _records(self):
        path = self._path()
        if not os.path.exists(path):
            return []
        if os.path.getsize(path) < self.offset:
            self.offset = 0
        with open(path, "rb") as handle:
            handle.seek(self.offset)
            text = handle.read().decode("utf-8", errors="replace")
        records = []
        for line in text.splitlines():
            found = self._LINE.match(line)
            if found:
                records.append([found.group(1), line])
            elif records:
                records[-1][1] += "\n" + line
        return records

    def count(self, level):
        return sum(1 for name, _ in self._records() if name == level)

    def has(self, level, text):
        return any(name == level and text in line for name, line in self._records())


def load_scenario(path):
    with open(path, encoding="utf-8") as handle:
        tree = ast.parse(handle.read(), path)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "SCENARIO" for t in node.targets):
            scenario = ast.literal_eval(node.value)
            check_scenario(scenario, path)
            return scenario
    raise ValueError("%s: manca l'assegnazione SCENARIO" % path)


def check_scenario(scenario, where="scenario"):
    for key in ("id", "title", "steps"):
        if key not in scenario:
            raise ValueError("%s: manca «%s»" % (where, key))
    for number, step in enumerate(scenario["steps"], 1):
        if not 3 <= len(step) <= 5:
            raise ValueError("%s: il passo %d deve avere da 3 a 5 elementi" % (where, number))


def find_scenarios(folder):
    return sorted(os.path.join(folder, name) for name in os.listdir(folder)
                  if name.endswith(".py") and not name.startswith("_"))


def _matches(actual, expected, objects=None):
    if isinstance(expected, str) and expected.startswith("$") and objects and expected[1:] in objects:
        expected = objects[expected[1:]]
    if isinstance(expected, list):
        expected = tuple(expected)
    if isinstance(actual, list):
        actual = tuple(actual)
    if expected == ANY:
        return True
    if isinstance(expected, dict) and "uno" in expected:
        return all(getattr(actual, name, 0) == field for name, field in expected.items() if name != "uno")
    if isinstance(expected, dict) and "bytes" in expected:
        try:
            return bytes(getattr(actual, "value", actual)).hex() == expected["bytes"]
        except TypeError:
            return False
    if expected == OBJECT:
        return actual is not None and not isinstance(actual, _PRIMITIVES)
    if isinstance(expected, tuple) and isinstance(actual, tuple):
        return len(expected) == len(actual) and all(_matches(a, e, objects) for a, e in zip(actual, expected))
    if isinstance(actual, bool) or isinstance(expected, bool):
        return type(actual) is type(expected) and actual == expected
    return actual == expected


def _show(value):
    text = repr(value)
    return text if len(text) <= 200 else text[:200] + "..."


def _struct(description):
    fields = {k: v for k, v in description.items() if k != "uno"}
    try:
        import uno
        value = uno.createUnoStruct("com.sun.star.util." + description["uno"])
    except Exception:
        value = SimpleNamespace()
    for name, field in fields.items():
        setattr(value, name, field)
    return value


def _resolve(argument, objects):
    if isinstance(argument, str) and argument.startswith("$"):
        name, plus, suffix = argument[1:].partition("+")
        if plus:
            return objects[name] + suffix
        return objects[name]
    if isinstance(argument, dict) and "uno" in argument:
        return _struct(argument)
    return argument


def run_scenario(scenario, connect, folder, get_driver=None, progress=None):
    failures = []
    path = os.path.join(folder, "%s.db3" % scenario["id"])
    for suffix in ("", "-wal", "-shm", "-journal"):
        if os.path.exists(path + suffix):
            os.remove(path + suffix)
    objects = {}
    connection = None
    done = 0
    try:
        options = scenario.get("url_options")
        url = URL_PREFIX + path + "?CreateIfMissing=true" + ("&" + options if options else "")
        connection = connect(url)
        objects["url"] = url
        objects["log"] = LogView()
        objects["folder"] = URL_PREFIX + folder + os.sep
        if get_driver is not None:
            objects["driver"] = get_driver(url)
        for sql in scenario.get("setup", []):
            statement = connection.createStatement()
            try:
                statement.executeUpdate(sql)
            finally:
                statement.close()
        objects["conn"] = connection
        for number, step in enumerate(scenario["steps"], 1):
            target_name, method, arguments = step[0], step[1], step[2]
            expected = step[3] if len(step) > 3 else ANY
            save = step[4] if len(step) > 4 else None
            label = "passo %d %s.%s" % (number, target_name, method)
            if progress is not None:
                progress("%s  %s  %s(%s)" % (scenario["id"], label, method, ", ".join(_show(a) for a in arguments)))
            if target_name not in objects:
                failures.append("%s: oggetto «%s» sconosciuto (non salvato da un passo precedente)" % (label, target_name))
                break
            try:
                args = [_resolve(a, objects) for a in arguments]
            except KeyError as missing:
                failures.append("%s: argomento %s sconosciuto" % (label, missing))
                break
            try:
                actual = getattr(objects[target_name], method)(*args)
                raised = None
            except Exception as exception:
                actual, raised = None, exception
            done = number
            if isinstance(expected, dict) and "raises" in expected:
                if raised is None:
                    failures.append("%s: doveva sollevare un errore, ha restituito %s" % (label, _show(actual)))
                elif expected["raises"] != ANY and getattr(raised, "ErrorCode", None) != expected["raises"]:
                    failures.append("%s: errore %s invece di %s" % (
                        label, getattr(raised, "ErrorCode", type(raised).__name__), expected["raises"]))
                continue
            if raised is not None:
                failures.append("%s: errore inatteso %s: %s" % (
                    label, type(raised).__name__, " ".join(str(getattr(raised, "Message", raised)).split())[:300]))
                continue
            if not _matches(actual, expected, objects):
                failures.append("%s: restituito %s, atteso %s" % (label, _show(actual), _show(expected)))
            if save:
                objects[save] = actual
    except Exception as exception:
        failures.append("preparazione: %s: %s" % (
            type(exception).__name__, " ".join(str(getattr(exception, "Message", exception)).split())[:300]))
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass
    return Result(scenario["id"], scenario["title"], not failures, failures, done)


def run_all(paths, connect, only=None, get_driver=None, progress=None, announce=None, skip_office=False):
    folder = tempfile.mkdtemp(prefix="sdbc-scenari-")
    results = []
    try:
        for path in paths:
            scenario = load_scenario(path)
            if only and scenario["id"] not in only.split(","):
                continue
            if skip_office and scenario.get("needs_office"):
                continue
            if announce is not None:
                announce("%s  %s: inizio (%d passi)" % (scenario["id"], scenario["title"], len(scenario["steps"])))
            started = time.monotonic()
            result = run_scenario(scenario, connect, folder, get_driver, progress)
            results.append(result)
            if announce is not None:
                announce("%s  %s in %.1f s" % (scenario["id"], "RIUSCITA" if result.ok else "FALLITA", time.monotonic() - started))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return results


def format_report(results, header_lines=()):
    lines = list(header_lines)
    if lines:
        lines.append("")
    for result in results:
        lines.append("%s  %s  %s (%d passi)" % ("RIUSCITA" if result.ok else "FALLITA ", result.id, result.title, result.steps))
        for failure in result.failures:
            lines.append("    - " + failure)
    passed = sum(1 for r in results if r.ok)
    lines.append("")
    lines.append("Scenari: %d, riusciti: %d, falliti: %d" % (len(results), passed, len(results) - passed))
    return "\n".join(lines) + "\n"

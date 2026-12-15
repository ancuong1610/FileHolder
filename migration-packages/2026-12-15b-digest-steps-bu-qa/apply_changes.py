"""Apply the 2026-12-15b changes to a repository checkout: compaction digest, step display,
briefing-style answers, readable chat sidebar, BU question QA, Phase 2 docs and user guide.

Apply the 2026-12-15 agent-furniture-briefing package first: these edits build on it.

Usage (from anywhere):
    python apply_changes.py <repo_root>            dry run, writes nothing
    python apply_changes.py <repo_root> --apply    write the changes
    python apply_changes.py <repo_root> --reverse --apply    undo them

Every edit is an exact-text replacement that must match exactly once, so the
script never overwrites features that exist only in your checkout. If any edit
cannot be applied nothing is written. Line endings (CRLF/LF) are preserved.
ASCII-only on purpose (Windows PowerShell safe).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def load_edits():
    with open(os.path.join(HERE, "edits.json"), "rb") as handle:
        return json.loads(handle.read().decode("ascii"))


def plan(root, edits, reverse):
    results = []
    for rel, items in edits.items():
        path = os.path.join(root, *rel.split("/"))
        if isinstance(items, dict) and "COPYFILE" in items:  # a binary file shipped next to this script
            with open(os.path.join(HERE, *items["COPYFILE"].split("/")), "rb") as handle:
                data = handle.read()
            exists = os.path.isfile(path)
            same = exists and open(path, "rb").read() == data
            if not reverse:
                state = ["already"] if same else (["ERROR: exists and differs, not overwritten"] if exists else ["create"])
                out = data
            else:
                state = ["remove"] if same else (["absent"] if not exists else ["ERROR: exists and was changed, not removed"])
                out = None
            results.append((rel, state, out, path, False))
            continue
        if isinstance(items, dict):  # a whole new text file
            content = items["NEWFILE"]
            exists = os.path.isfile(path)
            same = exists and open(path, "rb").read().decode("utf-8").replace("\r\n", "\n") == content
            if not reverse:
                state = ["already"] if same else (["ERROR: exists and differs, not overwritten"] if exists else ["create"])
                out = content.encode("utf-8")
            else:
                state = ["remove"] if same else (["absent"] if not exists else ["ERROR: exists and was changed, not removed"])
                out = None
            results.append((rel, state, out, path, False))
            continue
        if not os.path.isfile(path):
            results.append((rel, "ERROR", "file not found"))
            continue
        raw = open(path, "rb").read()
        crlf = b"\r\n" in raw
        text = raw.decode("utf-8").replace("\r\n", "\n")
        state = []
        for old, new in items:
            if old == "APPEND":
                block = new
                present = block.strip("\n") in text
                if not reverse:
                    if present:
                        state.append("already")
                    else:
                        text = text.rstrip("\n") + "\n" + block
                        if not text.endswith("\n"):
                            text += "\n"
                        state.append("append")
                else:
                    if not present:
                        state.append("absent")
                    else:
                        text = text.replace(block.rstrip("\n"), "", 1).rstrip("\n") + "\n"
                        state.append("remove")
                continue
            src, dst = (new, old) if reverse else (old, new)
            if (not reverse and text.count(new) == 1) or (reverse and text.count(new) == 0 and text.count(old) >= 1):
                state.append("already")
            elif text.count(src) == 1:
                text = text.replace(src, dst, 1)
                state.append("replace")
            else:
                state.append("ERROR: anchor found %d times: %r" % (text.count(src), src[:60]))
        out = text.replace("\n", "\r\n") if crlf else text
        results.append((rel, state, out.encode("utf-8"), path, crlf))
    return results


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = [a for a in sys.argv[1:] if a.startswith("--")]
    if len(args) != 1:
        print(__doc__)
        return 2
    root = os.path.abspath(args[0])
    apply = "--apply" in flags
    reverse = "--reverse" in flags
    results = plan(root, load_edits(), reverse)
    failed = False
    for item in results:
        rel, state = item[0], item[1]
        if state == "ERROR" or isinstance(state, str):
            print("ERROR  %s: %s" % (rel, item[2]))
            failed = True
            continue
        errors = [s for s in state if s.startswith("ERROR")]
        if errors:
            failed = True
        label = "CRLF" if item[4] else "LF"
        print("%-7s %s [%s] %s" % ("ERROR" if errors else "ok", rel, label, ", ".join(state)))
        for line in errors:
            print("        " + line)
    if failed:
        print("Nothing written: fix the ERROR lines first.")
        return 1
    if not apply:
        print("Dry run only. Re-run with --apply to write.")
        return 0
    for item in results:
        if item[2] is None:
            if "remove" in item[1]:
                os.remove(item[3])
            continue
        os.makedirs(os.path.dirname(item[3]), exist_ok=True)
        with open(item[3], "wb") as handle:
            handle.write(item[2])
    print("Applied%s to %d files." % (" (reverse)" if reverse else "", len(results)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

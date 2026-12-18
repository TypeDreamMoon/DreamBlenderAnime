"""Pin explicitly selected, relocatable inputs. Never execute project files."""
import argparse
import hashlib
import json
import ntpath
from pathlib import Path, PureWindowsPath
import re
import stat
import unicodedata

SCHEMA = "dream-inputs/1"


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key in manifest")
        result[key] = value
    return result


def relative_file(root, name):
    if not isinstance(name, str):
        raise ValueError("expected relative file name")
    path = root
    for part in name.split("/"):
        if (part in ("", ".", "..") or part.endswith((" ", "."))
                or re.search(r'[\\:*?"<>|\x00-\x1f]', part)
                or (ntpath.isreserved(part) if hasattr(ntpath, "isreserved") else PureWindowsPath(part).is_reserved())):
            raise ValueError(f"non-portable path {name!r}")
        path /= part
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"linked input {name!r}")
        if part not in {p.name for p in path.parent.iterdir()}:
            raise ValueError(f"case mismatch {name!r}")
    if not path.is_file() or not path.resolve().is_relative_to(root):
        raise ValueError(f"expected a regular project file {name!r}")
    return path


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def snapshot(root, names):
    seen, files = set(), {}
    for name in names:
        path = relative_file(root, name)
        key = unicodedata.normalize("NFC", name).casefold()
        if key in seen:
            raise ValueError(f"duplicate portable path {name!r}")
        seen.add(key)
        files[name] = digest(path)
    return files


def main(args=None):
    parser = argparse.ArgumentParser(prog="dream.py inputs", description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    pin = sub.add_parser("pin", help="create a new manifest beside the project inputs")
    pin.add_argument("manifest", type=Path)
    pin.add_argument("--source", required=True, help="starting file relative to manifest")
    pin.add_argument("--recipe", required=True, help="rebuild instructions relative to manifest")
    pin.add_argument("--include", action="append", default=[], help="additional file, repeatable")
    check = sub.add_parser("check", help="check names and bytes only")
    check.add_argument("manifest", type=Path)
    job = parser.parse_args(args)
    try:
        root = job.manifest.parent.resolve(strict=True)
        if job.mode == "pin":
            files = snapshot(root, [job.source, job.recipe, *job.include])
            data = dict(schema=SCHEMA, source=job.source, recipe=job.recipe, files=files)
            with job.manifest.open("x", encoding="utf-8", newline="\n") as stream:
                json.dump(data, stream, ensure_ascii=False, sort_keys=True, indent=2)
                stream.write("\n")
            print("Pinned", len(files), "files")
            return
        path = relative_file(root, job.manifest.name)
        data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
        if not isinstance(data, dict) or data.get("schema") != SCHEMA:
            raise ValueError("unknown manifest format")
        files = data.get("files")
        if (not isinstance(files, dict) or not files
                or not all(isinstance(data.get(k), str) and data[k] in files for k in ("source", "recipe"))
                or data["source"] == data["recipe"]):
            raise ValueError("invalid input list")
        actual = snapshot(root, files)
        changed = [name for name in files if files[name] != actual[name]]
        if changed:
            raise ValueError(f"input changed: {changed!r}")
        print("Verified", len(files), "declared files only. Source:", data["source"], "Recipe:", data["recipe"])
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

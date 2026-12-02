"""Save an approved cut and check the scope of its next revision."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

from build import load


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def differences(before, after, path=""):
    """Yield changed JSON pointers. A resized list counts as a change to the list."""
    if type(before) is type(after):
        if isinstance(before, dict):
            for key in sorted(before.keys() | after.keys()):
                child = path + "/" + key.replace("~", "~0").replace("/", "~1")
                if key in before and key in after:
                    yield from differences(before[key], after[key], child)
                else:
                    yield child
            return
        if isinstance(before, list) and len(before) == len(after):
            for i, (old, new) in enumerate(zip(before, after)):
                yield from differences(old, new, f"{path}/{i}")
            return
        if before == after:
            return
    yield path


def save(args):
    project = args.project.resolve()
    timeline = load(project)
    video = args.video.resolve() if args.video else (project.parent / timeline.get("out", "out.mp4")).resolve()
    record = {"format": 1, "project": str(project), "video": str(video),
              "video_sha256": digest(video), "approval": args.approval,
              "brief": args.brief, "allowed_changes": args.allow, "timeline": timeline}
    # Publish a complete record exclusively, including when two agents save at once.
    with tempfile.NamedTemporaryFile(dir=args.record.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        try:
            tmp.write((json.dumps(record, ensure_ascii=False, indent=2) + "\n").encode())
            tmp.close()
            os.link(temp, args.record)
        finally:
            temp.unlink(missing_ok=True)
    print(args.record)


def inspect(args):
    record = json.loads(args.record.read_text(encoding="utf-8"))
    if record["format"] != 1 or digest(Path(record["video"])) != record["video_sha256"]:
        raise ValueError("Cannot verify the approved video. Restore the recorded version.")
    print("Approved:", record["video"], "\nOwner:", record["approval"], "\nBrief:", record["brief"])
    print("Allowed project changes:", ", ".join(record["allowed_changes"]) or "(none)")
    if args.command == "show":
        print("Project base:", Path(record["project"]).parent)
        return
    source = Path(record["project"]).resolve()
    candidate = args.candidate.resolve()
    if candidate.parent != source.parent or candidate == source:
        raise ValueError("Save the revision as a separate project beside the original to preserve relative asset paths.")
    timeline = load(candidate)
    output = (candidate.parent / timeline.get("out", "out.mp4")).resolve()
    if output == Path(record["video"]) or output.exists():
        raise ValueError("Choose an unused output path for the revision.")
    changes = set(differences(record["timeline"], timeline)) - {"/out"}
    unexpected = changes - set(record["allowed_changes"])
    if unexpected:
        raise ValueError("Outside the edit brief: " + ", ".join(sorted(unexpected)))
    print("Within scope:", ", ".join(sorted(changes)) or "(no timeline changes)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    save_cmd = commands.add_parser("save")
    save_cmd.add_argument("project", type=Path)
    save_cmd.add_argument("record", type=Path)
    save_cmd.add_argument("--video", type=Path, help="Exact reviewed render if different from the project output")
    save_cmd.add_argument("--approval", required=True)
    save_cmd.add_argument("--brief", required=True)
    save_cmd.add_argument("--allow", action="append", default=[], help="Exact editable JSON pointer, e.g. /cards/0/anim")
    for name in ("show", "check"):
        cmd = commands.add_parser(name)
        cmd.add_argument("record", type=Path)
        if name == "check":
            cmd.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "save":
            save(args)
        else:
            inspect(args)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()

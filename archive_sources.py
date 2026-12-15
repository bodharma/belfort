"""Read-only export of approved source material from the reference data lake."""

import hashlib
import json
import os
import re
from pathlib import Path

import history
import team_knowledge


def _files(root, suffixes):
    if root.is_symlink() or not root.is_dir():
        raise OSError("Configured archive folder unavailable.")

    # Propagate I/O errors: an unreadable directory must never look like a deletion.
    def fail(error):
        raise error

    for parent, dirs, names in os.walk(root, onerror=fail):
        directory = Path(parent)
        dirs[:] = sorted(
            d
            for d in dirs
            if not d.startswith(".") and not (directory / d).is_symlink()
        )
        for name in sorted(names):
            p = directory / name
            if (
                not name.startswith(".")
                and p.suffix.lower() in suffixes
                and not p.is_symlink()
                and p.is_file()
            ):
                yield p


def files():
    docs = team_knowledge.knowledge_dir()
    if docs.exists() or "BELFORT_KNOWLEDGE_DIR" in os.environ:
        for p in _files(docs, {".md", ".txt"}):
            rel = p.relative_to(docs).as_posix()
            yield "document/" + rel, p, "", rel
    meetings = team_knowledge.meetings_dir()
    if meetings.exists() or "BELFORT_MEETINGS_DIR" in os.environ:
        for p in _files(meetings, {".md", ".txt"}):
            rel = p.relative_to(meetings)
            if len(rel.parts) < 2:
                raise ValueError("Archived transcripts need a customer folder.")
            key = history.customer_key(rel.parts[0])
            yield "meeting/" + rel.as_posix(), p, key, Path(*rel.parts[1:]).as_posix()
    library = history.library_path()
    if "BELFORT_HISTORY_DIR" in os.environ and not library.is_dir():
        raise OSError("Configured history folder unavailable.")
    if library.is_dir():
        for folder in sorted(library.iterdir()):
            if (
                folder.name.startswith("customer-")
                and folder.name.endswith(".calls")
                and not folder.is_symlink()
                and folder.is_dir()
            ):
                key = history.customer_key(folder.name[9:-6])
                for p in sorted(folder.iterdir()):
                    if (
                        not p.name.startswith(".")
                        and p.suffix == ".json"
                        and p.is_file()
                        and not p.is_symlink()
                    ):
                        yield f"call/{key}/{p.stem}", p, key, p.stem


def manifest():
    sources = {}
    for source, path, _, _ in files():
        with path.open("rb") as f:
            digest = hashlib.sha256()
            for block in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(block)
        sources[source] = digest.hexdigest()
    return {"sources": sources}


def read(source, expected):
    for identifier, path, customer, name in files():
        if identifier != source:
            continue
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("Archive source changed during sync.")
        text = raw.decode("utf-8-sig")
        passages = []
        if source.startswith("call/"):
            call = json.loads(text)
            name = f"{call['date'][:10]} · {name}"
            for turn in call["turns"]:
                if turn["source"] == "Meeting audio" and turn["text"].strip():
                    passages.append(
                        {
                            "turn": turn["id"],
                            "quote": turn["text"],
                            "section": "Prior customer call",
                        }
                    )
        else:
            title = Path(name).stem
            lines = text.splitlines()
            frontmatter = bool(
                lines
                and lines[0].strip() == "---"
                and any(row.strip() == "---" for row in lines[1:])
            )
            transcript_heading = "## transcript"
            transcript_only = bool(
                customer and any(s.strip().lower() == transcript_heading for s in lines)
            )
            in_transcript = False
            fence = None
            for n, line in enumerate(lines, 1):
                line = line.strip()
                if frontmatter:
                    if n > 1 and line == "---":
                        frontmatter = False
                    continue
                if transcript_only and line.startswith("## "):
                    in_transcript = line.lower() == transcript_heading
                if transcript_only and not in_transcript:
                    continue
                if line.startswith(("```", "~~~")):
                    if fence is None or line.startswith(fence):
                        fence = None if fence else line[:3]
                    continue
                if not line or fence:
                    continue
                if line.startswith("#") and path.suffix.lower() == ".md":
                    title = line.lstrip("# ").strip() or title
                    continue
                citation = {"line": n, "section": title}
                stamp = (
                    re.fullmatch(r"`\[([^\]]+)\]`\s+\*\*(.+?):\*\*\s+(.+)", line)
                    if customer
                    else None
                )
                if stamp:
                    citation.update(timestamp=stamp[1], speaker=stamp[2])
                    line = stamp[3]
                passages.append(dict(citation, quote=line))
        return {
            "source": identifier,
            "revision": expected,
            "document": name,
            "customer": customer,
            "kind": "meeting" if customer else "document",
            "passages": passages,
        }
    raise ValueError("Archive source no longer exists.")

#!/usr/bin/env python3
"""
update_md.py
------------
Scans the current directory (same folder as tnpsc-notes.html and tnpsc-notes.md)
for all .pdf files, parses their naming convention, checks if they are password
protected, preserves any custom titles/lock flags already in tnpsc-notes.md,
and regenerates tnpsc-notes.md automatically.

Expected PDF Naming Convention:
  <CODE>-<EXAM>-<ROLE>-<BRANCH>-<Title_With_Underscores>.pdf
  Example: 261206-TNEB-AE-EEE-Circuit_Theory.pdf
           261206-CES-AE-Civil-Strength_of_Materials.pdf

Usage:
  python update_md.py
"""

import os
import re
from pathlib import Path

MD_FILENAME = "tnpsc-notes.md"

EXAMS = [
    "TNEB-Assistant Engineer",
    "Combined Engg Services",
]

TAGS = ["EEE", "Mech", "Civil", "AE", "TNEB"]


def is_pdf_encrypted(pdf_path: Path) -> bool:
    """
    Detects if a PDF file is password-protected/encrypted.
    Uses pypdf/PyPDF2 if installed, otherwise checks raw PDF trailer bytes for /Encrypt.
    """
    try:
        import pypdf  # type: ignore
        reader = pypdf.PdfReader(str(pdf_path))
        return reader.is_encrypted
    except ImportError:
        pass

    try:
        import PyPDF2  # type: ignore
        reader = PyPDF2.PdfReader(str(pdf_path))
        return reader.is_encrypted
    except ImportError:
        pass

    # Fallback: scan PDF trailer/header bytes for standard /Encrypt dictionary entry
    try:
        data = pdf_path.read_bytes()
        # Check first 4KB and last 8KB where trailer/cross-ref dictionaries live
        sample = data[:4096] + data[-8192:]
        return b"/Encrypt" in sample
    except OSError:
        return False


def load_existing_metadata(md_path: Path) -> dict:
    """
    Reads existing tnpsc-notes.md so manually customized titles or [LOCKED] flags
    are preserved when new PDFs are added to the folder.
    Returns: { filename: {"title": str, "locked": bool, "exam": str} }
    """
    existing = {}
    if not md_path.exists():
        return existing

    current_exam = None
    line_pattern = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")

    for raw_line in md_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith("## "):
            current_exam = line[3:].strip()
            continue

        match = line_pattern.search(line)
        if match:
            title = match.group(1).strip()
            filename = match.group(2).strip()
            locked = bool(re.search(r"\[LOCKED\]|\(Protected\)", line, re.IGNORECASE))
            existing[filename] = {
                "title": title,
                "locked": locked,
                "exam": current_exam,
            }

    return existing


def parse_pdf_filename(filename: str, existing_meta: dict, pdf_path: Path) -> dict:
    """
    Extracts exam, tags, readable title, and lock status from a PDF filename.
    Example: 261206-TNEB-AE-EEE-Circuit_Theory.pdf
    """
    stem = Path(filename).stem
    parts = stem.split("-")

    # 1. Determine Exam
    exam = "Combined Engg Services"
    upper_stem = stem.upper()
    if "TNEB" in upper_stem:
        exam = "TNEB-Assistant Engineer"
    elif "CES" in upper_stem or "COMBINED" in upper_stem:
        exam = "Combined Engg Services"
    elif filename in existing_meta and existing_meta[filename].get("exam") in EXAMS:
        exam = existing_meta[filename]["exam"]

    # 2. Extract matching Tags in canonical order
    detected_tags = []
    tokens = [t.lower() for t in re.split(r"[-_\s]+", stem)]
    for tag in TAGS:
        if tag.lower() in tokens:
            detected_tags.append(tag)

    # Ensure exam-level defaults if needed
    if exam == "TNEB-Assistant Engineer" and "TNEB" not in detected_tags:
        detected_tags.insert(0, "TNEB")

    # Sort tags cleanly: TNEB, AE, then branch (EEE, Mech, Civil)
    preferred_order = ["TNEB", "AE", "EEE", "Mech", "Civil"]
    detected_tags.sort(key=lambda t: preferred_order.index(t) if t in preferred_order else 99)

    # 3. Determine Title (preserve manual title from existing md if present)
    if filename in existing_meta:
        title = existing_meta[filename]["title"]
    else:
        # Assume parts after code/exam/role/branch form the subject title
        if len(parts) >= 5:
            raw_title = "-".join(parts[4:])
        elif len(parts) > 1:
            raw_title = parts[-1]
        else:
            raw_title = stem
        title = raw_title.replace("_", " ").strip()

    # 4. Determine Lock Status (true if encrypted PDF OR marked [LOCKED] in existing md)
    pdf_encrypted = is_pdf_encrypted(pdf_path)
    prev_locked = existing_meta.get(filename, {}).get("locked", False)
    is_locked = pdf_encrypted or prev_locked

    return {
        "filename": filename,
        "title": title,
        "exam": exam,
        "tags": detected_tags,
        "locked": is_locked,
    }


def generate_markdown(notes_by_exam: dict) -> str:
    """Builds the formatted tnpsc-notes.md string."""
    lines = [
        "---",
        "exams:",
    ]
    for exam in EXAMS:
        lines.append(f"  - {exam}")

    lines.append("tags:")
    for tag in TAGS:
        lines.append(f"  - {tag}")

    lines.extend([
        "---",
        "",
        "# TNPSC Engineering Exam Study Notes",
        "",
    ])

    for exam in EXAMS:
        lines.append(f"## {exam}")
        lines.append("")
        items = notes_by_exam.get(exam, [])
        if not items:
            lines.append("_No PDF notes found in folder for this exam yet._")
            lines.append("")
            continue

        for idx, item in enumerate(items, start=1):
            tags_str = ", ".join(item["tags"]) if item["tags"] else "AE"
            lock_suffix = " [LOCKED]" if item["locked"] else ""
            lines.append(
                f"{idx}. [{item['title']}]({item['filename']}) - `Tags: {tags_str}`{lock_suffix}"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main():
    folder = Path(__file__).resolve().parent
    md_path = folder / MD_FILENAME

    # Find all .pdf files in the same directory
    pdf_files = sorted(
        [f for f in folder.iterdir() if f.is_file() and f.suffix.lower() == ".pdf"],
        key=lambda p: p.name.lower(),
    )

    if not pdf_files:
        print(f"[INFO] No .pdf files found in: {folder}")
        print("[INFO] Place PDF files (e.g., 261206-TNEB-AE-EEE-Circuit_Theory.pdf) here and re-run.")
        return

    existing_meta = load_existing_metadata(md_path)
    notes_by_exam = {exam: [] for exam in EXAMS}

    for pdf_path in pdf_files:
        note = parse_pdf_filename(pdf_path.name, existing_meta, pdf_path)
        notes_by_exam.setdefault(note["exam"], []).append(note)

    updated_md = generate_markdown(notes_by_exam)
    md_path.write_text(updated_md, encoding="utf-8")

    total = sum(len(v) for v in notes_by_exam.values())
    locked_count = sum(1 for v in notes_by_exam.values() for n in v if n["locked"])
    print(f"[SUCCESS] Updated '{MD_FILENAME}' with {total} PDF(s) ({locked_count} password-protected).")
    for exam, items in notes_by_exam.items():
        print(f"  - {exam}: {len(items)} note(s)")


if __name__ == "__main__":
    main()
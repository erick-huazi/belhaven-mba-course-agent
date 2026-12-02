"""Render one Word draft to a new local PDF using an isolated LibreOffice profile."""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
from tempfile import TemporaryDirectory, NamedTemporaryFile
from zipfile import ZipFile, BadZipFile
from xml.etree import ElementTree as ET

from fingerprint_artifact import sha256


def office_program(requested=None):
    if requested:
        selected = shutil.which(str(requested))
        if not selected:
            raise ValueError(f"LibreOffice executable not found: {requested}")
        return str(Path(selected).resolve())
    candidates = ["soffice.com", "libreoffice", "soffice"] if os.name == "nt" else ["libreoffice", "soffice"]
    for program in candidates:
        found = shutil.which(program)
        if found:
            return found
    fallback = ([Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "LibreOffice/program/soffice.com"]
                if os.name == "nt" else [Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")])
    for path in fallback:
        if path.is_file():
            return str(path)
    raise ValueError("LibreOffice was not found. Supply --office PATH or use a PDF exported by the authoring app.")


def check_document(path):
    with ZipFile(path) as package:
        types = ET.fromstring(package.read("[Content_Types].xml"))
        main_type = next((node.get("ContentType") for node in types
                          if node.get("PartName") == "/word/document.xml"), "")
        if main_type != "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml":
            raise ValueError("expected a regular Word .docx main document")
        # Ordinary external hyperlinks are text. Linked images or templates may
        # render differently when the document is copied to a temporary directory.
        for name in package.namelist():
            if not name.endswith(".rels"):
                continue
            for link in ET.fromstring(package.read(name)):
                if link.get("TargetMode") == "External" and not link.get("Type", "").endswith("/hyperlink"):
                    raise ValueError("draft uses externally linked content; use a PDF exported in its source environment")


def run_office(command, timeout):
    options = ({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True})
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **options) as process:
        try:
            output, _ = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                               capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            process.kill()
            process.communicate()
            raise ValueError("LibreOffice timed out; no PDF was published") from None
        if process.returncode:
            raise ValueError(f"LibreOffice exit {process.returncode}: {output.decode(errors='replace')[-600:]}")


def publish_new(candidate, destination):
    # Populate a private file in the destination filesystem before making it visible.
    with NamedTemporaryFile(dir=destination.parent, delete=False) as work:
        staged = Path(work.name)
    try:
        shutil.copyfile(candidate, staged)
        if os.name == "nt":
            os.rename(staged, destination)  # Windows refuses an existing destination.
        else:
            os.link(staged, destination)  # atomic create-if-absent, including another simultaneous run
    finally:
        staged.unlink(missing_ok=True)


def render(source, destination, office=None, timeout=120):
    source, destination = Path(source), Path(destination)
    if source.suffix.lower() != ".docx" or destination.suffix.lower() != ".pdf":
        raise ValueError("supply a Word .docx and a new .pdf destination")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"choose a new PDF path; already exists: {destination}")
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    executable = office_program(office)
    source_hash = sha256(source)
    with TemporaryDirectory(prefix="mba-print-") as folder:
        root = Path(folder)
        draft = root / source.name
        shutil.copyfile(source, draft)
        if sha256(draft) != source_hash:
            raise ValueError("source changed while copying; retry with its saved version")
        check_document(draft)
        output = root / "export"
        output.mkdir()
        profile = root / "profile"
        run_office([executable, "-env:UserInstallation=" + profile.as_uri(), "--headless", "--nologo",
                    "--norestore", "--convert-to", "pdf:writer_pdf_Export", "--outdir", str(output), str(draft)], timeout)
        result = output / draft.with_suffix(".pdf").name
        if not result.is_file():
            raise ValueError("LibreOffice returned without a PDF")
        with result.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise ValueError("renderer output has no PDF signature")
        pdf_hash = sha256(result)
        if sha256(source) != source_hash:
            raise ValueError("source changed during rendering; retry with its saved version")
        publish_new(result, destination)
    return {"status": "rendered", "source": source.name, "source_sha256": source_hash,
            "pdf": destination.name, "pdf_sha256": pdf_hash, "renderer": "LibreOffice Writer"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--office", help="path to the local LibreOffice executable")
    parser.add_argument("--timeout", type=int, default=120, help="seconds allowed for conversion")
    args = parser.parse_args()
    try:
        report = render(args.source, args.destination, args.office, args.timeout)
    except (ValueError, OSError, BadZipFile, KeyError, ET.ParseError) as exc:
        parser.exit(2, f"Cannot render this draft: {exc}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

"""Compare rendered physical pages of two local PDFs. Optionally save changed-page previews."""
import argparse
from contextlib import closing, ExitStack
import json
from math import ceil, isfinite
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from fingerprint_artifact import sha256

SCALE = 1.5
MAX_PIXELS = 16_000_000


def render(document, number, resources):
    if number >= len(document):
        return None, None
    with closing(document[number]) as page:
        size = tuple(page.get_size())
        if not all(isfinite(v) and v > 0 for v in size) or ceil(size[0]*SCALE)*ceil(size[1]*SCALE) > MAX_PIXELS:
            raise ValueError(f"physical page {number + 1}: dimensions exceed the per-page render limit")
        with closing(page.render(scale=SCALE, draw_annots=True, may_draw_forms=True)) as bitmap:
            with closing(bitmap.to_pil()) as raw:
                image = raw.convert("RGB")
            return resources.enter_context(closing(image)), size


def page_difference(left, right, reference_size, final_size):
    from PIL import ImageChops
    if left is None:
        return "extra_page", None
    if right is None:
        return "missing_page", None
    if reference_size != final_size or left.size != right.size:
        return "page_size_changed", None
    with ImageChops.difference(left, right) as delta:
        bbox = delta.getbbox()
    return ("pixels_changed" if bbox else "same_render"), bbox


def save_preview(path, left, right, bbox):
    from PIL import Image, ImageDraw
    width = max(x.width for x in (left, right) if x is not None)
    height = max(x.height for x in (left, right) if x is not None)
    with Image.new("RGB", (width*2+12, height+28), "#ddd") as preview:
        draw = ImageDraw.Draw(preview)
        for x, page, title in ((0, left, "Reference"), (width+12, right, "Final")):
            draw.text((x+5, 6), title, fill="black")
            if page is not None:
                preview.paste(page, (x, 25))
                if bbox:
                    a,b,c,d = bbox
                    draw.rectangle((x+a, 25+b, x+c-1, 25+d-1), outline="red", width=2)
        preview.save(path)


def compare_pages(reference, final, reference_hash=None, diff_dir=None):
    import pypdfium2 as pdfium
    if reference.samefile(final):
        raise ValueError("select a separate reference and candidate PDF")
    if diff_dir is not None and diff_dir.exists():
        raise ValueError("choose a new directory for changed-page previews")
    before, after = sha256(reference), sha256(final)
    if reference_hash is not None and not re.fullmatch(r"[a-fA-F0-9]{64}", reference_hash):
        raise ValueError("reference SHA-256 must have 64 hexadecimal digits")
    result = {"reference_sha256": before, "final_sha256": after, "scale": SCALE,
              "renderer": "PDFium " + str(pdfium.PDFIUM_INFO), "reference_binding": "observed",
              "scope": "RGB raster comparison at this sampling scale in the same renderer; page geometry also compared."}
    if reference_hash:
        if reference_hash.lower() != before:
            return {**result, "status": "reference_changed"}
        result["reference_binding"] = "matched"
    pages = []
    with TemporaryDirectory(dir=diff_dir.parent if diff_dir else None) as tmp:
        with pdfium.PdfDocument(reference) as old, pdfium.PdfDocument(final) as new:
            if not len(old) or not len(new):
                raise ValueError("both PDFs must have at least one page")
            old.init_forms()
            new.init_forms()
            for i in range(max(len(old), len(new))):
                with ExitStack() as resources:
                    left, s1 = render(old, i, resources)
                    right, s2 = render(new, i, resources)
                    status, bbox = page_difference(left, right, s1, s2)
                    row = {"physical_page": i+1, "reference_size": s1, "final_size": s2, "status": status}
                    if bbox:
                        row["bbox_pixels"] = list(bbox)
                    if diff_dir is not None and status != "same_render":
                        name = f"page-{i+1:03d}.png"
                        save_preview(Path(tmp)/name, left, right, bbox)
                        row["preview"] = name
                    pages.append(row)
        if sha256(reference) != before or sha256(final) != after:
            return {**result, "status": "inputs_changed"}
        if diff_dir is not None:
            diff_dir.mkdir(exist_ok=False)
            for preview in Path(tmp).glob("*.png"):
                preview.replace(diff_dir / preview.name)
    changed = [r["physical_page"] for r in pages if r["status"] != "same_render"]
    return {**result, "status": "render_differs" if changed else "same_render",
            "changed_pages": changed, "pages": pages}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("final", type=Path)
    parser.add_argument("--reference-sha256")
    parser.add_argument("--diff-dir", type=Path, help="new directory in an existing parent folder")
    args = parser.parse_args()
    try:
        result = compare_pages(args.reference, args.final, args.reference_sha256, args.diff_dir)
    except (ImportError, OSError, ValueError, RuntimeError) as exc:
        result = {"status": "incomplete", "error": str(exc)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {"same_render": 0, "render_differs": 1, "reference_changed": 1}.get(result["status"], 2)


if __name__ == "__main__":
    raise SystemExit(main())

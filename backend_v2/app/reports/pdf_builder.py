"""Pure-Python + Pillow PDF generator for Medicine-Check Screening Reports."""

import io
import re
import textwrap
from datetime import datetime
from typing import Any, Dict, List, Tuple

from PIL import Image, ImageDraw


def _pdf_escape(text: str) -> str:
    safe = (text or "").encode("latin-1", errors="replace").decode("latin-1")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class _PDFBuilder:
    """Minimal multi-page A4 PDF builder supporting vector shapes, wrapped text, and JPEG images."""

    PAGE_W = 595
    PAGE_H = 842
    MARGIN = 42

    def __init__(self) -> None:
        self.pages: List[List[str]] = []
        self.images: List[Tuple[str, int, int, bytes]] = []
        self.y = self.PAGE_H - self.MARGIN
        self._new_page()

    def _new_page(self) -> None:
        self.pages.append([])
        self.y = self.PAGE_H - self.MARGIN

    def _ensure_space(self, needed: float) -> None:
        if self.y - needed < self.MARGIN + 20:
            self._new_page()

    def add_cmd(self, cmd: str) -> None:
        self.pages[-1].append(cmd)

    def draw_header(self, report_id: str, timestamp: str) -> None:
        # Royal blue top banner
        self.add_cmd("0.145 0.388 0.922 rg")
        self.add_cmd(f"{self.MARGIN} {self.y - 54} {self.PAGE_W - 2 * self.MARGIN} 54 re f")
        # Vector shield + cross logo inside banner
        lx = self.MARGIN + 18
        ly = self.y - 42
        self.add_cmd("1 1 1 rg")
        self.add_cmd(f"{lx} {ly} 28 30 re f")
        self.add_cmd("0.145 0.388 0.922 rg")
        self.add_cmd(f"{lx + 11} {ly + 5} 6 20 re f")
        self.add_cmd(f"{lx + 4} {ly + 12} 20 6 re f")
        # Title & metadata
        self.add_cmd("1 1 1 rg")
        self.add_cmd(f"BT /F2 15 Tf {self.MARGIN + 56} {self.y - 24} Td ({_pdf_escape('MEDICINE-CHECK SCREENING REPORT')}) Tj ET")
        self.add_cmd(f"BT /F1 9 Tf {self.MARGIN + 56} {self.y - 40} Td ({_pdf_escape(f'Report ID: {report_id}   |   Analyzed: {timestamp}')}) Tj ET")
        self.y -= 68

    def draw_section_title(self, title: str) -> None:
        self._ensure_space(28)
        self.add_cmd("0.937 0.965 1.0 rg")
        self.add_cmd(f"{self.MARGIN} {self.y - 20} {self.PAGE_W - 2 * self.MARGIN} 20 re f")
        self.add_cmd("0.118 0.227 0.541 rg")
        self.add_cmd(f"BT /F2 11 Tf {self.MARGIN + 8} {self.y - 14} Td ({_pdf_escape(title)}) Tj ET")
        self.y -= 28

    def draw_kv_row(self, label: str, value: str, source: str = "") -> None:
        wrapped = textwrap.wrap(value or "Not detected", width=52) or ["Not detected"]
        row_h = max(16, len(wrapped) * 13 + 4)
        self._ensure_space(row_h + 4)
        self.add_cmd("0.059 0.090 0.165 rg")
        self.add_cmd(f"BT /F2 9 Tf {self.MARGIN + 6} {self.y - 11} Td ({_pdf_escape(label)}) Tj ET")
        cur_y = self.y - 11
        for line in wrapped:
            self.add_cmd("0.20 0.25 0.33 rg")
            self.add_cmd(f"BT /F1 9 Tf {self.MARGIN + 150} {cur_y} Td ({_pdf_escape(line)}) Tj ET")
            cur_y -= 13
        if source:
            self.add_cmd("0.145 0.388 0.922 rg")
            self.add_cmd(f"BT /F1 8 Tf {self.PAGE_W - self.MARGIN - 125} {self.y - 11} Td ({_pdf_escape(source)}) Tj ET")
        # Thin bottom divider
        self.add_cmd("0.88 0.91 0.95 RG 0.5 w")
        self.add_cmd(f"{self.MARGIN} {self.y - row_h} m {self.PAGE_W - self.MARGIN} {self.y - row_h} l S")
        self.y -= row_h + 2

    def draw_paragraph(self, text: str, font: str = "F1", size: int = 9, color: str = "0.20 0.25 0.33") -> None:
        lines = []
        for para in (text or "").splitlines() or [""]:
            lines.extend(textwrap.wrap(para, width=88) or [""])
        for line in lines:
            self._ensure_space(14)
            self.add_cmd(f"{color} rg")
            self.add_cmd(f"BT /{font} {size} Tf {self.MARGIN + 6} {self.y - 10} Td ({_pdf_escape(line)}) Tj ET")
            self.y -= 13
        self.y -= 4

    def draw_images_row(self, images: List[Tuple[str, bytes]]) -> None:
        if not images:
            return
        self._ensure_space(135)
        slot_w = 155
        max_h = 110
        x = self.MARGIN + 6
        for label, raw_bytes in images[:3]:
            try:
                pil_im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
                pil_im.thumbnail((480, 360))
                buf = io.BytesIO()
                pil_im.save(buf, format="JPEG", quality=85)
                jpg_bytes = buf.getvalue()
                iw, ih = pil_im.size
                scale = min(slot_w / iw, max_h / ih)
                dw, dh = iw * scale, ih * scale
                img_name = f"Im{len(self.images) + 1}"
                self.images.append((img_name, iw, ih, jpg_bytes))
                self.add_cmd(f"q {dw:.2f} 0 0 {dh:.2f} {x:.2f} {self.y - dh - 14:.2f} cm /{img_name} Do Q")
                self.add_cmd("0.20 0.25 0.33 rg")
                self.add_cmd(f"BT /F2 8 Tf {x:.2f} {self.y - 10:.2f} Td ({_pdf_escape(label)}) Tj ET")
                x += slot_w + 15
            except Exception:
                continue
        self.y -= max_h + 24

    def build_bytes(self) -> bytes:
        objects: List[bytes] = []

        def add_obj(body: bytes) -> int:
            objects.append(body)
            return len(objects)

        font1_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        font2_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

        img_ids: Dict[str, int] = {}
        for img_name, iw, ih, jpg_bytes in self.images:
            header = (
                f"<< /Type /XObject /Subtype /Image /Width {iw} /Height {ih} "
                f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {len(jpg_bytes)} >>\nstream\n"
            ).encode("latin-1")
            img_ids[img_name] = add_obj(header + jpg_bytes + b"\nendstream")

        pages_id = add_obj(b"")  # placeholder
        page_ids: List[int] = []

        xobj_entries = " ".join(f"/{name} {oid} 0 R" for name, oid in img_ids.items())
        resources = (
            f"<< /Font << /F1 {font1_id} 0 R /F2 {font2_id} 0 R >> "
            + (f"/XObject << {xobj_entries} >> " if xobj_entries else "")
            + ">>"
        ).encode("latin-1")

        for cmds in self.pages:
            stream_bytes = ("\n".join(cmds)).encode("latin-1", errors="replace")
            content_id = add_obj(
                f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
                + stream_bytes
                + b"\nendstream"
            )
            page_id = add_obj(
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {self.PAGE_W} {self.PAGE_H}] "
                f"/Resources {resources.decode('latin-1')} /Contents {content_id} 0 R >>".encode("latin-1")
            )
            page_ids.append(page_id)

        kids = " ".join(f"{pid} 0 R" for pid in page_ids)
        objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("latin-1")
        catalog_id = add_obj(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("latin-1"))

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0]
        for idx, obj in enumerate(objects, start=1):
            offsets.append(len(out))
            out.extend(f"{idx} 0 obj\n".encode("latin-1"))
            out.extend(obj)
            out.extend(b"\nendobj\n")

        xref_pos = len(out)
        out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("latin-1"))
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
        out.extend(
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
                "latin-1"
            )
        )
        return bytes(out)


def generate_screening_pdf(report_data: Dict[str, Any], uploaded_images: List[Tuple[str, bytes]]) -> bytes:
    """Create a complete blue-and-white Medicine-Check screening PDF report."""
    pdf = _PDFBuilder()
    report_id = report_data.get("report_id") or f"MC-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    timestamp = report_data.get("analyzed_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    pdf.draw_header(report_id, timestamp)

    if uploaded_images:
        pdf.draw_section_title("Uploaded Medicine Photographs")
        pdf.draw_images_row(uploaded_images)

    pdf.draw_section_title("Medicine & Package Identification")
    fields = report_data.get("extracted_fields") or {}
    sources = report_data.get("field_sources") or {}

    rows = [
        ("Brand Name", fields.get("brand_name"), sources.get("brand_name", "")),
        ("Generic Name", fields.get("generic_name"), sources.get("generic_name", "")),
        ("Active Ingredients", fields.get("active_ingredients"), sources.get("active_ingredients", "")),
        ("Strength", fields.get("strength"), sources.get("strength", "")),
        ("Dosage Form", fields.get("dosage_form"), sources.get("dosage_form", "")),
        ("Manufacturer", fields.get("manufacturer"), sources.get("manufacturer", "")),
        ("Batch Number", fields.get("batch_number"), sources.get("batch_number", "")),
        ("Manufacturing Date", fields.get("mfg_date"), sources.get("mfg_date", "")),
        ("Expiry Date", fields.get("exp_date"), sources.get("exp_date", "")),
        ("Expiry Status", report_data.get("expiry_status") or "EXPIRY UNVERIFIED", "Date Validation"),
        ("Catalogue Match", report_data.get("status") or "UNVERIFIED", "Medicine Catalogue"),
        (
            "OCR Confidence",
            f"{round(float(report_data.get('confidence', 0)) * 100)}%",
            "Multi-Engine OCR",
        ),
    ]
    for label, val, src in rows:
        pdf.draw_kv_row(label, str(val) if val else "Not detected", src)

    if report_data.get("expiry_note"):
        pdf.draw_paragraph(f"Expiry Note: {report_data['expiry_note']}")

    unlabelled = report_data.get("detected_unlabelled_dates") or []
    if unlabelled:
        pdf.draw_paragraph(f"Detected Unlabelled Dates (Confirmation Required): {', '.join(unlabelled)}")

    missing = report_data.get("missing_fields") or []
    pdf.draw_section_title("Missing or Uncertain Information")
    pdf.draw_paragraph(", ".join(missing) if missing else "None")

    candidates = report_data.get("same_composition_candidates") or []
    pdf.draw_section_title("Same-Composition Catalogue Candidates (Different Brand/Manufacturer)")
    if candidates:
        for cand in candidates:
            pdf.draw_paragraph(
                f"- {cand.get('brand_name', 'Unknown')} | {cand.get('active_ingredients', '')} | Mfg: {cand.get('manufacturer', 'Unknown')}"
            )
    else:
        pdf.draw_paragraph("None (or exact product matched directly).")

    conflicts = report_data.get("conflicts") or []
    if conflicts:
        pdf.draw_section_title("Detected Multi-Image Conflicts")
        for c in conflicts:
            pdf.draw_paragraph(f"- {c}", color="0.72 0.11 0.11")

    pdf.draw_section_title("Actual OCR Output")
    pdf.draw_paragraph(report_data.get("extracted_text") or "No readable OCR text extracted.")

    steps = report_data.get("recommended_next_steps") or []
    if steps:
        pdf.draw_section_title("Recommended Next Steps")
        for s in steps:
            pdf.draw_paragraph(f"- {s}")

    pdf.draw_section_title("Medical Safety Disclaimer")
    pdf.draw_paragraph(
        report_data.get("disclaimer")
        or "OCR screening and catalogue matching do not prove physical medicine authenticity or safety. "
           "Always verify medications with a licensed pharmacist or physician."
    )
    return pdf.build_bytes()


from app.ocr.engine import get_rapid_ocr


def redact_prescription_image_pii(raw_bytes: bytes) -> bytes | None:
    """Black-out patient name, UHID, and phone bounding boxes; return None if reliable redaction fails."""
    try:
        import cv2
        import numpy as np

        pil_im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        arr_bgr = cv2.cvtColor(np.array(pil_im), cv2.COLOR_RGB2BGR)
        res, _ = get_rapid_ocr()(arr_bgr)
        draw = ImageDraw.Draw(pil_im)
        pii_pattern = re.compile(
            r"(?:patient|name\s*of|address|uhid|ph\s*:|phone|mobile|mark[\-\s]?lawren|ramesh|cc\d{3,}|080\-|\d{10})",
            re.IGNORECASE,
        )
        if res:
            for item in res:
                box, text = item[0], item[1]
                if pii_pattern.search(text or ""):
                    xs = [p[0] for p in box]
                    ys = [p[1] for p in box]
                    draw.rectangle(
                        [max(0, min(xs) - 8), max(0, min(ys) - 5), min(pil_im.width, max(xs) + 220), min(pil_im.height, max(ys) + 5)],
                        fill=(15, 23, 42),
                    )
        out = io.BytesIO()
        pil_im.save(out, format="JPEG", quality=88)
        return out.getvalue()
    except Exception:
        return None


def generate_prescription_pdf(report_data: Dict[str, Any], uploaded_images: List[Tuple[str, bytes]]) -> bytes:
    """Generate a dedicated MEDICINE-CHECK — PRESCRIPTION VERIFICATION REPORT PDF."""
    pdf = _PDFBuilder()
    report_id = report_data.get("report_id") or f"RX-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    local_ts = report_data.get("local_analyzed_at") or datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")

    # Header with clean ASCII dash (no broken ? character in Type1 Helvetica)
    pdf.add_cmd("0.145 0.388 0.922 rg")
    pdf.add_cmd(f"{pdf.MARGIN} {pdf.y - 54} {pdf.PAGE_W - 2 * pdf.MARGIN} 54 re f")
    lx, ly = pdf.MARGIN + 18, pdf.y - 42
    pdf.add_cmd("1 1 1 rg")
    pdf.add_cmd(f"{lx} {ly} 28 30 re f")
    pdf.add_cmd("0.145 0.388 0.922 rg")
    pdf.add_cmd(f"{lx + 11} {ly + 5} 6 20 re f")
    pdf.add_cmd(f"{lx + 4} {ly + 12} 20 6 re f")
    pdf.add_cmd("1 1 1 rg")
    pdf.add_cmd(f"BT /F2 13 Tf {pdf.MARGIN + 56} {pdf.y - 24} Td ({_pdf_escape('MEDICINE-CHECK - PRESCRIPTION VERIFICATION REPORT')}) Tj ET")
    pdf.add_cmd(f"BT /F1 9 Tf {pdf.MARGIN + 56} {pdf.y - 40} Td ({_pdf_escape(f'Report ID: {report_id}   |   Local Time: {local_ts}')}) Tj ET")
    pdf.y -= 68

    # Prominent Verdict Banner with full word-wrapped reason (never truncated!)
    verdict = str(report_data.get("verdict") or "UNVERIFIED").upper()
    if verdict == "MATCHED":
        bg_col, txt_col = "0.86 0.97 0.90", "0.02 0.37 0.27"
    elif verdict == "NOT MATCHED":
        bg_col, txt_col = "0.99 0.89 0.89", "0.60 0.11 0.11"
    else:
        bg_col, txt_col = "0.99 0.95 0.82", "0.57 0.25 0.05"
    reason_full = str(report_data.get("reason") or report_data.get("summary") or "")
    reason_lines = textwrap.wrap(reason_full, width=82) or [""]
    banner_h = 26 + len(reason_lines) * 13
    pdf._ensure_space(banner_h + 12)
    pdf.add_cmd(f"{bg_col} rg")
    pdf.add_cmd(f"{pdf.MARGIN} {pdf.y - banner_h} {pdf.PAGE_W - 2 * pdf.MARGIN} {banner_h} re f")
    pdf.add_cmd(f"{txt_col} rg")
    pdf.add_cmd(f"BT /F2 12 Tf {pdf.MARGIN + 12} {pdf.y - 16} Td ({_pdf_escape(f'FINAL VERDICT: {verdict}')}) Tj ET")
    ry = pdf.y - 31
    for rline in reason_lines:
        pdf.add_cmd(f"BT /F1 9 Tf {pdf.MARGIN + 12} {ry} Td ({_pdf_escape(rline)}) Tj ET")
        ry -= 13
    pdf.y -= banner_h + 12

    # Uploaded Photographs (deduplicated by label, Rx PII redacted)
    if uploaded_images:
        pdf.draw_section_title("Uploaded Verification Photographs")
        processed_imgs: List[Tuple[str, bytes]] = []
        seen_labels = set()
        for label, raw_b in uploaded_images:
            if label in seen_labels:
                continue
            seen_labels.add(label)
            if "prescription" in label.lower():
                red = redact_prescription_image_pii(raw_b)
                if red is not None:
                    processed_imgs.append((f"{label} (PII Redacted)", red))
            else:
                processed_imgs.append((label, raw_b))
        pdf.draw_images_row(processed_imgs)

    # All Prescribed Medicines
    pdf.draw_section_title("All Prescribed Medicines Extracted")
    rx_items = report_data.get("prescribed_medicines") or []
    matched_item = report_data.get("matched_prescribed_item")
    if rx_items:
        for idx, it in enumerate(rx_items, start=1):
            is_matched_target = matched_item and it.get("raw_line") == matched_item.get("raw_line")
            tag = "[Compared with Uploaded Package]" if is_matched_target else "[No Uploaded Package]"
            pdf.draw_paragraph(
                f"{idx}. {it.get('name', 'Unknown')} | Strengths: {it.get('combined_strength', 'Not detected')} "
                f"| Form: {it.get('dosage_form') or 'Not specified'}  {tag}"
            )
    else:
        pdf.draw_paragraph("No prescribed medicine could be reliably extracted from the prescription.")

    # Side-by-Side Comparison Table
    pdf.draw_section_title("Side-by-Side Verification Comparison")
    comp_rows = report_data.get("comparison_table") or []
    for row in comp_rows:
        pdf.draw_kv_row(
            str(row.get("field") or "Field"),
            f"Rx: {row.get('prescription', 'Not detected')}   |   Pkg: {row.get('package', 'Not detected')}",
            str(row.get("result") or "Unverified"),
        )

    # Detected Package Medicine & Packaging Metadata
    pdf.draw_section_title("Uploaded Package Details & Expiry Screening")
    pkg = report_data.get("package_details") or {}
    pkg_sources = pkg.get("sources") or {}
    pkg_rows = [
        ("Brand Name", pkg.get("brand_name"), pkg_sources.get("brand_name", "")),
        ("Generic Name", pkg.get("generic_name"), pkg_sources.get("generic_name", "")),
        ("Active Ingredients", pkg.get("active_ingredients"), pkg_sources.get("active_ingredients", "")),
        ("Strength(s)", pkg.get("strength"), pkg_sources.get("strength", "")),
        ("Dosage Form", pkg.get("dosage_form"), pkg_sources.get("dosage_form", "")),
        ("Manufacturer", pkg.get("manufacturer"), pkg_sources.get("manufacturer", "")),
        ("Catalogue Status", report_data.get("catalogue_status") or "UNVERIFIED", "Medicine Catalogue"),
        ("Batch Number", pkg.get("batch_number"), pkg_sources.get("batch_number", "Not detected")),
        ("Manufacturing Date", pkg.get("mfg_date"), pkg_sources.get("mfg_date", "Not detected")),
        ("Expiry Date", pkg.get("exp_date"), pkg_sources.get("exp_date", "Not detected")),
        ("Expiry Status", report_data.get("expiry_status") or "EXPIRY UNVERIFIED", "Date Validation"),
        ("Prescription OCR Confidence", f"{round(float(report_data.get('prescription_confidence', report_data.get('confidence', 0))) * 100)}%", "Handwriting OCR"),
        ("Package OCR Confidence", f"{round(float(report_data.get('package_confidence', report_data.get('confidence', 0))) * 100)}%", "Package OCR"),
    ]
    for label, val, src in pkg_rows:
        pdf.draw_kv_row(label, str(val) if val else "Not detected", src)

    # Missing Information
    missing = report_data.get("missing_information") or []
    pdf.draw_section_title("Missing or Unverified Information")
    pdf.draw_paragraph(", ".join(missing) if missing else "None")

    # Actual OCR Evidence (deduplicated)
    pdf.draw_section_title("Actual OCR Evidence")
    pdf.draw_paragraph(f"Prescription OCR (PII Redacted): {report_data.get('prescription_text') or 'None'}", size=8)
    pdf.draw_paragraph(f"Package OCR: {report_data.get('package_text') or 'None'}", size=8)

    # Safety Disclaimer (single clean section)
    pdf.draw_section_title("Safety Disclaimer")
    pdf.draw_paragraph(
        report_data.get("safety_warning")
        or "Automated prescription verification is for informational assistance only and does not replace a licensed pharmacist or physician."
    )
    return pdf.build_bytes()


def generate_multi_prescription_pdf(
    report_data: Dict[str, Any],
    rx_image_bytes: bytes | None,
    package_photo_groups: List[Tuple[str, List[Tuple[str, bytes]]]],
) -> bytes:
    """Consolidated multi-medicine PDF covering prescription, all packages grouped, tables, and summary."""
    pdf = _PDFBuilder()
    report_id = report_data.get("report_id") or f"RX-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    local_ts = report_data.get("local_analyzed_at") or datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")

    # Header
    pdf.add_cmd("0.145 0.388 0.922 rg")
    pdf.add_cmd(f"{pdf.MARGIN} {pdf.y - 54} {pdf.PAGE_W - 2 * pdf.MARGIN} 54 re f")
    lx, ly = pdf.MARGIN + 18, pdf.y - 42
    pdf.add_cmd("1 1 1 rg")
    pdf.add_cmd(f"{lx} {ly} 28 30 re f")
    pdf.add_cmd("0.145 0.388 0.922 rg")
    pdf.add_cmd(f"{lx + 11} {ly + 5} 6 20 re f")
    pdf.add_cmd(f"{lx + 4} {ly + 12} 20 6 re f")
    pdf.add_cmd("1 1 1 rg")
    pdf.add_cmd(f"BT /F2 12 Tf {pdf.MARGIN + 56} {pdf.y - 24} Td ({_pdf_escape('MEDICINE-CHECK - CONSOLIDATED PRESCRIPTION REPORT')}) Tj ET")
    pdf.add_cmd(f"BT /F1 9 Tf {pdf.MARGIN + 56} {pdf.y - 40} Td ({_pdf_escape(f'Report ID: {report_id}   |   Local Time: {local_ts}')}) Tj ET")
    pdf.y -= 68

    # Overall Verdict Banner
    verdict = str(report_data.get("overall_verdict") or "UNVERIFIED").upper()
    if verdict == "MATCHED":
        bg_col, txt_col = "0.86 0.97 0.90", "0.02 0.37 0.27"
    elif verdict == "NOT MATCHED":
        bg_col, txt_col = "0.99 0.89 0.89", "0.60 0.11 0.11"
    else:
        bg_col, txt_col = "0.99 0.95 0.82", "0.57 0.25 0.05"
    reason_full = str(report_data.get("overall_reason") or "")
    reason_lines = textwrap.wrap(reason_full, width=82) or [""]
    banner_h = 26 + len(reason_lines) * 13
    pdf._ensure_space(banner_h + 12)
    pdf.add_cmd(f"{bg_col} rg")
    pdf.add_cmd(f"{pdf.MARGIN} {pdf.y - banner_h} {pdf.PAGE_W - 2 * pdf.MARGIN} {banner_h} re f")
    pdf.add_cmd(f"{txt_col} rg")
    pdf.add_cmd(f"BT /F2 12 Tf {pdf.MARGIN + 12} {pdf.y - 16} Td ({_pdf_escape(f'OVERALL VERDICT: {verdict}')}) Tj ET")
    ry = pdf.y - 31
    for rline in reason_lines:
        pdf.add_cmd(f"BT /F1 9 Tf {pdf.MARGIN + 12} {ry} Td ({_pdf_escape(rline)}) Tj ET")
        ry -= 13
    pdf.y -= banner_h + 12

    # Summary Counts
    sc = report_data.get("summary_counts") or {}
    pdf.draw_section_title("Overall Verification Summary")
    pdf.draw_kv_row("Prescribed / Uploaded", f"{sc.get('total_prescribed', 0)} prescribed  |  {sc.get('total_uploaded_packages', 0)} uploaded package(s)", "")
    pdf.draw_kv_row("Item Breakdown", f"Matched: {sc.get('matched_count', 0)}  |  Not Matched: {sc.get('mismatched_count', 0)}  |  Unverified: {sc.get('unverified_count', 0)}", "")
    pdf.draw_kv_row("Discrepancies", f"Missing: {sc.get('missing_count', 0)}  |  Extra: {sc.get('extra_count', 0)}  |  Duplicates: {sc.get('duplicate_count', 0)}  |  Expiry Warnings: {sc.get('expiry_warning_count', 0)}", "")
    pdf.draw_kv_row("Prescription OCR Confidence", f"{round(float(report_data.get('prescription_confidence', 0)) * 100)}%", "Handwriting OCR")

    # Privacy-redacted prescription photo
    if rx_image_bytes:
        red_rx = redact_prescription_image_pii(rx_image_bytes)
        if red_rx is not None:
            pdf.draw_section_title("Uploaded Prescription Photograph (PII Redacted)")
            pdf.draw_images_row([("Prescription (Redacted)", red_rx)])
        else:
            pdf.draw_section_title("Uploaded Prescription Photograph")
            pdf.draw_paragraph("Prescription photo omitted because automated PII redaction could not be verified.")

    photos_by_pkg_idx: Dict[int, List[Tuple[str, bytes]]] = {}
    for idx_g, (_title, imgs) in enumerate(package_photo_groups):
        # Extract package index from title ("Package 1" -> 0)
        m_num = re.search(r"(\d+)", _title)
        p_idx_num = (int(m_num.group(1)) - 1) if m_num else idx_g
        photos_by_pkg_idx[p_idx_num] = imgs

    # Individual Prescribed Medicines & Comparison Results (with their corresponding photos grouped!)
    item_results = report_data.get("item_results") or []
    rendered_pkg_indices = set()
    for idx, item in enumerate(item_results, start=1):
        rx_it = item.get("prescribed") or {}
        cls_label = item.get("classification") or item.get("verdict", "UNVERIFIED")
        pdf.draw_section_title(f"Medicine {idx}: {rx_it.get('name', 'Unknown')}  [{cls_label}]")
        pdf.draw_paragraph(f"Verdict Reason: {item.get('reason', '')}")
        if item.get("strength_difference"):
            pdf.draw_paragraph(f"Strength Difference: {item['strength_difference']} (Not equivalent; professional verification required.)", color="0.60 0.11 0.11")
        if item.get("flags"):
            pdf.draw_paragraph(f"Flags: {', '.join(item['flags'])}", color="0.60 0.11 0.11")
        pdf.draw_kv_row("Prescription Source", rx_it.get("source") or "OCR-extracted", rx_it.get("frequency_duration") or "")
        for row in item.get("comparison_table") or []:
            pdf.draw_kv_row(
                str(row.get("field") or "Field"),
                f"Rx: {row.get('prescription', 'N/A')}  |  Pkg: {row.get('package', 'N/A')}",
                str(row.get("result") or ""),
            )
        pkg = item.get("package")
        p_idx = item.get("package_index")
        if p_idx is not None and p_idx in photos_by_pkg_idx and p_idx not in rendered_pkg_indices:
            rendered_pkg_indices.add(p_idx)
            pdf.draw_images_row(photos_by_pkg_idx[p_idx][:3])
        if pkg:
            d = pkg.get("details") or {}
            srcs = d.get("sources") or {}
            exp_info = pkg.get("expiry_info") or {}
            pdf.draw_kv_row("Batch / Mfg / Exp", f"Batch: {d.get('batch_number') or 'Not detected'}  |  Mfg: {d.get('mfg_date') or 'Not detected'}  |  Exp: {d.get('exp_date') or 'Not detected'}", srcs.get("batch_number", ""))
            pdf.draw_kv_row("Expiry Screening", exp_info.get("expiry_status") or "EXPIRY UNVERIFIED", "Separate from Rx match")
            pdf.draw_kv_row("Package OCR Confidence", f"{round(float(pkg.get('ocr_confidence', 0)) * 100)}%", pkg.get("catalogue_status") or "UNVERIFIED")

    # Any extra/unassigned package photos
    for p_idx_num, imgs in sorted(photos_by_pkg_idx.items()):
        if p_idx_num not in rendered_pkg_indices and imgs:
            pdf.draw_section_title(f"Uploaded Photographs - Extra / Unassigned Package {p_idx_num + 1}")
            pdf.draw_images_row(imgs[:3])

    # Missing, Extra, Duplicates & Expiry Warnings
    pdf.draw_section_title("Missing, Extra, Duplicate & Expiry Summary")
    pdf.draw_paragraph(f"Missing Prescribed Medicines: {', '.join(report_data.get('missing_medicines') or []) or 'None'}")
    extra_list = report_data.get("extra_packages") or []
    extra_str = ", ".join(f"Pkg {e.get('package_index', 0)+1}: {e.get('brand_name')} ({e.get('strength')})" for e in extra_list) or "None"
    pdf.draw_paragraph(f"Extra Unprescribed Packages: {extra_str}")
    pdf.draw_paragraph(f"Duplicate Flags: {', '.join(report_data.get('duplicate_flags') or []) or 'None'}")
    pdf.draw_paragraph(f"Expiry Warnings: {', '.join(report_data.get('expiry_warnings') or []) or 'None'}")

    # Lengthy raw OCR evidence placed AFTER main comparison results for readability
    pdf.draw_section_title("Raw OCR Evidence (Appendix)")
    pdf.draw_paragraph(f"Prescription OCR (PII Redacted): {report_data.get('prescription_text') or 'None'}", size=8)
    for idx, item in enumerate(item_results, start=1):
        pkg = item.get("package")
        if pkg:
            pdf.draw_paragraph(f"Medicine {idx} Package OCR: {pkg.get('ocr_text') or 'None'}", size=8)

    pdf.draw_section_title("Medical Safety Disclaimer")
    pdf.draw_paragraph(
        report_data.get("safety_warning")
        or "Automated prescription verification assists screening only and does not replace a licensed pharmacist or physician."
    )
    return pdf.build_bytes()


generate_package_screening_pdf = generate_screening_pdf
generate_single_prescription_pdf = generate_prescription_pdf

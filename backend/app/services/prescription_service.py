import re
from typing import List, Optional, Tuple
from app.schemas.prescription import (
    IngredientStrength,
    PrescriptionExtracted,
    PrescriptionConfirmRequest,
    PackageExtracted,
    PatientProfile,
    FieldComparison,
    PrescriptionCompareResponse,
    AutoVerifyRow,
    AutoVerifyResponse,
)
from app.services import ocr_service, brand_mapping_service

PRESCRIPTION_ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".pdf"}
PACKAGE_ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def extract_text_from_pdf(content: bytes, max_pages: int = 5) -> Tuple[str, int, bool]:
    """Extract native text from PDF pages, falling back to pypdfium2 page rendering + OCR for scanned pages."""
    import io
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(content)
    except Exception as exc:
        raise ValueError(f"Corrupted or unreadable PDF: {exc}") from exc

    page_count = len(pdf)
    if page_count == 0:
        raise ValueError("PDF contains no pages.")

    texts: List[str] = []
    any_ocr_ok = True
    for idx in range(min(page_count, max_pages)):
        page = pdf[idx]
        native = ""
        try:
            native = page.get_textpage().get_text_bounded().strip()
        except Exception:
            native = ""

        if len(native) >= 10:
            texts.append(native)
        else:
            bitmap = page.render(scale=2.0)
            pil_img = bitmap.to_pil()
            buf = io.BytesIO()
            pil_img.save(buf, format="PNG")
            ocr_txt, _, ok = ocr_service.run_ocr_multi_psm_with_evidence(buf.getvalue())
            if not ok:
                any_ocr_ok = False
            if ocr_txt:
                texts.append(ocr_txt)

    return "\n".join(texts).strip(), page_count, any_ocr_ok


def validate_prescription_file(content: bytes, filename: str, max_size_mb: int = 10) -> Tuple[bool, str]:
    if not content:
        return False, "Uploaded prescription file is empty."
    if len(content) > max_size_mb * 1024 * 1024:
        return False, f"File exceeds maximum allowed size of {max_size_mb} MB."
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in PRESCRIPTION_ALLOWED_EXT:
        return False, "Unsupported prescription format. Allowed: JPG, JPEG, PNG, PDF."
    if ext == ".pdf":
        if not content.startswith(b"%PDF"):
            return False, "Invalid PDF file content."
        return True, "OK"
    return ocr_service.validate_image_bytes(content, filename, max_size_mb=max_size_mb)


def _normalize_text(val: Optional[str]) -> str:
    if not val:
        return ""
    return re.sub(r"\s+", " ", val.strip().lower())


def _normalize_strength(val: Optional[str]) -> str:
    """Normalize strength strings with unit-aware conversion (mcg/mg/g and mg/ml concentrations)."""
    if not val:
        return ""
    cleaned = re.sub(r"\s+", "", val.strip().lower())

    # Concentration: e.g. 100mg/5ml or 20mg/ml or 500mcg/ml
    conc_match = re.fullmatch(r"(\d+(?:\.\d+)?)(mcg|mg|g)/(?:(\d+(?:\.\d+)?))?ml", cleaned)
    if conc_match:
        num = float(conc_match.group(1))
        unit = conc_match.group(2)
        denom = float(conc_match.group(3)) if conc_match.group(3) else 1.0
        if unit == "mcg":
            num /= 1000.0
        elif unit == "g":
            num *= 1000.0
        mg_per_ml = num / denom if denom else num
        formatted = f"{mg_per_ml:.6f}".rstrip("0").rstrip(".")
        return f"{formatted}mg/ml"

    # Mass: mcg, mg, g -> canonical mg
    mass_match = re.fullmatch(r"(\d+(?:\.\d+)?)(mcg|mg|g)", cleaned)
    if mass_match:
        num = float(mass_match.group(1))
        unit = mass_match.group(2)
        if unit == "mcg":
            num /= 1000.0
        elif unit == "g":
            num *= 1000.0
        formatted = f"{num:.6f}".rstrip("0").rstrip(".")
        return f"{formatted}mg"

    return cleaned


def _parse_ingredients_from_text(text: str) -> List[IngredientStrength]:
    """Extract ingredient + strength pairs from text (supports combination medicines separated by '+' or '/')."""
    ingredients: List[IngredientStrength] = []
    # Match patterns like "Paracetamol 650 mg" or "Amoxicillin 500mg + Clavulanic Acid 125mg"
    pattern = re.compile(
        r"([A-Za-z][A-Za-z \-]{2,40}?)\s+(\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%))",
        re.IGNORECASE,
    )
    for match in pattern.finditer(text):
        name = re.sub(r"^(?:tab\.?|cap\.?|syrup|inj\.?|rx)\s+", "", match.group(1).strip(), flags=re.IGNORECASE)
        strength = match.group(2).strip()
        if name:
            ingredients.append(IngredientStrength(name=name, strength=strength))
    return ingredients


def _extract_dosage_form(text: str) -> Optional[str]:
    match = re.search(
        r"\b(Tablet|Capsule|Syrup|Injection|Suspension|Cream|Ointment|Drops|Inhaler)\b",
        text,
        re.IGNORECASE,
    )
    return match.group(1).capitalize() if match else None


def _pick_medicine_name(lines: List[str], ingredients: Optional[List[IngredientStrength]] = None) -> Optional[str]:
    header_noise = re.compile(
        r"(?:\b(?:clinic|hospital|medical\s+centre|dr\.?|doctor|patient|date|age|sex|address|phone|reg\.?\s*no|avenue|road|street|lane|nagar|bengaluru|bangalore|mumbai|delhi|chennai|hyderabad|kolkata|india)\b|\b\d{6}\b|^\d+\s+[A-Za-z])",
        re.IGNORECASE,
    )
    # Prefer a line that mentions an extracted ingredient
    if ingredients:
        ing_names = [_normalize_text(i.name) for i in ingredients]
        for line in lines:
            if not header_noise.search(line) and any(n in line.lower() for n in ing_names):
                return line
    for line in lines:
        cleaned = line.strip()
        if (
            not header_noise.search(cleaned)
            and len(cleaned) >= 4
            and re.search(r"[A-Za-z]{3,}", cleaned)
            and not re.match(r"^[^A-Za-z0-9]", cleaned)
            and not re.fullmatch(r"[A-Za-z0-9@]{1,6}", cleaned)
        ):
            return cleaned
    return ingredients[0].name if ingredients else None


def extract_prescription_from_text(raw_text: str, ocr_available: bool = True) -> PrescriptionExtracted:
    all_lines = [l.strip() for l in raw_text.splitlines() if l.strip()]
    # If an Rx marker is present, focus on lines from Rx onwards
    rx_idx = None
    for idx, line in enumerate(all_lines):
        if re.search(r"\bRx\b", line, re.IGNORECASE):
            rx_idx = idx
            break
    lines = all_lines[rx_idx:] if rx_idx is not None else all_lines
    joined = "\n".join(lines)

    ingredients = _parse_ingredients_from_text(joined)
    medicine_name = _pick_medicine_name(lines, ingredients=ingredients)
    dosage_form = _extract_dosage_form(joined)

    freq_match = re.search(
        r"\b(OD|BD|TDS|QID|once daily|twice daily|thrice daily|every\s+\d+\s+hours?(?:\s+as\s+needed)?|\d-\d-\d)\b",
        joined,
        re.IGNORECASE,
    )
    route_match = re.search(r"\b(Oral|by mouth|IV|IM|Topical|Subcutaneous|Ophthalmic)\b", joined, re.IGNORECASE)
    dur_match = re.search(r"\b(\d+\s*(?:days?|weeks?|months?))\b", joined, re.IGNORECASE)
    dose_match = re.search(r"\b(\d+\s*(?:tablet|tab|capsule|cap|ml|drops?)s?)\b", joined, re.IGNORECASE)

    uncertain: List[str] = []
    if not medicine_name:
        uncertain.append("medicine_name")
    if not ingredients:
        uncertain.append("active_ingredients")
    elif any(not ing.strength for ing in ingredients):
        uncertain.append("strength")
    if not dosage_form:
        uncertain.append("dosage_form")

    return PrescriptionExtracted(
        medicine_name=medicine_name,
        active_ingredients=ingredients,
        dosage_form=dosage_form,
        prescribed_dose=dose_match.group(1) if dose_match else None,
        frequency=freq_match.group(1) if freq_match else None,
        route=route_match.group(1) if route_match else None,
        duration=dur_match.group(1) if dur_match else None,
        raw_text=raw_text,
        uncertain_fields=uncertain,
        ocr_available=ocr_available,
    )


def extract_package_from_text(raw_text: str, ocr_available: bool = True) -> PackageExtracted:
    lines = [l.strip() for l in raw_text.splitlines() if l.strip()]
    joined = "\n".join(lines)

    ingredients = _parse_ingredients_from_text(joined)
    medicine_name = _pick_medicine_name(lines, ingredients=ingredients)
    dosage_form = _extract_dosage_form(joined)
    mfg_match = re.search(r"(?:Mfd\.?\s*by|Manufactured\s*by)\s*[:\-]?\s*([^\n]{3,80})", joined, re.IGNORECASE)

    uncertain: List[str] = []
    if not medicine_name:
        uncertain.append("medicine_name")
    if not ingredients:
        uncertain.append("active_ingredients")
    elif any(not ing.strength for ing in ingredients):
        uncertain.append("strength")
    if not dosage_form:
        uncertain.append("dosage_form")

    return PackageExtracted(
        medicine_name=medicine_name,
        active_ingredients=ingredients,
        dosage_form=dosage_form,
        manufacturer=mfg_match.group(1).strip() if mfg_match else None,
        raw_text=raw_text,
        uncertain_fields=uncertain,
        ocr_available=ocr_available,
    )


def compare_prescription_and_package(
    prescription: PrescriptionConfirmRequest,
    package: PackageExtracted,
    patient_profile: Optional[PatientProfile] = None,
) -> PrescriptionCompareResponse:
    comparisons: List[FieldComparison] = []
    matched: List[str] = []
    mismatched: List[str] = []
    unknown: List[str] = []

    safety_warning = (
        "This comparison is an informational aid only. Always confirm with a qualified "
        "pharmacist or doctor before taking any medicine, especially if the result is "
        "DIFFERENT or NOT_MATCHED."
    )

    if not prescription.confirmed:
        return PrescriptionCompareResponse(
            result="NOT_MATCHED",
            summary="Prescription details have not been confirmed by the user.",
            field_comparisons=[
                FieldComparison(
                    field="Prescription Confirmation",
                    status="UNKNOWN",
                    prescription_value="Unconfirmed",
                    package_value=package.medicine_name,
                    note="User confirmation is required before comparing.",
                )
            ],
            matched_fields=[],
            mismatched_fields=[],
            unknown_fields=["Prescription Confirmation"],
            safety_warning=safety_warning,
        )

    # 1. Active ingredients & individual strengths
    rx_ings = prescription.active_ingredients
    pkg_ings = package.active_ingredients

    if not rx_ings or not pkg_ings:
        unknown.append("Active Ingredients & Strengths")
        comparisons.append(
            FieldComparison(
                field="Active Ingredients & Strengths",
                status="UNKNOWN",
                prescription_value=", ".join(f"{i.name} {i.strength or ''}".strip() for i in rx_ings) or None,
                package_value=", ".join(f"{i.name} {i.strength or ''}".strip() for i in pkg_ings) or None,
                note="Missing active ingredient information on prescription or package.",
            )
        )
    else:
        rx_map = {_normalize_text(i.name): _normalize_strength(i.strength) for i in rx_ings}
        pkg_map = {_normalize_text(i.name): _normalize_strength(i.strength) for i in pkg_ings}

        if set(rx_map.keys()) != set(pkg_map.keys()):
            mismatched.append("Active Ingredients")
            comparisons.append(
                FieldComparison(
                    field="Active Ingredients",
                    status="MISMATCHED",
                    prescription_value=", ".join(f"{i.name}" for i in rx_ings),
                    package_value=", ".join(f"{i.name}" for i in pkg_ings),
                    note="Active ingredient composition does not match.",
                )
            )
        else:
            matched.append("Active Ingredients")
            comparisons.append(
                FieldComparison(
                    field="Active Ingredients",
                    status="MATCHED",
                    prescription_value=", ".join(f"{i.name}" for i in rx_ings),
                    package_value=", ".join(f"{i.name}" for i in pkg_ings),
                    note="All active ingredients match.",
                )
            )

            # Check every ingredient's individual strength
            missing_strength = any(not v for v in rx_map.values()) or any(not v for v in pkg_map.values())
            if missing_strength:
                unknown.append("Strength")
                comparisons.append(
                    FieldComparison(
                        field="Strength",
                        status="UNKNOWN",
                        prescription_value=", ".join(f"{i.name} {i.strength or '?'}" for i in rx_ings),
                        package_value=", ".join(f"{i.name} {i.strength or '?'}" for i in pkg_ings),
                        note="Strength is missing for one or more ingredients.",
                    )
                )
            elif rx_map != pkg_map:
                mismatched.append("Strength")
                comparisons.append(
                    FieldComparison(
                        field="Strength",
                        status="MISMATCHED",
                        prescription_value=", ".join(f"{i.name} {i.strength}" for i in rx_ings),
                        package_value=", ".join(f"{i.name} {i.strength}" for i in pkg_ings),
                        note="One or more ingredient strengths do not match.",
                    )
                )
            else:
                matched.append("Strength")
                comparisons.append(
                    FieldComparison(
                        field="Strength",
                        status="MATCHED",
                        prescription_value=", ".join(f"{i.name} {i.strength}" for i in rx_ings),
                        package_value=", ".join(f"{i.name} {i.strength}" for i in pkg_ings),
                        note="All individual ingredient strengths match.",
                    )
                )

    # 2. Dosage Form
    if not prescription.dosage_form or not package.dosage_form:
        unknown.append("Dosage Form")
        comparisons.append(
            FieldComparison(
                field="Dosage Form",
                status="UNKNOWN",
                prescription_value=prescription.dosage_form,
                package_value=package.dosage_form,
                note="Dosage form is missing on prescription or package.",
            )
        )
    elif _normalize_text(prescription.dosage_form) != _normalize_text(package.dosage_form):
        mismatched.append("Dosage Form")
        comparisons.append(
            FieldComparison(
                field="Dosage Form",
                status="MISMATCHED",
                prescription_value=prescription.dosage_form,
                package_value=package.dosage_form,
                note="Dosage form does not match.",
            )
        )
    else:
        matched.append("Dosage Form")
        comparisons.append(
            FieldComparison(
                field="Dosage Form",
                status="MATCHED",
                prescription_value=prescription.dosage_form,
                package_value=package.dosage_form,
                note="Dosage form matches.",
            )
        )

    # Final deterministic verdict
    if mismatched:
        result = "DIFFERENT"
        summary = "Reliable evidence shows a mismatch in active ingredients, strength, or dosage form."
    elif unknown:
        result = "NOT_MATCHED"
        summary = "Essential information is missing or uncertain; a safe comparison cannot be completed."
    else:
        result = "SAME"
        summary = "Confirmed prescription active ingredients, strengths, and dosage form match the package."

    safety_alerts: List[str] = []
    if patient_profile:
        is_child = (patient_profile.age_years is not None and patient_profile.age_years < 18) or (
            patient_profile.age_category == "child"
        )
        is_older = (patient_profile.age_years is not None and patient_profile.age_years >= 60) or (
            patient_profile.age_category == "older_adult"
        )
        if is_child:
            safety_alerts.append(
                "Child profile: Age alone is never sufficient to calculate a pediatric dose. "
                "Confirm weight-based dosing directly with a pediatrician or pharmacist."
            )
        if is_older:
            safety_alerts.append(
                "Older-adult profile: Senior citizens may be more sensitive to side effects or "
                "multi-medicine interactions. Review with a doctor or pharmacist."
            )
        if patient_profile.known_allergies:
            pkg_ing_names = [_normalize_text(i.name) for i in package.active_ingredients]
            for allergy in patient_profile.known_allergies:
                norm_allergy = _normalize_text(allergy)
                if norm_allergy and any(norm_allergy in ing for ing in pkg_ing_names):
                    safety_alerts.append(
                        f"CONFIRMED ALLERGY ALERT: Package ingredient matches reported allergy '{allergy}'. "
                        "Do not take without immediate doctor/pharmacist confirmation."
                    )

    return PrescriptionCompareResponse(
        result=result,
        summary=summary,
        field_comparisons=comparisons,
        matched_fields=matched,
        mismatched_fields=mismatched,
        unknown_fields=unknown,
        safety_alerts=safety_alerts,
        safety_warning=safety_warning,
    )


def _extract_release_type(text: str) -> Optional[str]:
    if re.search(r"\b(SR|ER|CR|XR|MR|Sustained\s+Release|Extended\s+Release|Modified\s+Release|Controlled\s+Release)\b", text, re.IGNORECASE):
        return "Modified-release"
    if re.search(r"\b(IR|Immediate\s+Release)\b", text, re.IGNORECASE):
        return "Immediate-release"
    return None


def verify_prescription_and_package_photos(
    rx_raw_text: str,
    pkg_front_text: str,
    pkg_back_text: str,
    rx_ocr_available: bool = True,
    pkg_ocr_available: bool = True,
) -> AutoVerifyResponse:
    """Combine front + back package OCR, compare against prescription OCR, and return structured table."""
    rx = extract_prescription_from_text(rx_raw_text, ocr_available=rx_ocr_available)
    combined_pkg_text = f"{pkg_front_text}\n{pkg_back_text}".strip()
    pkg = extract_package_from_text(combined_pkg_text, ocr_available=pkg_ocr_available)

    # Cautious brand-to-composition enrichment when printed generic composition is missing
    brand_info = brand_mapping_service.lookup_brand_composition(combined_pkg_text)
    if brand_info:
        if not pkg.medicine_name:
            pkg.medicine_name = brand_info["brand_name"]
        if not pkg.active_ingredients:
            pkg.active_ingredients = [
                IngredientStrength(name=i["name"], strength=i["strength"])
                for i in brand_info["ingredients"]
            ]
        if not pkg.dosage_form:
            pkg.dosage_form = brand_info["dosage_form"]

    rx_release = _extract_release_type(rx_raw_text)
    pkg_release = _extract_release_type(combined_pkg_text)

    rx_confirmed = PrescriptionConfirmRequest(
        medicine_name=rx.medicine_name,
        active_ingredients=rx.active_ingredients,
        dosage_form=rx.dosage_form,
        prescribed_dose=rx.prescribed_dose,
        frequency=rx.frequency,
        route=rx.route,
        duration=rx.duration,
        confirmed=True,
    )
    cmp_res = compare_prescription_and_package(rx_confirmed, pkg)

    # Check release type mismatch if both are explicitly present
    release_mismatch = bool(rx_release and pkg_release and rx_release != pkg_release)

    # Build 4-column comparison table
    rx_ing_str = ", ".join(i.name for i in rx.active_ingredients) or "Missing"
    pkg_ing_str = ", ".join(i.name for i in pkg.active_ingredients) or "Missing"
    ing_status = (
        "Mismatch"
        if "Active Ingredients" in cmp_res.mismatched_fields
        else ("Match" if "Active Ingredients" in cmp_res.matched_fields else "Missing")
    )

    rx_str_str = ", ".join(f"{i.name} {i.strength or '?'}" for i in rx.active_ingredients) or "Missing"
    pkg_str_str = ", ".join(f"{i.name} {i.strength or '?'}" for i in pkg.active_ingredients) or "Missing"
    str_status = (
        "Mismatch"
        if "Strength" in cmp_res.mismatched_fields
        else ("Match" if "Strength" in cmp_res.matched_fields else "Missing")
    )

    form_status = (
        "Mismatch"
        if "Dosage Form" in cmp_res.mismatched_fields
        else ("Match" if "Dosage Form" in cmp_res.matched_fields else "Missing")
    )

    table = [
        AutoVerifyRow(
            field="Medicine name",
            prescription=rx.medicine_name or "Missing",
            package=pkg.medicine_name or "Missing",
            result="Uncertain" if not rx.medicine_name or not pkg.medicine_name else (
                "Match" if _normalize_text(rx.medicine_name) == _normalize_text(pkg.medicine_name) else "Uncertain"
            ),
        ),
        AutoVerifyRow(
            field="Active ingredients",
            prescription=rx_ing_str,
            package=pkg_ing_str,
            result=ing_status,
        ),
        AutoVerifyRow(
            field="Individual strengths",
            prescription=rx_str_str,
            package=pkg_str_str,
            result=str_status,
        ),
        AutoVerifyRow(
            field="Dosage form",
            prescription=rx.dosage_form or "Missing",
            package=pkg.dosage_form or "Missing",
            result=form_status,
        ),
        AutoVerifyRow(
            field="Release type",
            prescription=rx_release or "Not specified",
            package=pkg_release or "Not specified",
            result="Mismatch" if release_mismatch else ("Match" if rx_release and pkg_release else "Missing"),
        ),
        AutoVerifyRow(
            field="Prescribed dose",
            prescription=rx.prescribed_dose or "Missing",
            package="N/A (package shows strength, not dose)",
            result="Missing" if not rx.prescribed_dose else "Uncertain",
        ),
        AutoVerifyRow(
            field="Frequency",
            prescription=rx.frequency or "Missing",
            package="N/A",
            result="Missing" if not rx.frequency else "Uncertain",
        ),
        AutoVerifyRow(
            field="Route",
            prescription=rx.route or "Missing",
            package="Not specified",
            result="Missing" if not rx.route else "Uncertain",
        ),
        AutoVerifyRow(
            field="Duration",
            prescription=rx.duration or "Missing",
            package="N/A",
            result="Missing" if not rx.duration else "Uncertain",
        ),
    ]

    potential_alt = None
    if ing_status == "Match" and str_status == "Mismatch":
        potential_alt = (
            "Potential alternative detected: The active ingredients match, but the strength differs. "
            "Do not change your dose independently — consult a pharmacist or doctor."
        )

    missing_info: List[str] = []
    if not rx.medicine_name:
        missing_info.append("Prescription medicine name")
    if not rx.active_ingredients:
        missing_info.append("Prescription active ingredients")
    if not pkg.medicine_name:
        missing_info.append("Package medicine name")
    if not pkg.active_ingredients:
        missing_info.append("Package active ingredients")
    if not any(i.strength for i in pkg.active_ingredients):
        missing_info.append("Package strength")
    if not pkg.dosage_form:
        missing_info.append("Package dosage form")

    decision_reasons: List[str] = []
    has_confirmed_difference = (
        ing_status == "Mismatch"
        or str_status == "Mismatch"
        or form_status == "Mismatch"
        or (release_mismatch and bool(pkg.active_ingredients))
    )

    if has_confirmed_difference or cmp_res.result == "DIFFERENT":
        final_decision = "DIFFERENT"
        outcome = "DIFFERENT FROM PRESCRIPTION"
        if ing_status == "Mismatch":
            decision_reasons.append("Active ingredients on the package differ from the prescription.")
        if str_status == "Mismatch":
            decision_reasons.append("Strength on the package differs from the prescription.")
        if form_status == "Mismatch":
            decision_reasons.append("Dosage form on the package differs from the prescription.")
        if release_mismatch:
            decision_reasons.append("Release type (immediate vs. modified-release) differs from the prescription.")
        summary = "Confirmed difference in active ingredients, strength, dosage form, or release type."
    elif (
        cmp_res.result == "SAME"
        and ing_status == "Match"
        and str_status == "Match"
        and form_status != "Mismatch"
        and not release_mismatch
    ):
        final_decision = "SAME"
        outcome = "MATCHES PRESCRIPTION DETAILS"
        decision_reasons.append("Readable prescription and package active ingredients, strengths, and dosage form match.")
        summary = "Readable prescription and package active ingredients, strengths, and dosage form match."
    elif (
        pkg_ocr_available
        and rx_ocr_available
        and cmp_res.result == "NOT_MATCHED"
        and bool(pkg.medicine_name)
        and len(pkg.medicine_name.strip()) >= 3
        and "medicine_name" not in (pkg.uncertain_fields or [])
    ):
        final_decision = "NOT_MATCHED"
        outcome = "NOT ENOUGH INFORMATION"
        decision_reasons.append(
            f"The identified package medicine ('{pkg.medicine_name}') could not be matched to the prescribed medicine ('{rx.medicine_name}')."
        )
        summary = "The identified package medicine does not match the prescription."
    else:
        final_decision = "INSUFFICIENT_INFORMATION"
        outcome = "NOT ENOUGH INFORMATION"
        if not rx_ocr_available or not pkg_ocr_available:
            decision_reasons.append("Prescription or package image could not be reliably read.")
        if missing_info:
            decision_reasons.append("Missing or uncertain fields: " + ", ".join(missing_info) + ".")
        if not decision_reasons:
            decision_reasons.append("Not enough reliable evidence to confirm a match.")
        summary = "Essential prescription or package information is missing or unreadable. Please consult a pharmacist."

    if ing_status == "Match" and str_status == "Match":
        ingredient_outcome = "EXACT_INGREDIENT_MATCH"
    elif ing_status == "Match" and str_status == "Mismatch":
        ingredient_outcome = "SAME_INGREDIENT_DIFFERENT_STRENGTH"
    elif ing_status == "Mismatch":
        if len(rx.active_ingredients) > 1 or len(pkg.active_ingredients) > 1:
            ingredient_outcome = "COMBINATION_MISMATCH"
        else:
            ingredient_outcome = "DIFFERENT_INGREDIENT"
    else:
        ingredient_outcome = "INSUFFICIENT_INFORMATION"

    intended_use_note = None
    if rx.active_ingredients:
        use = brand_mapping_service.get_intended_use_for_ingredient(rx.active_ingredients[0].name)
        if use:
            intended_use_note = (
                f"{use} Note: Same intended use does not mean two medicines or strengths are interchangeable."
            )

    dose_parts = [p for p in [rx.prescribed_dose, rx.frequency, rx.route, rx.duration] if p]
    dosage_instructions = (
        "Prescribed instructions: " + ", ".join(dose_parts)
        if dose_parts
        else "Dosage instructions could not be reliably extracted from the prescription."
    )

    return AutoVerifyResponse(
        final_decision=final_decision,
        decision_reasons=decision_reasons,
        missing_information=missing_info,
        prescription_medicine=rx.medicine_name,
        package_medicine=pkg.medicine_name,
        outcome=outcome,
        ingredient_outcome=ingredient_outcome,
        summary=summary,
        comparison_table=table,
        dosage_instructions=dosage_instructions,
        intended_use_note=intended_use_note,
        potential_alternative_note=potential_alt,
        safety_warning=cmp_res.safety_warning,
        prescription_ocr_available=rx_ocr_available,
        package_ocr_available=pkg_ocr_available,
    )

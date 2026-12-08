# Real-Photo Medicine OCR Evaluation Dataset Guide

This guide explains how to add genuine Indian medicine-package photographs to `backend/tests/ocr_benchmark_dataset.json` for reproducible OCR benchmarking.

## 1. Supported Packaging Types
- `blister_strip` — front and back of foil/plastic blister strips
- `carton` — front, back, and side panels of medicine boxes
- `bottle_label` — curved or flat labels on syrup/suspension/drop bottles

## 2. How to Add a Record
1. Save the **original, unresized** photograph (recommended `>= 800px` wide) under `backend/tests/real_photos/` (gitignored if containing sensitive/proprietary images).
2. Append a JSON entry to `backend/tests/ocr_benchmark_dataset.json`:
   - `image_id`: unique ID (e.g., `real_002`)
   - `path`: relative path from `backend/`
   - `packaging_type`: `blister_strip`, `carton`, or `bottle_label`
   - `resolution`: original `"WIDTHxHEIGHT"`
   - `field_visibility`: mark each of the 7 fields (`brand_name`, `generic_name`, `strength`, `manufacturer`, `batch_number`, `mfg_date`, `exp_date`) as `"visible"`, `"not_visible"`, or `"uncertain"`
   - `ground_truth`: manually verified exact text for `"visible"` fields; `null` for `"not_visible"` or `"uncertain"` fields (never copy OCR output as ground truth)
   - `notes`: document glare, blur, rotation, curved surface, or small print

## 3. Privacy Precautions
- **Do not** include patient names, prescription slips, pharmacy bills, or personal identifiers in medicine-package benchmark photos.
- Crop or exclude any background personal documents before adding a photo to the evaluation set.

## 4. Running the Benchmark
```powershell
cd backend
$env:PYTHONPATH="."
.\.venv\Scripts\python.exe tests\benchmark_ocr.py
```

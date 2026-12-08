import json
import time
from pathlib import Path
from app.services import ocr_service

FIELDS = ["brand_name", "generic_name", "strength", "manufacturer", "batch_number", "mfg_date", "exp_date"]


def run_benchmark():
    dataset_path = Path(__file__).parent / "ocr_benchmark_dataset.json"
    items = json.loads(dataset_path.read_text(encoding="utf-8"))

    latencies = []
    stats = {f: {"visible_gt": 0, "exact_match": 0, "missed": 0, "false_positive": 0} for f in FIELDS}

    for item in items:
        img_path = Path(__file__).parent.parent / item["path"]
        if not img_path.exists():
            print(f"[{item['image_id']}] MISSING: {img_path}")
            continue

        raw_bytes = img_path.read_bytes()
        t0 = time.perf_counter()
        raw_text, line_evidence, ocr_ok = ocr_service.run_ocr_multi_psm_with_evidence(raw_bytes)
        fields = ocr_service.extract_fields_from_text(raw_text, line_evidence=line_evidence)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        latencies.append(elapsed_ms)

        print(f"\n=== {item['image_id']} ({item['packaging_type']}, {item['resolution']}) | {elapsed_ms} ms ===")
        vis = item.get("field_visibility", {})
        gt = item.get("ground_truth", {})

        for f_name in FIELDS:
            ev = fields.field_evidence[f_name]
            f_vis = vis.get(f_name, "not_visible")
            f_gt = gt.get(f_name)

            if f_vis == "visible" and f_gt is not None:
                stats[f_name]["visible_gt"] += 1
                if ev.status == "EXTRACTED" and ev.value == f_gt:
                    stats[f_name]["exact_match"] += 1
                else:
                    stats[f_name]["missed"] += 1
            elif f_gt is None and ev.status == "EXTRACTED":
                stats[f_name]["false_positive"] += 1

            print(f"  {f_name} [vis={f_vis}]: value={ev.value!r} status={ev.status} conf={ev.confidence}")

    print(f"\nGenuine images evaluated: {len(latencies)}")
    if latencies:
        print(f"Latency avg={round(sum(latencies)/len(latencies), 1)} ms, max={max(latencies)} ms")
    print("Per-field summary:", json.dumps(stats, indent=2))
    if len(latencies) < 2:
        print("NOTE: Dataset has only 1 genuine image (190x266); too small for reliable engine comparison.")


if __name__ == "__main__":
    run_benchmark()

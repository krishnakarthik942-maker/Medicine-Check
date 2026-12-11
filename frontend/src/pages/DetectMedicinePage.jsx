import { useState, useRef } from 'react';
import {
  Upload,
  Camera,
  Trash2,
  ShieldAlert,
  CheckCircle2,
  AlertTriangle,
  HelpCircle,
  Volume2,
  Loader2,
} from 'lucide-react';
import { API_BASE_URL, apiRequest } from '../services/api';
import { useAccessibility } from '../context/AccessibilityContext';
import { optimizeImageForUpload } from '../utils/imageOptimizer';

export default function DetectMedicinePage() {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [imageDims, setImageDims] = useState(null);
  const [backFile, setBackFile] = useState(null);
  const [sideFile, setSideFile] = useState(null);
  const [manualText, setManualText] = useState('');
  const [manualBatch, setManualBatch] = useState('');
  const [manualMfg, setManualMfg] = useState('');
  const [manualExp, setManualExp] = useState('');
  const [loading, setLoading] = useState(false);
  const [stageText, setStageText] = useState('');
  const [perfStats, setPerfStats] = useState(null);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const fileInputRef = useRef(null);
  const { speak } = useAccessibility();

  const handleFileChange = (e) => {
    const selected = e.target.files?.[0];
    if (!selected) return;
    setError('');
    setResult(null);
    setFile(selected);
    setImageDims(null);
    const reader = new FileReader();
    reader.onloadend = () => {
      setPreview(reader.result);
      const img = new window.Image();
      img.onload = () => setImageDims({ width: img.naturalWidth, height: img.naturalHeight });
      img.src = reader.result;
    };
    reader.readAsDataURL(selected);
  };

  const handleRemove = () => {
    setFile(null);
    setPreview(null);
    setImageDims(null);
    setResult(null);
    setError('');
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const handleAnalyze = async (e) => {
    e.preventDefault();
    if (loading) return;
    if (!file) {
      setError('Please select or capture a medicine package photograph first.');
      return;
    }
    setLoading(true);
    setError('');
    setPerfStats(null);
    const tStart = performance.now();
    try {
      setStageText('Optimizing image(s)...');
      const optFront = await optimizeImageForUpload(file);
      const optBack = backFile ? await optimizeImageForUpload(backFile) : null;
      const optSide = sideFile ? await optimizeImageForUpload(sideFile) : null;
      const optMs = Math.round(performance.now() - tStart);

      setStageText('Uploading & reading medicine...');
      const tReq = performance.now();
      let data;
      if (optBack || optSide) {
        const formData = new FormData();
        formData.append('front_file', optFront.file);
        if (optBack) formData.append('back_file', optBack.file);
        if (optSide) formData.append('side_file', optSide.file);
        if (manualText.trim()) {
          formData.append('manual_text', manualText.trim());
        }
        if (manualBatch.trim()) formData.append('manual_batch', manualBatch.trim());
        if (manualMfg.trim()) formData.append('manual_mfg', manualMfg.trim());
        if (manualExp.trim()) formData.append('manual_exp', manualExp.trim());
        data = await apiRequest('/api/detection/analyze-package', {
          method: 'POST',
          body: formData,
          timeoutMs: 180000,
        });
      } else {
        const formData = new FormData();
        formData.append('file', optFront.file);
        if (manualText.trim()) {
          formData.append('manual_text', manualText.trim());
        }
        if (manualBatch.trim()) formData.append('manual_batch', manualBatch.trim());
        if (manualMfg.trim()) formData.append('manual_mfg', manualMfg.trim());
        if (manualExp.trim()) formData.append('manual_exp', manualExp.trim());
        data = await apiRequest('/api/detection/analyze', {
          method: 'POST',
          body: formData,
          timeoutMs: 180000,
        });
      }
      const apiMs = Math.round(performance.now() - tReq);
      const totalMs = Math.round(performance.now() - tStart);
      setPerfStats({
        origBytes: optFront.originalBytes + (optBack?.originalBytes || 0) + (optSide?.originalBytes || 0),
        sentBytes: optFront.optimizedBytes + (optBack?.optimizedBytes || 0) + (optSide?.optimizedBytes || 0),
        optMs,
        apiMs,
        totalMs,
      });
      setResult(data);
    } catch (err) {
      setError(err.message || 'Analysis failed. Please try again.');
    } finally {
      setLoading(false);
      setStageText('');
    }
  };

  const handleDownloadPdf = async () => {
    if (!result) return;
    try {
      const formData = new FormData();
      formData.append('report_json', JSON.stringify(result));
      if (file) formData.append('front_file', file);
      if (backFile) formData.append('back_file', backFile);
      if (sideFile) formData.append('side_file', sideFile);

      const resp = await fetch(`${API_BASE_URL}/api/detection/report-pdf`, {
        method: 'POST',
        body: formData,
      });
      if (!resp.ok) {
        throw new Error(`PDF generation failed (${resp.status})`);
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${result.report_id || 'medicine-check-report'}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message || 'Could not generate PDF report.');
    }
  };

  const categoryStyles = {
    A: {
      bg: 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200 dark:border-emerald-800',
      text: 'text-emerald-900 dark:text-emerald-200',
      icon: CheckCircle2,
    },
    B: {
      bg: 'bg-red-50 dark:bg-red-950/40 border-red-200 dark:border-red-800',
      text: 'text-red-900 dark:text-red-200',
      icon: ShieldAlert,
    },
    C: {
      bg: 'bg-slate-100 dark:bg-slate-800 border-slate-300 dark:border-slate-700',
      text: 'text-slate-900 dark:text-slate-200',
      icon: HelpCircle,
    },
    D: {
      bg: 'bg-amber-50 dark:bg-amber-950/40 border-amber-200 dark:border-amber-800',
      text: 'text-amber-900 dark:text-amber-200',
      icon: AlertTriangle,
    },
  };

  return (
    <div className="max-w-4xl mx-auto space-y-8">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold text-slate-900 dark:text-white">
          Detect &amp; Screen Medicine Package
        </h1>
        <p className="text-slate-600 dark:text-slate-300 text-base">
          Upload or capture a clear photo of your medicine strip, bottle, or box. We will extract
          available text and screen for expiry, missing details, or database mismatches.
        </p>
      </div>

      <form
        onSubmit={handleAnalyze}
        className="bg-white dark:bg-slate-800 rounded-3xl p-6 sm:p-8 border border-slate-200 dark:border-slate-700 shadow-sm space-y-6"
      >
        {!preview ? (
          <div className="border-2 border-dashed border-slate-300 dark:border-slate-600 rounded-2xl p-8 text-center space-y-4">
            <Upload className="w-12 h-12 text-blue-600 mx-auto" aria-hidden="true" />
            <div className="space-y-1">
              <p className="text-lg font-semibold text-slate-900 dark:text-white">
                Upload or Capture Medicine Photo
              </p>
              <p className="text-sm text-slate-500 dark:text-slate-400">
                Supported formats: JPG, JPEG, PNG, WEBP (Max 10 MB)
              </p>
            </div>
            <div className="flex flex-wrap justify-center gap-3 pt-2">
              <label className="cursor-pointer inline-flex items-center gap-2 bg-blue-600 hover:bg-blue-700 text-white font-semibold px-5 py-3 rounded-xl transition">
                <Upload className="w-4 h-4" aria-hidden="true" />
                <span>Choose File</span>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
                  onChange={handleFileChange}
                  className="sr-only"
                />
              </label>
              <label className="cursor-pointer inline-flex items-center gap-2 bg-slate-100 dark:bg-slate-700 hover:bg-slate-200 dark:hover:bg-slate-600 text-slate-800 dark:text-slate-100 font-semibold px-5 py-3 rounded-xl transition">
                <Camera className="w-4 h-4" aria-hidden="true" />
                <span>Use Camera</span>
                <input
                  type="file"
                  accept="image/*"
                  capture="environment"
                  onChange={handleFileChange}
                  className="sr-only"
                />
              </label>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="relative rounded-2xl overflow-hidden border border-slate-200 dark:border-slate-700 bg-slate-100 dark:bg-slate-900 max-h-80 flex items-center justify-center">
              <img
                src={preview}
                alt="Uploaded medicine package preview"
                className="max-h-80 object-contain"
              />
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span className="text-sm text-slate-600 dark:text-slate-400 truncate">
                {file?.name}
                {imageDims ? ` (${imageDims.width} × ${imageDims.height} px)` : ''}
              </span>
              <button
                type="button"
                onClick={handleRemove}
                className="inline-flex items-center gap-1.5 text-red-600 hover:text-red-700 font-medium text-sm"
              >
                <Trash2 className="w-4 h-4" aria-hidden="true" />
                <span>Remove / Replace</span>
              </button>
            </div>
            {imageDims && Math.max(imageDims.width, imageDims.height) < 500 && (
              <div
                role="status"
                className="bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-amber-800 dark:text-amber-200 p-3 rounded-xl text-xs sm:text-sm"
              >
                Low-resolution image detected ({imageDims.width} &times; {imageDims.height} px). For
                reliable OCR, please upload a full-resolution photograph.
              </div>
            )}
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="rounded-2xl border border-slate-200 dark:border-slate-700 p-4 space-y-2">
            <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
              Package Back (Optional)
            </label>
            <input
              type="file"
              accept=".jpg,.jpeg,.png,.webp,.avif"
              aria-label="Package Back (Optional)"
              onChange={(e) => {
                setBackFile(e.target.files?.[0] || null);
                setResult(null);
              }}
              className="block w-full text-xs text-slate-600 dark:text-slate-300"
            />
            {backFile && (
              <button
                type="button"
                onClick={() => setBackFile(null)}
                className="text-xs text-red-600 hover:underline"
              >
                Remove Back ({backFile.name})
              </button>
            )}
          </div>
          <div className="rounded-2xl border border-slate-200 dark:border-slate-700 p-4 space-y-2">
            <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
              Package Side (Optional)
            </label>
            <input
              type="file"
              accept=".jpg,.jpeg,.png,.webp,.avif"
              aria-label="Package Side (Optional)"
              onChange={(e) => {
                setSideFile(e.target.files?.[0] || null);
                setResult(null);
              }}
              className="block w-full text-xs text-slate-600 dark:text-slate-300"
            />
            {sideFile && (
              <button
                type="button"
                onClick={() => setSideFile(null)}
                className="text-xs text-red-600 hover:underline"
              >
                Remove Side ({sideFile.name})
              </button>
            )}
          </div>
        </div>

        <div>
          <label
            htmlFor="manual-text-input"
            className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1.5"
          >
            Optional: Type printed text if photo is blurry (Brand, Strength, Batch, Exp)
          </label>
          <textarea
            id="manual-text-input"
            rows={2}
            value={manualText}
            onChange={(e) => setManualText(e.target.value)}
            placeholder="e.g., Dolo 650, Paracetamol 650 mg, B.No: AB123, Exp: 12/2027"
            className="w-full rounded-xl border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-slate-900 px-4 py-2.5 text-sm text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        {error && (
          <div
            role="alert"
            className="bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800 text-red-800 dark:text-red-200 p-4 rounded-xl text-sm"
          >
            {error}
          </div>
        )}

        <button
          type="submit"
          disabled={loading || !file}
          className="w-full sm:w-auto inline-flex items-center justify-center gap-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white font-semibold px-8 py-3.5 rounded-2xl transition text-base"
        >
          {loading ? (
            <>
              <Loader2 className="w-5 h-5 animate-spin" aria-hidden="true" />
              <span>{stageText || 'Analyzing Package...'}</span>
            </>
          ) : (
            <span>Analyze Medicine Package</span>
          )}
        </button>
        {perfStats && (
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Completed in {(perfStats.totalMs / 1000).toFixed(2)}s (Prep: {perfStats.optMs}ms · Upload &amp; OCR: {(perfStats.apiMs / 1000).toFixed(2)}s · Payload: {(perfStats.sentBytes / 1024).toFixed(1)} KB)
          </p>
        )}
      </form>

      {result && (
        <div className="space-y-6">
          {(() => {
            const categoryCode = result.category_code || result.category || 'C';
            const style = categoryStyles[categoryCode] || categoryStyles.C;
            const Icon = style.icon;
            const explanation = result.explanation || result.message || 'Screening completed.';
            return (
              <div className={`rounded-3xl p-6 border ${style.bg} ${style.text} space-y-3`}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <Icon className="w-7 h-7 shrink-0" aria-hidden="true" />
                    <div>
                      <h2 className="text-xl sm:text-2xl font-bold">
                        {result.status || 'UNVERIFIED'} — {result.category_label || `Category ${categoryCode}`}
                      </h2>
                      {result.confidence !== undefined && (
                        <p className="text-xs font-semibold opacity-80">
                          OCR Confidence: {Math.round(Number(result.confidence) * 100)}%
                        </p>
                      )}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      speak(
                        `${result.status || 'UNVERIFIED'}. ${result.category_label || ''}. ${explanation}`
                      )
                    }
                    className="inline-flex items-center gap-1.5 bg-white/80 dark:bg-slate-900/60 px-3.5 py-2 rounded-xl text-sm font-semibold shadow-sm cursor-pointer"
                  >
                    <Volume2 className="w-4 h-4" aria-hidden="true" />
                    <span>Read Result</span>
                  </button>
                </div>
                <p className="text-base">{explanation}</p>
              </div>
            );
          })()}

          {(() => {
            const fields = result.extracted_fields || result.medicine || {};
            const indicators = Array.isArray(result.suspicious_indicators) ? result.suspicious_indicators : [];
            const nextSteps = Array.isArray(result.recommended_next_steps)
              ? result.recommended_next_steps
              : ['Verify packaging details with a licensed pharmacist if any field is missing or unverified.'];
            const missingFields = Array.isArray(result.missing_fields) ? result.missing_fields : [];
            const safetyDisclaimer =
              result.safety_disclaimer ||
              result.disclaimer ||
              'OCR screening does not prove medicine authenticity. Always consult a licensed pharmacist or physician.';

            return (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 border border-slate-200 dark:border-slate-700 space-y-3">
                  <h3 className="text-lg font-bold text-slate-900 dark:text-white">
                    Extracted Information
                  </h3>
                  <dl className="space-y-2 text-sm">
                    {[
                      ['Brand Name', 'brand_name', fields.brand_name],
                      ['Generic Name', 'generic_name', fields.generic_name],
                      ['Active Ingredients', 'active_ingredients', fields.active_ingredients],
                      ['Strength', 'strength', fields.strength],
                      ['Dosage Form', 'dosage_form', fields.dosage_form],
                      ['Manufacturer', 'manufacturer', fields.manufacturer],
                      ['Batch Number', 'batch_number', fields.batch_number],
                      ['Mfg Date', 'mfg_date', fields.mfg_date],
                      ['Expiry Date', 'exp_date', fields.exp_date],
                    ].map(([label, key, val]) => {
                      const ev = fields.field_evidence?.[key];
                      const srcLabel = result.field_sources?.[key];
                      const isCatalogueDerived =
                        val &&
                        !srcLabel &&
                        Array.isArray(result.catalogue_derived_fields) &&
                        result.catalogue_derived_fields.includes(key);
                      return (
                        <div key={label} className="flex justify-between gap-2 border-b border-slate-100 dark:border-slate-700 pb-1">
                          <dt className="text-slate-500 dark:text-slate-400">{label}</dt>
                          <dd className="font-medium text-slate-900 dark:text-slate-100 text-right">
                            {val || 'Not detected'}
                            {(srcLabel || isCatalogueDerived) && val && (
                              <span className="ml-1.5 px-1.5 py-0.5 rounded bg-sky-100 dark:bg-sky-900/50 text-sky-700 dark:text-sky-300 text-[10px]">
                                {srcLabel || 'Catalogue-derived'}
                              </span>
                            )}
                            {ev?.source_view && (
                              <span className="ml-1.5 px-1.5 py-0.5 rounded bg-blue-100 dark:bg-blue-900/50 text-blue-700 dark:text-blue-300 text-[10px] uppercase">
                                {ev.source_view}
                              </span>
                            )}
                            {ev?.status === 'UNCERTAIN' && (
                              <span className="ml-1.5 text-xs text-amber-600 dark:text-amber-400">
                                (Uncertain{ev.confidence != null ? ` ${ev.confidence}%` : ''})
                              </span>
                            )}
                            {ev?.status === 'UNCERTAIN' && ev?.reason && (
                              <span className="block text-[11px] font-normal text-amber-700 dark:text-amber-300 mt-0.5">
                                {ev.reason}
                              </span>
                            )}
                          </dd>
                        </div>
                      );
                    })}
                  </dl>
                  {result.expiry_status && (
                    <div className="pt-2 border-t border-slate-100 dark:border-slate-700 space-y-1">
                      <div className="flex items-center justify-between text-sm">
                        <span className="text-slate-500 dark:text-slate-400">Expiry Status</span>
                        <span
                          className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${
                            result.expiry_status === 'NOT EXPIRED'
                              ? 'bg-emerald-100 text-emerald-800'
                              : result.expiry_status === 'EXPIRED'
                              ? 'bg-red-100 text-red-800'
                              : 'bg-amber-100 text-amber-800'
                          }`}
                        >
                          {result.expiry_status}
                        </span>
                      </div>
                      {result.expiry_note && (
                        <p className="text-xs text-slate-600 dark:text-slate-300">{result.expiry_note}</p>
                      )}
                      {Array.isArray(result.expiry_warnings) &&
                        result.expiry_warnings.map((w, idx) => (
                          <p key={idx} className="text-xs text-red-600 dark:text-red-400 font-medium">
                            Warning: {w}
                          </p>
                        ))}
                    </div>
                  )}
                  {Array.isArray(result.conflicts) && result.conflicts.length > 0 && (
                    <div className="p-2.5 rounded-xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-800 text-xs text-red-700 dark:text-red-300 space-y-1">
                      <strong>Multi-View Conflicts Detected:</strong>
                      {result.conflicts.map((c, idx) => (
                        <div key={idx}>• {c}</div>
                      ))}
                    </div>
                  )}
                  {missingFields.length > 0 && (
                    <p className="text-xs text-amber-700 dark:text-amber-300 pt-1">
                      <strong>Missing / Unreadable Fields:</strong> {missingFields.join(', ')}
                    </p>
                  )}
                  {(result.dates_require_confirmation ||
                    !fields.batch_number ||
                    !fields.mfg_date ||
                    !fields.exp_date) && (
                    <div className="mt-3 p-3 rounded-xl bg-blue-50/70 dark:bg-slate-900 border border-blue-200 dark:border-slate-700 space-y-2.5">
                      <div className="text-xs font-semibold text-blue-900 dark:text-blue-200">
                        Confirm Unreadable / Unlabelled Batch &amp; Dates (User-Confirmed)
                      </div>
                      {Array.isArray(result.detected_unlabelled_dates) && result.detected_unlabelled_dates.length > 0 && (
                        <p className="text-[11px] text-slate-600 dark:text-slate-300">
                          Detected unlabelled dates: <strong>{result.detected_unlabelled_dates.join(', ')}</strong>
                        </p>
                      )}
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                        <input
                          type="text"
                          value={manualBatch}
                          onChange={(e) => setManualBatch(e.target.value)}
                          placeholder="Batch No (e.g. A30129)"
                          aria-label="Confirm Batch Number"
                          className="rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs"
                        />
                        <input
                          type="text"
                          value={manualMfg}
                          onChange={(e) => setManualMfg(e.target.value)}
                          placeholder="Mfg Date (e.g. JAN 23)"
                          aria-label="Confirm Manufacturing Date"
                          className="rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs"
                        />
                        <input
                          type="text"
                          value={manualExp}
                          onChange={(e) => setManualExp(e.target.value)}
                          placeholder="Exp Date (e.g. JAN 25)"
                          aria-label="Confirm Expiry Date"
                          className="rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs"
                        />
                      </div>
                      <button
                        type="button"
                        onClick={handleAnalyze}
                        disabled={loading}
                        className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold transition cursor-pointer"
                      >
                        Confirm &amp; Re-evaluate
                      </button>
                    </div>
                  )}
                </div>

                <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 border border-slate-200 dark:border-slate-700 space-y-4">
                  <h3 className="text-lg font-bold text-slate-900 dark:text-white">
                    OCR Output &amp; Indicators
                  </h3>
                  <div className="bg-slate-50 dark:bg-slate-900 rounded-xl p-3 border border-slate-200 dark:border-slate-700 text-xs text-slate-700 dark:text-slate-300">
                    <div className="font-semibold mb-1">Actual OCR Text:</div>
                    <pre className="whitespace-pre-wrap break-words font-mono">
                      {result.extracted_text || fields.raw_text || 'No readable text extracted from image.'}
                    </pre>
                  </div>
                  {indicators.length > 0 && (
                    <div>
                      <h4 className="text-sm font-semibold text-red-600 dark:text-red-400 mb-1">
                        Suspicious Indicators
                      </h4>
                      <ul className="list-disc pl-5 text-sm space-y-1 text-slate-700 dark:text-slate-300">
                        {indicators.map((item, i) => (
                          <li key={i}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  <div>
                    <h4 className="text-sm font-semibold text-slate-700 dark:text-slate-300 mb-1">
                      Recommended Next Steps
                    </h4>
                    <ul className="list-disc pl-5 text-sm space-y-1 text-slate-600 dark:text-slate-400">
                      {nextSteps.map((step, i) => (
                        <li key={i}>{step}</li>
                      ))}
                    </ul>
                  </div>
                  <p className="text-xs text-slate-500 dark:text-slate-400 pt-2 border-t border-slate-100 dark:border-slate-700">
                    {safetyDisclaimer}
                  </p>
                </div>
              </div>
            );
          })()}

          {Array.isArray(result.same_composition_candidates) && result.same_composition_candidates.length > 0 && (
            <div className="bg-amber-50 dark:bg-amber-950/30 rounded-2xl p-6 border border-amber-200 dark:border-amber-800 space-y-2">
              <h3 className="text-base font-bold text-amber-900 dark:text-amber-200">
                Same-Composition Catalogue Candidates (Different Brand / Manufacturer)
              </h3>
              <p className="text-xs text-amber-800 dark:text-amber-300">
                The physical package is not an exact match in the Indian catalogue. The following catalogue product(s) share active ingredient(s) for reference only:
              </p>
              <ul className="space-y-1 text-sm text-amber-950 dark:text-amber-100">
                {result.same_composition_candidates.map((cand, i) => (
                  <li key={i}>
                    <strong>{cand.brand_name}</strong> — {cand.active_ingredients || 'N/A'} (Mfg: {cand.manufacturer || 'Unknown'})
                  </li>
                ))}
              </ul>
            </div>
          )}

          {result.catalogue_match && (
            <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 border border-slate-200 dark:border-slate-700 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-lg font-bold text-slate-900 dark:text-white">
                  Indian Medicine Catalogue Match
                </h3>
                <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-blue-100 text-blue-800 dark:bg-blue-900/50 dark:text-blue-300">
                  {result.catalogue_match.status}
                </span>
              </div>
              {result.catalogue_match.best_candidate ? (
                <div className="text-sm space-y-1 text-slate-700 dark:text-slate-300">
                  <p>
                    <strong>Best Candidate:</strong> {result.catalogue_match.best_candidate.name}
                  </p>
                  <p>
                    <strong>Manufacturer:</strong>{' '}
                    {result.catalogue_match.best_candidate.manufacturer_name || 'N/A'}
                  </p>
                  <p>
                    <strong>Composition:</strong>{' '}
                    {[
                      result.catalogue_match.best_candidate.short_composition1,
                      result.catalogue_match.best_candidate.short_composition2,
                    ]
                      .filter(Boolean)
                      .join(' + ') || 'N/A'}
                  </p>
                </div>
              ) : (
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  {result.catalogue_match.reasons?.[0] || 'No matching catalogue entry found.'}
                </p>
              )}
              {result.catalogue_match.alternatives?.length > 0 && (
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  <strong>Other plausible candidates:</strong>{' '}
                  {result.catalogue_match.alternatives.map((a) => a.name).join(', ')}
                </p>
              )}
              <p className="text-xs text-amber-700 dark:text-amber-300">
                Note: A catalogue match does not authenticate the physical package or verify batch/expiry dates.
              </p>
            </div>
          )}

          <div className="bg-blue-50 dark:bg-slate-800 rounded-2xl p-5 border border-blue-200 dark:border-slate-700 flex flex-wrap items-center justify-between gap-4">
            <div>
              <h3 className="font-bold text-slate-900 dark:text-white text-base">
                Medicine Screening Report
              </h3>
              <p className="text-xs text-slate-600 dark:text-slate-300 mt-0.5">
                {result.disclaimer || 'OCR screening does not prove medicine authenticity.'}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={handleDownloadPdf}
                className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold transition cursor-pointer"
              >
                Download PDF Report
              </button>
              <button
                type="button"
                onClick={() => window.print()}
                className="px-4 py-2 rounded-xl bg-white dark:bg-slate-700 border border-slate-300 dark:border-slate-600 text-slate-800 dark:text-slate-100 text-sm font-semibold hover:bg-slate-50 transition cursor-pointer"
              >
                Print Report
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

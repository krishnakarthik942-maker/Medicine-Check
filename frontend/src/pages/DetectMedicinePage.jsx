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
import { apiRequest } from '../services/api';
import { useAccessibility } from '../context/AccessibilityContext';

export default function DetectMedicinePage() {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [imageDims, setImageDims] = useState(null);
  const [backFile, setBackFile] = useState(null);
  const [sideFile, setSideFile] = useState(null);
  const [manualText, setManualText] = useState('');
  const [loading, setLoading] = useState(false);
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
    if (!file) {
      setError('Please select or capture a medicine package photograph first.');
      return;
    }
    setLoading(true);
    setError('');
    try {
      let data;
      if (backFile || sideFile) {
        const formData = new FormData();
        formData.append('front_file', file);
        if (backFile) formData.append('back_file', backFile);
        if (sideFile) formData.append('side_file', sideFile);
        data = await apiRequest('/api/detection/analyze-package', {
          method: 'POST',
          body: formData,
        });
      } else {
        const formData = new FormData();
        formData.append('file', file);
        if (manualText.trim()) {
          formData.append('manual_text', manualText.trim());
        }
        data = await apiRequest('/api/detection/analyze', {
          method: 'POST',
          body: formData,
        });
      }
      setResult(data);
    } catch (err) {
      setError(err.message || 'Analysis failed. Please try again.');
    } finally {
      setLoading(false);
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
              accept=".jpg,.jpeg,.png,.webp"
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
              accept=".jpg,.jpeg,.png,.webp"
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
              <span>Analyzing Package...</span>
            </>
          ) : (
            <span>Analyze Medicine Package</span>
          )}
        </button>
      </form>

      {result && (
        <div className="space-y-6">
          {(() => {
            const style = categoryStyles[result.category_code] || categoryStyles.C;
            const Icon = style.icon;
            return (
              <div className={`rounded-3xl p-6 border ${style.bg} ${style.text} space-y-3`}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <Icon className="w-7 h-7 shrink-0" aria-hidden="true" />
                    <h2 className="text-xl sm:text-2xl font-bold">
                      Category {result.category_code}: {result.category_label}
                    </h2>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      speak(
                        `Category ${result.category_code}. ${result.category_label}. ${result.explanation}`
                      )
                    }
                    className="inline-flex items-center gap-1.5 bg-white/80 dark:bg-slate-900/60 px-3.5 py-2 rounded-xl text-sm font-semibold shadow-sm"
                  >
                    <Volume2 className="w-4 h-4" aria-hidden="true" />
                    <span>Read Result</span>
                  </button>
                </div>
                <p className="text-base">{result.explanation}</p>
              </div>
            );
          })()}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 border border-slate-200 dark:border-slate-700 space-y-3">
              <h3 className="text-lg font-bold text-slate-900 dark:text-white">
                Extracted Information
              </h3>
              <dl className="space-y-2 text-sm">
                {[
                  ['Brand Name', 'brand_name', result.extracted_fields.brand_name],
                  ['Generic Name', 'generic_name', result.extracted_fields.generic_name],
                  ['Strength', 'strength', result.extracted_fields.strength],
                  ['Manufacturer', 'manufacturer', result.extracted_fields.manufacturer],
                  ['Batch Number', 'batch_number', result.extracted_fields.batch_number],
                  ['Mfg Date', 'mfg_date', result.extracted_fields.mfg_date],
                  ['Expiry Date', 'exp_date', result.extracted_fields.exp_date],
                ].map(([label, key, val]) => {
                  const ev = result.extracted_fields.field_evidence?.[key];
                  return (
                    <div key={label} className="flex justify-between gap-2 border-b border-slate-100 dark:border-slate-700 pb-1">
                      <dt className="text-slate-500 dark:text-slate-400">{label}</dt>
                      <dd className="font-medium text-slate-900 dark:text-slate-100 text-right">
                        {val || 'Not detected'}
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
            </div>

            <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 border border-slate-200 dark:border-slate-700 space-y-4">
              <h3 className="text-lg font-bold text-slate-900 dark:text-white">
                Comparison &amp; Indicators
              </h3>
              {result.suspicious_indicators.length > 0 && (
                <div>
                  <h4 className="text-sm font-semibold text-red-600 dark:text-red-400 mb-1">
                    Suspicious Indicators
                  </h4>
                  <ul className="list-disc pl-5 text-sm space-y-1 text-slate-700 dark:text-slate-300">
                    {result.suspicious_indicators.map((item, i) => (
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
                  {result.recommended_next_steps.map((step, i) => (
                    <li key={i}>{step}</li>
                  ))}
                </ul>
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 pt-2 border-t border-slate-100 dark:border-slate-700">
                {result.safety_disclaimer}
              </p>
            </div>
          </div>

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

          {(result.debug_diagnostics || import.meta.env.DEV) && (
            <details open className="bg-slate-100 dark:bg-slate-900 rounded-2xl p-4 border border-slate-300 dark:border-slate-700 text-xs">
              <summary className="cursor-pointer font-semibold text-slate-700 dark:text-slate-300">
                Developer Diagnostics (OCR Available:{' '}
                {result.debug_diagnostics
                  ? String(result.debug_diagnostics.ocr_available)
                  : 'unknown'}
                ,{' '}
                {result.debug_diagnostics?.processing_ms !== undefined
                  ? `${result.debug_diagnostics.processing_ms} ms`
                  : 'N/A'}
                )
              </summary>
              <pre className="mt-3 whitespace-pre-wrap break-words bg-white dark:bg-slate-950 p-3 rounded-xl border border-slate-200 dark:border-slate-800 text-slate-800 dark:text-slate-200">
                {result.debug_diagnostics?.raw_ocr_text ||
                  result.extracted_fields?.raw_text ||
                  'Empty OCR output'}
              </pre>
            </details>
          )}
        </div>
      )}
    </div>
  );
}

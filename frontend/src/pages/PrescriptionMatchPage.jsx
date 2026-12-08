import { useState } from 'react';
import {
  FileText,
  Camera,
  Upload,
  CheckCircle2,
  AlertTriangle,
  HelpCircle,
  Volume2,
  Loader2,
  ShieldCheck,
} from 'lucide-react';
import { apiRequest } from '../services/api';
import { useAccessibility } from '../context/AccessibilityContext';

function UploadCard({ title, subtitle, accept, file, preview, onSelect, icon: Icon, accent }) {
  const borderClass =
    accent === 'blue'
      ? 'border-blue-300 dark:border-blue-700 bg-blue-50/40 dark:bg-slate-900/60'
      : accent === 'emerald'
      ? 'border-emerald-300 dark:border-emerald-700 bg-emerald-50/40 dark:bg-slate-900/60'
      : 'border-indigo-300 dark:border-indigo-700 bg-indigo-50/40 dark:bg-slate-900/60';

  const btnClass =
    accent === 'blue'
      ? 'bg-blue-600 hover:bg-blue-700'
      : accent === 'emerald'
      ? 'bg-emerald-600 hover:bg-emerald-700'
      : 'bg-indigo-600 hover:bg-indigo-700';

  return (
    <section className="bg-white dark:bg-slate-800 rounded-3xl p-5 border-2 border-slate-200 dark:border-slate-700 shadow-sm flex flex-col gap-4">
      <div className="flex items-center gap-2">
        <Icon className="w-5 h-5 text-blue-600 dark:text-blue-400 shrink-0" aria-hidden="true" />
        <h2 className="text-lg font-bold text-slate-900 dark:text-white">{title}</h2>
      </div>

      <div className={`border-2 border-dashed rounded-2xl p-5 text-center space-y-3 ${borderClass}`}>
        <Upload className="w-8 h-8 text-slate-500 dark:text-slate-400 mx-auto" aria-hidden="true" />
        <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-300">{subtitle}</p>
        <label
          className={`cursor-pointer inline-flex items-center gap-2 ${btnClass} text-white font-semibold px-5 py-2.5 rounded-xl transition text-sm`}
        >
          <Upload className="w-4 h-4" aria-hidden="true" />
          <span>Choose File</span>
          <input
            type="file"
            accept={accept}
            aria-label={title}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) onSelect(f);
            }}
            className="sr-only"
          />
        </label>
        {file && (
          <p className="text-xs font-semibold text-slate-700 dark:text-slate-200 truncate">
            Selected: {file.name}
          </p>
        )}
      </div>

      {preview && (
        <img
          src={preview}
          alt={`${title} preview`}
          className="max-h-44 w-full rounded-xl border border-slate-200 dark:border-slate-700 object-contain bg-slate-50 dark:bg-slate-900"
        />
      )}
    </section>
  );
}

export default function PrescriptionMatchPage() {
  const { speak } = useAccessibility();

  const [rxFile, setRxFile] = useState(null);
  const [rxPreview, setRxPreview] = useState(null);

  const [frontFile, setFrontFile] = useState(null);
  const [frontPreview, setFrontPreview] = useState(null);

  const [backFile, setBackFile] = useState(null);
  const [backPreview, setBackPreview] = useState(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);

  const readPreview = (file, setter) => {
    const reader = new FileReader();
    reader.onloadend = () => setter(reader.result);
    reader.readAsDataURL(file);
  };

  const handleVerify = async () => {
    if (!rxFile || !frontFile || !backFile) {
      setError('Please upload all three photographs: Prescription, Package Front, and Package Back.');
      return;
    }
    setLoading(true);
    setError('');
    setResult(null);
    try {
      const formData = new FormData();
      formData.append('prescription_file', rxFile);
      formData.append('package_front_file', frontFile);
      formData.append('package_back_file', backFile);
      const data = await apiRequest('/api/prescription/verify-photos', {
        method: 'POST',
        body: formData,
      });
      setResult(data);
    } catch (err) {
      setError(err.message || 'Verification failed. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const outcomeStyles = {
    SAME: {
      box: 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-300 dark:border-emerald-800 text-emerald-900 dark:text-emerald-200',
      icon: CheckCircle2,
      label: 'SAME — Medicine details match the available prescription evidence.',
    },
    DIFFERENT: {
      box: 'bg-red-50 dark:bg-red-950/40 border-red-300 dark:border-red-800 text-red-900 dark:text-red-200',
      icon: AlertTriangle,
      label: 'DIFFERENT — A confirmed relevant difference was found.',
    },
    NOT_MATCHED: {
      box: 'bg-red-50 dark:bg-red-950/40 border-red-300 dark:border-red-800 text-red-900 dark:text-red-200',
      icon: AlertTriangle,
      label: 'NOT_MATCHED — The identified package medicine does not match the prescription.',
    },
    INSUFFICIENT_INFORMATION: {
      box: 'bg-amber-50 dark:bg-amber-950/40 border-amber-300 dark:border-amber-800 text-amber-900 dark:text-amber-200',
      icon: HelpCircle,
      label: 'INSUFFICIENT_INFORMATION — More readable information or professional review is required.',
    },
    'MATCHES PRESCRIPTION DETAILS': {
      box: 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-300 dark:border-emerald-800 text-emerald-900 dark:text-emerald-200',
      icon: CheckCircle2,
    },
    'DIFFERENT FROM PRESCRIPTION': {
      box: 'bg-red-50 dark:bg-red-950/40 border-red-300 dark:border-red-800 text-red-900 dark:text-red-200',
      icon: AlertTriangle,
    },
    'NOT ENOUGH INFORMATION': {
      box: 'bg-amber-50 dark:bg-amber-950/40 border-amber-300 dark:border-amber-800 text-amber-900 dark:text-amber-200',
      icon: HelpCircle,
    },
  };

  return (
    <div className="max-w-6xl mx-auto space-y-8">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold text-slate-900 dark:text-white">
          Prescription Match Assistant
        </h1>
        <p className="text-slate-600 dark:text-slate-300 text-base">
          Upload your prescription, the front of your medicine package, and the back of your medicine
          package, then click <strong>VERIFY MEDICINE</strong>.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <UploadCard
          title="1. Prescription Photograph"
          subtitle="JPG, JPEG, PNG, or PDF"
          accept=".jpg,.jpeg,.png,.pdf"
          file={rxFile}
          preview={rxPreview}
          icon={FileText}
          accent="blue"
          onSelect={(f) => {
            setRxFile(f);
            setResult(null);
            setError('');
            if (f.type.startsWith('image/')) {
              readPreview(f, setRxPreview);
            } else {
              setRxPreview(null);
            }
          }}
        />
        <UploadCard
          title="2. Medicine Package Front"
          subtitle="JPG, JPEG, or PNG"
          accept=".jpg,.jpeg,.png"
          file={frontFile}
          preview={frontPreview}
          icon={Camera}
          accent="emerald"
          onSelect={(f) => {
            setFrontFile(f);
            setResult(null);
            setError('');
            readPreview(f, setFrontPreview);
          }}
        />
        <UploadCard
          title="3. Medicine Package Back"
          subtitle="JPG, JPEG, or PNG"
          accept=".jpg,.jpeg,.png"
          file={backFile}
          preview={backPreview}
          icon={Camera}
          accent="indigo"
          onSelect={(f) => {
            setBackFile(f);
            setResult(null);
            setError('');
            readPreview(f, setBackPreview);
          }}
        />
      </div>

      <div className="flex flex-col items-center gap-3">
        <button
          type="button"
          onClick={handleVerify}
          disabled={!rxFile || !frontFile || !backFile || loading}
          className="inline-flex items-center gap-2.5 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white font-bold px-10 py-4 rounded-2xl shadow-lg transition text-lg"
        >
          {loading ? (
            <>
              <Loader2 className="w-5 h-5 animate-spin" aria-hidden="true" />
              <span>VERIFYING MEDICINE...</span>
            </>
          ) : (
            <>
              <ShieldCheck className="w-6 h-6" aria-hidden="true" />
              <span>VERIFY MEDICINE</span>
            </>
          )}
        </button>

        {error && (
          <div
            role="alert"
            className="w-full max-w-2xl bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800 text-red-800 dark:text-red-200 p-4 rounded-2xl text-sm text-center"
          >
            {error}
          </div>
        )}
      </div>

      {result && (
        <div className="space-y-6">
          {(() => {
            const decisionKey = result.final_decision || result.outcome;
            const style =
              outcomeStyles[decisionKey] || outcomeStyles['INSUFFICIENT_INFORMATION'];
            const Icon = style.icon;
            const headingText = style.label || result.outcome;
            return (
              <div
                data-testid="final-decision-banner"
                className={`rounded-3xl p-6 border space-y-3 ${style.box}`}
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <Icon className="w-7 h-7 shrink-0" aria-hidden="true" />
                    <div>
                      <span className="text-xs font-bold uppercase tracking-wider opacity-80 block">
                        Final Decision: {result.final_decision || result.outcome}
                      </span>
                      <h2 className="text-2xl font-bold">{headingText}</h2>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      speak(`${headingText}. ${result.summary}. ${result.dosage_instructions}`)
                    }
                    className="inline-flex items-center gap-1.5 bg-white/80 dark:bg-slate-900/60 px-4 py-2 rounded-xl text-sm font-semibold"
                  >
                    <Volume2 className="w-4 h-4" aria-hidden="true" />
                    <span>Read Aloud</span>
                  </button>
                </div>
                <p className="text-base">{result.summary}</p>
                {Array.isArray(result.decision_reasons) && result.decision_reasons.length > 0 && (
                  <ul className="list-disc pl-5 text-sm space-y-1">
                    {result.decision_reasons.map((reason, idx) => (
                      <li key={idx}>{reason}</li>
                    ))}
                  </ul>
                )}
                {result.ingredient_outcome && (
                  <p className="text-xs font-bold uppercase tracking-wider opacity-80">
                    Classification: {result.ingredient_outcome.replace(/_/g, ' ')}
                  </p>
                )}
                <p className="text-sm font-medium">{result.dosage_instructions}</p>
                {result.intended_use_note && (
                  <p className="text-sm bg-white/50 dark:bg-slate-900/30 p-2.5 rounded-xl">
                    {result.intended_use_note}
                  </p>
                )}
                {result.potential_alternative_note && (
                  <p className="text-sm font-semibold bg-white/60 dark:bg-slate-900/40 p-3 rounded-xl">
                    {result.potential_alternative_note}
                  </p>
                )}
              </div>
            );
          })()}

          <div className="bg-white dark:bg-slate-800 rounded-3xl border border-slate-200 dark:border-slate-700 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 dark:bg-slate-900/60 text-slate-600 dark:text-slate-300">
                  <tr>
                    <th className="px-5 py-3">Field</th>
                    <th className="px-5 py-3">Prescription</th>
                    <th className="px-5 py-3">Package</th>
                    <th className="px-5 py-3">Result</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-700">
                  {result.comparison_table.map((row, idx) => (
                    <tr key={idx}>
                      <td className="px-5 py-3 font-semibold">{row.field}</td>
                      <td className="px-5 py-3">{row.prescription}</td>
                      <td className="px-5 py-3">{row.package}</td>
                      <td className="px-5 py-3 font-semibold">{row.result}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <p className="text-xs text-slate-500 dark:text-slate-400 text-center">
            {result.safety_warning}
          </p>
        </div>
      )}
    </div>
  );
}

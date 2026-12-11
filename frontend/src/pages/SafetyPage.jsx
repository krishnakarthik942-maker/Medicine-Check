import { ShieldAlert, PhoneCall, CheckCircle, AlertTriangle } from 'lucide-react';

export default function SafetyPage() {
  return (
    <div className="max-w-4xl mx-auto space-y-8">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold text-slate-900 dark:text-white">
          Medicine Safety Information
        </h1>
        <p className="text-slate-600 dark:text-slate-300 text-lg">
          Important guidelines on how to safely inspect medicines and what to do if you suspect a
          problem.
        </p>
      </div>

      <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 border border-slate-200 dark:border-slate-700 space-y-4">
        <h2 className="text-xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <CheckCircle className="w-5 h-5 text-emerald-600" aria-hidden="true" />
          <span>What to Check on Every Medicine Package</span>
        </h2>
        <ul className="list-disc pl-6 space-y-2 text-slate-700 dark:text-slate-300">
          <li>
            <strong>Expiry Date (EXP):</strong> Never consume a medicine past its expiry date.
          </li>
          <li>
            <strong>Batch Number &amp; Manufacturing Date:</strong> Ensure these are clearly
            printed and not smudged or overwritten.
          </li>
          <li>
            <strong>Seal &amp; Packaging Integrity:</strong> Check for broken seals, spelling
            errors, or unusual color/print quality.
          </li>
          <li>
            <strong>Authorized Pharmacy:</strong> Always purchase medicines from licensed
            pharmacies and keep the bill.
          </li>
        </ul>
      </div>

      <div className="bg-amber-50 dark:bg-amber-950/30 rounded-2xl p-6 border border-amber-200 dark:border-amber-800 space-y-3">
        <h2 className="text-xl font-bold text-amber-900 dark:text-amber-200 flex items-center gap-2">
          <AlertTriangle className="w-5 h-5 text-amber-600" aria-hidden="true" />
          <span>Limitations of Photo Screening</span>
        </h2>
        <p className="text-amber-900 dark:text-amber-100">
          A photograph or database match cannot prove physical authenticity. Counterfeit medicines
          may copy legitimate packaging, and genuine medicines can have regional packaging
          variations. Treat screening results as risk indicators only.
        </p>
      </div>

      <div className="bg-red-50 dark:bg-red-950/30 rounded-2xl p-6 border border-red-200 dark:border-red-800 space-y-3">
        <h2 className="text-xl font-bold text-red-900 dark:text-red-200 flex items-center gap-2">
          <PhoneCall className="w-5 h-5 text-red-600" aria-hidden="true" />
          <span>Emergency &amp; Regulatory Contacts (India)</span>
        </h2>
        <ul className="space-y-2 text-red-900 dark:text-red-100">
          <li>
            <strong>Medical Emergency:</strong> Call <strong>108</strong> or <strong>112</strong>{' '}
            immediately if you experience severe side effects or allergic reactions.
          </li>
          <li>
            <strong>CDSCO (Central Drugs Standard Control Organisation):</strong> Report suspected
            substandard or falsified drugs to your State Drug Controller or CDSCO.
          </li>
        </ul>
      </div>
    </div>
  );
}

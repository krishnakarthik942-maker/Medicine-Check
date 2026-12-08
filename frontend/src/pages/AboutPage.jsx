import { Database, ShieldCheck, Users } from 'lucide-react';

export default function AboutPage() {
  return (
    <div className="max-w-4xl mx-auto space-y-8">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold text-slate-900 dark:text-white">
          About MEDICINE-CHECK
        </h1>
        <p className="text-slate-600 dark:text-slate-300 text-lg">
          An accessible, AI-assisted medicine package screening and verified information platform
          designed for ordinary people and elderly users in India.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 border border-slate-200 dark:border-slate-700 space-y-3">
          <Database className="w-8 h-8 text-blue-600" aria-hidden="true" />
          <h2 className="text-xl font-bold text-slate-900 dark:text-white">
            Verification Statuses
          </h2>
          <ul className="space-y-2 text-sm text-slate-700 dark:text-slate-300">
            <li>
              <span className="inline-block px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 font-semibold mr-1">
                VERIFIED
              </span>
              Reviewed against authoritative sources (e.g., CDSCO, WHO, NIH DailyMed, official
              manufacturer documents).
            </li>
            <li>
              <span className="inline-block px-2 py-0.5 rounded bg-amber-100 text-amber-800 font-semibold mr-1">
                PROVISIONAL
              </span>
              Obtained from a potentially useful source but not yet fully verified.
            </li>
            <li>
              <span className="inline-block px-2 py-0.5 rounded bg-slate-200 text-slate-800 font-semibold mr-1">
                UNVERIFIED
              </span>
              Not yet adequately verified.
            </li>
          </ul>
        </div>

        <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 border border-slate-200 dark:border-slate-700 space-y-3">
          <Users className="w-8 h-8 text-blue-600" aria-hidden="true" />
          <h2 className="text-xl font-bold text-slate-900 dark:text-white">
            Built for Accessibility
          </h2>
          <p className="text-sm text-slate-700 dark:text-slate-300">
            Includes large-font mode, high-contrast mode, dark/light themes, keyboard navigation,
            screen-reader labels, and browser text-to-speech in English, Hindi, Kannada, and
            Telugu.
          </p>
        </div>
      </div>
    </div>
  );
}

import { AlertTriangle } from 'lucide-react';

export default function Footer({ onNavigate }) {
  return (
    <footer className="bg-slate-100 dark:bg-slate-900 border-t border-slate-200 dark:border-slate-800 mt-12">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        <div className="bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 rounded-2xl p-4 flex items-start gap-3">
          <AlertTriangle className="w-6 h-6 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" aria-hidden="true" />
          <div className="text-sm text-amber-900 dark:text-amber-200">
            <p className="font-semibold mb-1">Important Medical &amp; Screening Disclaimer</p>
            <p>
              MEDICINE-CHECK is an informational and package-screening aid. A database match or image
              analysis never conclusively proves that a physical medicine is genuine, nor does it
              replace laboratory testing or regulatory verification. Always consult a qualified
              doctor, pharmacist, or national drug regulatory authority (such as CDSCO) before
              taking or discontinuing any medication.
            </p>
          </div>
        </div>

        <div className="flex flex-col sm:flex-row items-center justify-between gap-4 text-sm text-slate-600 dark:text-slate-400">
          <p>&copy; {new Date().getFullYear()} MEDICINE-CHECK. Built for public medicine safety.</p>
          <div className="flex items-center gap-4">
            <button
              type="button"
              onClick={() => onNavigate('safety')}
              className="hover:text-blue-600 dark:hover:text-blue-400 underline"
            >
              Safety Guidelines
            </button>
            <button
              type="button"
              onClick={() => onNavigate('about')}
              className="hover:text-blue-600 dark:hover:text-blue-400 underline"
            >
              About &amp; Sources
            </button>
          </div>
        </div>
      </div>
    </footer>
  );
}

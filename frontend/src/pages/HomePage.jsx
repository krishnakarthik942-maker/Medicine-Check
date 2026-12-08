import { useState } from 'react';
import {
  Camera,
  Search,
  ShieldCheck,
  Volume2,
  CheckCircle2,
  AlertCircle,
  Globe,
  ArrowRight,
} from 'lucide-react';
import { useAccessibility } from '../context/AccessibilityContext';

export default function HomePage({ onNavigate, onQuickSearch }) {
  const [query, setQuery] = useState('');
  const { speak, t } = useAccessibility();

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    if (query.trim()) {
      onQuickSearch(query.trim());
    } else {
      onNavigate('search');
    }
  };

  return (
    <div className="space-y-12">
      {/* Hero Section */}
      <section className="bg-gradient-to-br from-blue-600 via-blue-700 to-indigo-800 text-white rounded-3xl p-6 sm:p-10 shadow-lg">
        <div className="max-w-3xl space-y-5">
          <div className="inline-flex items-center gap-2 bg-white/15 backdrop-blur-sm px-3.5 py-1.5 rounded-full text-sm font-medium">
            <ShieldCheck className="w-4 h-4" aria-hidden="true" />
            <span>Accessible Medicine Screening &amp; Information</span>
          </div>
          <h1 className="text-3xl sm:text-4xl lg:text-5xl font-bold leading-tight">
            {t('heroTitle')}
          </h1>
          <p className="text-base sm:text-lg text-blue-100 leading-relaxed">
            {t('heroSubtitle')}
          </p>

          <div className="flex flex-wrap gap-3 pt-2">
            <button
              type="button"
              onClick={() => onNavigate('detect')}
              className="flex items-center gap-2 bg-white text-blue-700 hover:bg-blue-50 font-semibold px-6 py-3.5 rounded-2xl shadow-md transition text-base"
            >
              <Camera className="w-5 h-5" aria-hidden="true" />
              <span>{t('scanBtn')}</span>
            </button>
            <button
              type="button"
              onClick={() =>
                speak(
                  'Welcome to Medicine Check. You can scan a medicine package or search for medicine information.'
                )
              }
              className="flex items-center gap-2 bg-blue-500/40 hover:bg-blue-500/60 text-white border border-white/30 font-medium px-5 py-3.5 rounded-2xl transition text-base"
            >
              <Volume2 className="w-5 h-5" aria-hidden="true" />
              <span>{t('listenBtn')}</span>
            </button>
          </div>
        </div>
      </section>

      {/* Quick Medicine Search */}
      <section
        aria-labelledby="quick-search-heading"
        className="bg-white dark:bg-slate-800 rounded-3xl p-6 sm:p-8 shadow-sm border border-slate-200 dark:border-slate-700"
      >
        <h2
          id="quick-search-heading"
          className="text-xl sm:text-2xl font-bold text-slate-900 dark:text-white mb-2"
        >
          {t('searchHeading')}
        </h2>
        <p className="text-slate-600 dark:text-slate-300 mb-5 text-base">
          Search by brand name (e.g., Dolo 650, Calpol 500, Telma 40) or generic name (e.g.,
          Paracetamol, Metformin).
        </p>
        <form onSubmit={handleSearchSubmit} className="flex flex-col sm:flex-row gap-3">
          <label htmlFor="home-search-input" className="sr-only">
            Search medicines
          </label>
          <div className="relative flex-1">
            <Search
              className="w-5 h-5 text-slate-400 absolute left-4 top-1/2 -translate-y-1/2"
              aria-hidden="true"
            />
            <input
              id="home-search-input"
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t('searchPlaceholder')}
              className="w-full pl-12 pr-4 py-3.5 rounded-2xl border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-slate-900 text-slate-900 dark:text-white text-base focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <button
            type="submit"
            className="bg-blue-600 hover:bg-blue-700 text-white font-semibold px-7 py-3.5 rounded-2xl transition flex items-center justify-center gap-2 text-base"
          >
            <span>{t('searchBtn')}</span>
            <ArrowRight className="w-5 h-5" aria-hidden="true" />
          </button>
        </form>
      </section>

      {/* How It Works */}
      <section aria-labelledby="how-it-works-heading" className="space-y-6">
        <h2
          id="how-it-works-heading"
          className="text-2xl font-bold text-slate-900 dark:text-white"
        >
          How MEDICINE-CHECK Works
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 border border-slate-200 dark:border-slate-700 shadow-sm space-y-3">
            <div className="w-12 h-12 rounded-xl bg-blue-100 dark:bg-blue-900/50 text-blue-600 dark:text-blue-400 flex items-center justify-center">
              <Camera className="w-6 h-6" aria-hidden="true" />
            </div>
            <h3 className="text-lg font-bold text-slate-900 dark:text-white">
              1. Upload Package Photo
            </h3>
            <p className="text-slate-600 dark:text-slate-300 text-sm sm:text-base">
              Take a clear photo of the medicine strip, bottle, or box. Our system enhances image
              contrast and reads printed text.
            </p>
          </div>

          <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 border border-slate-200 dark:border-slate-700 shadow-sm space-y-3">
            <div className="w-12 h-12 rounded-xl bg-emerald-100 dark:bg-emerald-900/50 text-emerald-600 dark:text-emerald-400 flex items-center justify-center">
              <CheckCircle2 className="w-6 h-6" aria-hidden="true" />
            </div>
            <h3 className="text-lg font-bold text-slate-900 dark:text-white">
              2. Screen &amp; Compare
            </h3>
            <p className="text-slate-600 dark:text-slate-300 text-sm sm:text-base">
              Extracted brand, generic name, strength, manufacturer, and expiry date are compared
              against our structured database.
            </p>
          </div>

          <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 border border-slate-200 dark:border-slate-700 shadow-sm space-y-3">
            <div className="w-12 h-12 rounded-xl bg-amber-100 dark:bg-amber-900/50 text-amber-600 dark:text-amber-400 flex items-center justify-center">
              <AlertCircle className="w-6 h-6" aria-hidden="true" />
            </div>
            <h3 className="text-lg font-bold text-slate-900 dark:text-white">
              3. Review Risk Indicators
            </h3>
            <p className="text-slate-600 dark:text-slate-300 text-sm sm:text-base">
              Receive clear, easy-to-read explanations of any missing details, expired dates, or
              mismatched fields, plus recommended next steps.
            </p>
          </div>
        </div>
      </section>

      {/* Supported Languages */}
      <section className="bg-blue-50 dark:bg-slate-800/70 rounded-3xl p-6 sm:p-8 border border-blue-100 dark:border-slate-700 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div className="flex items-start gap-4">
          <div className="p-3 bg-blue-600 text-white rounded-2xl shrink-0">
            <Globe className="w-6 h-6" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-xl font-bold text-slate-900 dark:text-white">
              Multilingual &amp; Voice Accessible
            </h2>
            <p className="text-slate-700 dark:text-slate-300 mt-1">
              Designed for elderly users in India with support for{' '}
              <strong>English, हिन्दी (Hindi), ಕನ್ನಡ (Kannada), and తెలుగు (Telugu)</strong>, plus
              large-font mode and voice read-aloud.
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}

import { useState } from 'react';
import {
  Camera,
  Search,
  ShieldCheck,
  Volume2,
  CheckCircle2,
  FileCheck2,
  Repeat,
  HeartPulse,
  MessageCircle,
  ArrowRight,
  Sparkles,
} from 'lucide-react';
import { useAccessibility } from '../context/AccessibilityContext';

const POPULAR_SEARCHES = ['Dolo 650', 'Paracetamol', 'Metformin', 'Telma'];

function MedicineHeroIllustration() {
  return (
    <div className="relative w-full max-w-md mx-auto select-none" aria-hidden="true">
      <div className="absolute -inset-4 bg-sky-200/40 dark:bg-blue-900/20 rounded-full blur-2xl" />
      <svg
        viewBox="0 0 420 340"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="relative w-full h-auto drop-shadow-sm"
      >
        {/* Soft background circle */}
        <circle cx="210" cy="170" r="145" fill="#EFF6FF" stroke="#BFDBFE" strokeWidth="2" />
        <circle cx="210" cy="170" r="112" fill="#DBEAFE" fillOpacity="0.45" />

        {/* Prescription Card */}
        <rect x="62" y="88" width="146" height="178" rx="18" fill="#FFFFFF" stroke="#93C5FD" strokeWidth="2" />
        <rect x="80" y="108" width="44" height="10" rx="5" fill="#2563EB" />
        <text x="82" y="142" fill="#1E3A8A" fontSize="18" fontWeight="700" fontFamily="sans-serif">
          Rx
        </text>
        <rect x="114" y="130" width="74" height="8" rx="4" fill="#CBD5E1" />
        <rect x="80" y="160" width="108" height="8" rx="4" fill="#E2E8F0" />
        <rect x="80" y="180" width="90" height="8" rx="4" fill="#E2E8F0" />
        <rect x="80" y="200" width="100" height="8" rx="4" fill="#E2E8F0" />
        <rect x="80" y="226" width="76" height="20" rx="10" fill="#DBEAFE" />
        <circle cx="92" cy="236" r="5" fill="#2563EB" />
        <rect x="103" y="233" width="42" height="6" rx="3" fill="#1D4ED8" />

        {/* Medicine Bottle */}
        <rect x="226" y="106" width="108" height="156" rx="20" fill="#FFFFFF" stroke="#2563EB" strokeWidth="2.5" />
        <rect x="242" y="80" width="76" height="26" rx="8" fill="#1D4ED8" />
        <rect x="252" y="86" width="56" height="6" rx="3" fill="#93C5FD" />
        {/* Bottle Label */}
        <rect x="238" y="136" width="84" height="92" rx="12" fill="#EFF6FF" stroke="#BFDBFE" strokeWidth="1.5" />
        {/* Medical Cross */}
        <rect x="274" y="150" width="12" height="32" rx="4" fill="#2563EB" />
        <rect x="264" y="160" width="32" height="12" rx="4" fill="#2563EB" />
        <rect x="252" y="196" width="56" height="7" rx="3.5" fill="#93C5FD" />
        <rect x="260" y="210" width="40" height="6" rx="3" fill="#BFDBFE" />

        {/* Floating Shield Badge */}
        <g transform="translate(172, 44)">
          <path
            d="M38 4L68 16V38C68 58 54 73 38 78C22 73 8 58 8 38V16L38 4Z"
            fill="#2563EB"
            stroke="#FFFFFF"
            strokeWidth="3"
          />
          <path
            d="M27 39L35 47L51 30"
            stroke="#FFFFFF"
            strokeWidth="4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </g>

        {/* Two Pills */}
        <g transform="translate(310, 244) rotate(-25)">
          <rect x="0" y="0" width="46" height="20" rx="10" fill="#FFFFFF" stroke="#2563EB" strokeWidth="2" />
          <path d="M23 0H36C41.5228 0 46 4.47715 46 10C46 15.5228 41.5228 20 36 20H23V0Z" fill="#38BDF8" />
        </g>
        <g transform="translate(46, 250) rotate(18)">
          <rect x="0" y="0" width="42" height="18" rx="9" fill="#FFFFFF" stroke="#1D4ED8" strokeWidth="2" />
          <path d="M21 0H33C37.9706 0 42 4.02944 42 9C42 13.9706 37.9706 18 33 18H21V0Z" fill="#2563EB" />
        </g>
      </svg>
    </div>
  );
}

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

  const features = [
    {
      id: 'detect',
      title: 'Detect Medicine',
      description: 'Scan or upload a medicine strip or bottle photo to identify its brand and composition.',
      icon: Camera,
      actionLabel: 'Scan Package',
    },
    {
      id: 'prescription',
      title: 'Prescription Match',
      description: 'Compare your doctor’s prescription against the medicine you received for peace of mind.',
      icon: FileCheck2,
      actionLabel: 'Verify Match',
    },
    {
      id: 'alternatives',
      title: 'Alternative Medicines',
      description: 'Explore medicines with matching active ingredients, strengths, and dosage forms.',
      icon: Repeat,
      actionLabel: 'Find Alternatives',
    },
    {
      id: 'safety',
      title: 'Safety Information',
      description: 'Review clear warnings, storage guidance, and elderly-friendly medicine safety tips.',
      icon: HeartPulse,
      actionLabel: 'View Safety Guide',
    },
  ];

  return (
    <div className="space-y-12">
      {/* Premium Blue & White Hero Section */}
      <section className="relative overflow-hidden bg-gradient-to-br from-white via-blue-50/70 to-sky-50 dark:from-slate-900 dark:via-slate-900 dark:to-blue-950/40 rounded-3xl p-6 sm:p-10 lg:p-12 border border-blue-100 dark:border-slate-800 shadow-sm">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
          <div className="lg:col-span-7 space-y-6">
            <div className="inline-flex items-center gap-2 bg-blue-100/80 dark:bg-blue-900/40 text-blue-800 dark:text-blue-200 px-4 py-1.5 rounded-full text-sm font-semibold">
              <ShieldCheck className="w-4 h-4 text-blue-600 dark:text-blue-400" aria-hidden="true" />
              <span>Trusted Medicine Verification &amp; Screening</span>
            </div>

            <h1 className="text-3xl sm:text-4xl lg:text-5xl font-extrabold tracking-tight text-slate-900 dark:text-white leading-tight">
              {t('heroTitle')}
            </h1>

            <p className="text-base sm:text-lg text-slate-600 dark:text-slate-300 leading-relaxed max-w-2xl">
              {t('heroSubtitle')}
            </p>

            {/* Prominent Search Bar Directly Below Headline */}
            <form onSubmit={handleSearchSubmit} className="space-y-3 pt-1">
              <label htmlFor="home-search-input" className="sr-only">
                Search medicines
              </label>
              <div className="flex flex-col sm:flex-row gap-3 bg-white dark:bg-slate-800 p-2 rounded-2xl border border-blue-200 dark:border-slate-700 shadow-md">
                <div className="relative flex-1">
                  <Search
                    className="w-5 h-5 text-blue-500 absolute left-4 top-1/2 -translate-y-1/2"
                    aria-hidden="true"
                  />
                  <input
                    id="home-search-input"
                    type="text"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder={t('searchPlaceholder')}
                    className="w-full pl-12 pr-4 py-3 rounded-xl bg-transparent text-slate-900 dark:text-white text-base placeholder:text-slate-400 focus:outline-none"
                  />
                </div>
                <button
                  type="submit"
                  className="inline-flex items-center justify-center gap-2 bg-blue-600 hover:bg-blue-700 text-white font-semibold px-6 py-3 rounded-xl shadow-sm transition text-base cursor-pointer"
                >
                  <Search className="w-4 h-4" aria-hidden="true" />
                  <span>Search</span>
                </button>
              </div>

              {/* Popular Searches */}
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <span className="text-slate-500 dark:text-slate-400 font-medium">Popular:</span>
                {POPULAR_SEARCHES.map((item) => (
                  <button
                    key={item}
                    type="button"
                    onClick={() => onQuickSearch(item)}
                    className="px-3 py-1 rounded-full bg-blue-50 hover:bg-blue-100 dark:bg-slate-800 dark:hover:bg-slate-700 text-blue-700 dark:text-blue-300 border border-blue-200/80 dark:border-slate-700 font-medium transition cursor-pointer"
                  >
                    {item}
                  </button>
                ))}
              </div>
            </form>

            {/* Primary Action Buttons */}
            <div className="flex flex-wrap gap-3 pt-1">
              <button
                type="button"
                onClick={() => onNavigate('detect')}
                className="flex items-center gap-2 bg-slate-900 hover:bg-slate-800 dark:bg-blue-600 dark:hover:bg-blue-700 text-white font-semibold px-5 py-3 rounded-xl shadow-sm transition text-base cursor-pointer"
              >
                <Camera className="w-5 h-5" aria-hidden="true" />
                <span>{t('scanBtn')}</span>
              </button>
              <button
                type="button"
                onClick={() =>
                  speak(
                    'Welcome to Medicine Check. Search for a medicine, scan a package, or compare your prescription.'
                  )
                }
                className="flex items-center gap-2 bg-white hover:bg-blue-50 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-100 border border-slate-200 dark:border-slate-700 font-medium px-5 py-3 rounded-xl transition text-base cursor-pointer"
              >
                <Volume2 className="w-5 h-5 text-blue-600 dark:text-blue-400" aria-hidden="true" />
                <span>{t('listenBtn')}</span>
              </button>
            </div>
          </div>

          {/* Medicine Illustration */}
          <div className="lg:col-span-5">
            <MedicineHeroIllustration />
          </div>
        </div>
      </section>

      {/* Feature Cards */}
      <section aria-labelledby="features-heading" className="space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
          <div>
            <h2 id="features-heading" className="text-2xl font-bold text-slate-900 dark:text-white">
              Everything you need to check your medicines
            </h2>
            <p className="text-slate-600 dark:text-slate-300 mt-1">
              Clear, accessible tools designed for patients, caregivers, and families.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {features.map((feat) => {
            const Icon = feat.icon;
            return (
              <button
                key={feat.id}
                type="button"
                onClick={() => onNavigate(feat.id)}
                className="group text-left bg-white dark:bg-slate-800 rounded-2xl p-6 border border-slate-200 dark:border-slate-700 hover:border-blue-300 dark:hover:border-blue-500 shadow-sm hover:shadow-md transition flex flex-col justify-between cursor-pointer"
              >
                <div className="space-y-3">
                  <div className="w-12 h-12 rounded-xl bg-blue-50 dark:bg-blue-900/40 text-blue-600 dark:text-blue-400 flex items-center justify-center">
                    <Icon className="w-6 h-6" aria-hidden="true" />
                  </div>
                  <h3 className="text-lg font-bold text-slate-900 dark:text-white">
                    {feat.title}
                  </h3>
                  <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
                    {feat.description}
                  </p>
                </div>
                <div className="mt-5 inline-flex items-center gap-1.5 text-sm font-semibold text-blue-600 dark:text-blue-400 group-hover:gap-2.5 transition-all">
                  <span>{feat.actionLabel}</span>
                  <ArrowRight className="w-4 h-4" aria-hidden="true" />
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* Trust & Verification Standard Banner */}
      <section className="bg-white dark:bg-slate-800 rounded-3xl p-7 sm:p-8 border border-slate-200 dark:border-slate-700 space-y-4">
        <div className="flex items-center gap-2.5 text-slate-900 dark:text-white font-bold text-lg">
          <CheckCircle2 className="w-6 h-6 text-blue-600 dark:text-blue-400" aria-hidden="true" />
          <span>Our Verification Standard</span>
        </div>
        <ul className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm text-slate-600 dark:text-slate-300">
          <li className="flex items-start gap-2.5">
            <span className="w-2 h-2 rounded-full bg-blue-600 mt-1.5 shrink-0" />
            <span>Clear labels: <strong>MATCHED</strong>, <strong>NOT MATCHED</strong>, or <strong>UNVERIFIED</strong>.</span>
          </li>
          <li className="flex items-start gap-2.5">
            <span className="w-2 h-2 rounded-full bg-blue-600 mt-1.5 shrink-0" />
            <span>Never claims two medicines are interchangeable by name alone.</span>
          </li>
          <li className="flex items-start gap-2.5">
            <span className="w-2 h-2 rounded-full bg-blue-600 mt-1.5 shrink-0" />
            <span>Always consult a licensed pharmacist or doctor before changing medication.</span>
          </li>
        </ul>
      </section>
    </div>
  );
}

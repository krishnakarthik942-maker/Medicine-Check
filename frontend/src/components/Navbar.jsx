import { useState } from 'react';
import {
  ShieldCheck,
  ShieldAlert,
  Search,
  Camera,
  Info,
  HeartPulse,
  Lock,
  Sun,
  Moon,
  Type,
  Contrast,
  Menu,
  X,
  Globe,
  Volume2,
  FileCheck2,
  User,
} from 'lucide-react';
import { useAccessibility } from '../context/AccessibilityContext';

const NAV_ITEMS = [
  { id: 'home', labelKey: 'navHome', icon: HeartPulse },
  { id: 'detect', labelKey: 'navDetect', icon: Camera },
  { id: 'prescription', labelKey: 'navPrescription', icon: FileCheck2 },
  { id: 'search', labelKey: 'navSearch', icon: Search },
  { id: 'alternatives', labelKey: 'navAlternatives', icon: ShieldAlert },
  { id: 'safety', labelKey: 'navSafety', icon: ShieldCheck },
  { id: 'about', labelKey: 'navAbout', icon: Info },
];

const LANGUAGES = [
  { code: 'en', label: 'English' },
  { code: 'hi', label: 'हिन्दी (Hindi)' },
  { code: 'kn', label: 'ಕನ್ನಡ (Kannada)' },
  { code: 'te', label: 'తెలుగు (Telugu)' },
];

export default function Navbar({ activePage, onNavigate, currentUser }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const {
    darkMode,
    setDarkMode,
    largeFont,
    setLargeFont,
    highContrast,
    setHighContrast,
    language,
    setLanguage,
    t,
  } = useAccessibility();

  const handleNav = (id) => {
    onNavigate(id);
    setMobileOpen(false);
  };

  return (
    <header className="sticky top-0 z-40 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-700 shadow-sm">
      {/* Top Accessibility Bar */}
      <div className="bg-blue-50 dark:bg-slate-800 border-b border-blue-100 dark:border-slate-700 px-4 py-1.5">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-2 text-xs sm:text-sm">
          <span className="text-blue-900 dark:text-blue-200 font-medium">
            {t('accessibleBanner')}
          </span>
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="lang-select" className="sr-only">
              Select Language
            </label>
            <div className="flex items-center gap-1 bg-white dark:bg-slate-700 rounded-md px-2 py-1 border border-slate-200 dark:border-slate-600">
              <Globe className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" aria-hidden="true" />
              <select
                id="lang-select"
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                aria-label="Select Language"
                className="bg-transparent text-slate-800 dark:text-slate-100 focus:outline-none text-xs sm:text-sm"
              >
                {LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code} className="dark:bg-slate-800">
                    {l.label}
                  </option>
                ))}
              </select>
            </div>

            <button
              type="button"
              onClick={() => setLargeFont(!largeFont)}
              aria-pressed={largeFont}
              aria-label="Toggle large font mode"
              className={`flex items-center gap-1 px-2.5 py-1 rounded-md border text-xs sm:text-sm font-medium transition ${
                largeFont
                  ? 'bg-blue-600 text-white border-blue-600'
                  : 'bg-white dark:bg-slate-700 text-slate-700 dark:text-slate-200 border-slate-200 dark:border-slate-600 hover:bg-slate-100 dark:hover:bg-slate-600'
              }`}
            >
              <Type className="w-3.5 h-3.5" aria-hidden="true" />
              <span>A+</span>
            </button>

            <button
              type="button"
              onClick={() => setHighContrast(!highContrast)}
              aria-pressed={highContrast}
              aria-label="Toggle high contrast mode"
              className={`flex items-center gap-1 px-2.5 py-1 rounded-md border text-xs sm:text-sm font-medium transition ${
                highContrast
                  ? 'bg-blue-600 text-white border-blue-600'
                  : 'bg-white dark:bg-slate-700 text-slate-700 dark:text-slate-200 border-slate-200 dark:border-slate-600 hover:bg-slate-100 dark:hover:bg-slate-600'
              }`}
            >
              <Contrast className="w-3.5 h-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Contrast</span>
            </button>

            <button
              type="button"
              onClick={() => setDarkMode(!darkMode)}
              aria-pressed={darkMode}
              aria-label={darkMode ? 'Switch to light mode' : 'Switch to dark mode'}
              title={darkMode ? 'Switch to light mode' : 'Switch to dark mode'}
              className="flex items-center gap-1 px-2.5 py-1 rounded-md border bg-white dark:bg-slate-700 text-slate-700 dark:text-slate-200 border-slate-200 dark:border-slate-600 hover:bg-slate-100 dark:hover:bg-slate-600 transition"
            >
              {darkMode ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
              <span className="hidden sm:inline">{darkMode ? 'Light' : 'Dark'}</span>
            </button>
          </div>
        </div>
      </div>

      {/* Main Navigation */}
      <nav aria-label="Main Navigation" className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          <button
            type="button"
            onClick={() => handleNav('home')}
            className="flex items-center gap-2.5 text-left focus:outline-none focus:ring-2 focus:ring-blue-500 rounded-lg p-1"
          >
            <div className="bg-blue-600 text-white p-2 rounded-xl shadow-sm">
              <ShieldCheck className="w-6 h-6" aria-hidden="true" />
            </div>
            <div>
              <span className="block text-lg font-bold tracking-tight text-slate-900 dark:text-white">
                MEDICINE-CHECK
              </span>
              <span className="block text-xs text-slate-500 dark:text-slate-400">
                {t('appSubtitle')}
              </span>
            </div>
          </button>

          {/* Desktop Nav */}
          <div className="hidden md:flex items-center gap-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = activePage === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleNav(item.id)}
                  aria-current={isActive ? 'page' : undefined}
                  className={`flex items-center gap-1.5 px-3 py-2 rounded-xl text-sm font-medium transition focus:outline-none focus:ring-2 focus:ring-blue-500 ${
                    isActive
                      ? 'bg-blue-600 text-white shadow-sm'
                      : 'text-slate-700 dark:text-slate-200 hover:bg-blue-50 dark:hover:bg-slate-800'
                  }`}
                >
                  <Icon className="w-4 h-4" aria-hidden="true" />
                  <span>{t(item.labelKey)}</span>
                </button>
              );
            })}
            <button
              type="button"
              onClick={() => handleNav(currentUser ? 'userProfile' : 'userLogin')}
              className={`ml-1 flex items-center gap-1.5 px-3 py-2 rounded-xl text-sm font-semibold border transition cursor-pointer ${
                activePage === 'userLogin' || activePage === 'userProfile'
                  ? 'bg-blue-700 text-white border-blue-700'
                  : 'bg-blue-50 dark:bg-slate-800 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-slate-700 hover:bg-blue-100'
              }`}
            >
              <User className="w-4 h-4" aria-hidden="true" />
              <span>{currentUser ? 'My Profile' : 'Sign In'}</span>
            </button>
          </div>

          {/* Mobile Menu Button */}
          <button
            type="button"
            onClick={() => setMobileOpen(!mobileOpen)}
            aria-expanded={mobileOpen}
            aria-label="Toggle navigation menu"
            className="md:hidden p-2 rounded-lg text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            {mobileOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
          </button>
        </div>

        {/* Mobile Nav */}
        {mobileOpen && (
          <div className="md:hidden pb-4 space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = activePage === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleNav(item.id)}
                  aria-current={isActive ? 'page' : undefined}
                  className={`w-full flex items-center gap-2.5 px-4 py-3 rounded-xl text-base font-medium transition ${
                    isActive
                      ? 'bg-blue-600 text-white'
                      : 'text-slate-700 dark:text-slate-200 hover:bg-blue-50 dark:hover:bg-slate-800'
                  }`}
                >
                  <Icon className="w-5 h-5" aria-hidden="true" />
                  <span>{t(item.labelKey)}</span>
                </button>
              );
            })}
            <button
              type="button"
              onClick={() => handleNav(currentUser ? 'userProfile' : 'userLogin')}
              className="w-full flex items-center gap-2.5 px-4 py-3 rounded-xl text-base font-semibold bg-blue-50 dark:bg-slate-800 text-blue-700 dark:text-blue-300"
            >
              <User className="w-5 h-5" aria-hidden="true" />
              <span>{currentUser ? 'My Profile' : 'Sign In (Mobile OTP)'}</span>
            </button>
          </div>
        )}
      </nav>
    </header>
  );
}

import { useState } from 'react';
import {
  ShieldAlert,
  CheckCircle2,
  AlertTriangle,
  HelpCircle,
  Volume2,
  Loader2,
  ArrowLeft,
} from 'lucide-react';
import { apiRequest } from '../services/api';
import { useAccessibility } from '../context/AccessibilityContext';

const CLASSIFICATION_STYLES = {
  EXACT_EQUIVALENT: {
    box: 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200 dark:border-emerald-800 text-emerald-900 dark:text-emerald-200',
    icon: CheckCircle2,
    labelKey: 'altExactEquivalent',
  },
  POSSIBLE_ALTERNATIVE: {
    box: 'bg-amber-50 dark:bg-amber-950/40 border-amber-200 dark:border-amber-800 text-amber-900 dark:text-amber-200',
    icon: HelpCircle,
    labelKey: 'altPossibleAlternative',
  },
  NOT_EQUIVALENT: {
    box: 'bg-red-50 dark:bg-red-950/40 border-red-200 dark:border-red-800 text-red-900 dark:text-red-200',
    icon: AlertTriangle,
    labelKey: 'altNotEquivalent',
  },
  UNVERIFIED: {
    box: 'bg-slate-100 dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-900 dark:text-slate-200',
    icon: HelpCircle,
    labelKey: 'altUnverified',
  },
};

export default function AlternativeMedicinesPage() {
  const { speak, t } = useAccessibility();

  const [symptom, setSymptom] = useState('');
  const [medicine, setMedicine] = useState('');
  const [age, setAge] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);

  const handleFind = async (e) => {
    e.preventDefault();
    if (!medicine.trim()) {
      setError('Please enter a medicine name.');
      return;
    }
    setLoading(true);
    setError('');
    setResult(null);
    try {
      const params = new URLSearchParams();
      params.set('q', medicine.trim());
      if (symptom.trim()) params.set('symptom', symptom.trim());
      params.set('limit', '20');
      const data = await apiRequest(`/api/medicines/alternatives?${params.toString()}`);
      setResult(data);
    } catch (err) {
      setError(err.message || 'Failed to find alternatives. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const renderMedicineCard = (med, isOriginal) => {
    const style = CLASSIFICATION_STYLES[med.classification] || CLASSIFICATION_STYLES.UNVERIFIED;
    const Icon = style.icon;
    const comp1 = med.active_ingredients || '';
    const comp2 = med.strength_display || '';
    return (
      <div
        key={med.id}
        className={`rounded-2xl p-5 border shadow-sm space-y-3 ${style.box}`}
      >
        <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
          <div className="flex items-center gap-2">
            <Icon className="w-5 h-5 shrink-0" aria-hidden="true" />
            <span
              className={`font-semibold text-sm ${isOriginal ? 'text-slate-900 dark:text-white' : ''}`}
            >
              {isOriginal ? t('altOriginal') : t(style.labelKey)}
            </span>
          </div>
          {med.is_discontinued && (
            <span className="text-xs font-semibold text-red-600 dark:text-red-400">
              Discontinued
            </span>
          )}
        </div>
        <h3 className={`text-lg font-bold ${isOriginal ? 'text-slate-900 dark:text-white' : 'text-slate-700 dark:text-slate-300'}`}>
          {med.name}
        </h3>
        <div className="space-y-1 text-sm">
          {med.generic_name && (
            <div className="flex justify-between">
              <dt className="text-slate-500 dark:text-slate-400">{t('altActiveIngredient')}</dt>
              <dd className="text-slate-900 dark:text-slate-200">{med.generic_name}</dd>
            </div>
          )}
          {comp1 && (
            <div className="flex justify-between">
              <dt className="text-slate-500 dark:text-slate-400">Composition</dt>
              <dd className="text-slate-900 dark:text-slate-200">{comp1}</dd>
            </div>
          )}
          {comp2 && comp2 !== comp1 && (
            <div className="flex justify-between">
              <dt className="text-slate-500 dark:text-slate-400">Strength</dt>
              <dd className="text-slate-900 dark:text-slate-200">{comp2}</dd>
            </div>
          )}
          {med.dosage_form && (
            <div className="flex justify-between">
              <dt className="text-slate-500 dark:text-slate-400">Form</dt>
              <dd className="text-slate-900 dark:text-slate-200">{med.dosage_form}</dd>
            </div>
          )}
          {med.manufacturer_name && (
            <div className="flex justify-between">
              <dt className="text-slate-500 dark:text-slate-400">Manufacturer</dt>
              <dd className="text-slate-900 dark:text-slate-200">{med.manufacturer_name}</dd>
            </div>
          )}
          {med.price_inr && (
            <div className="flex justify-between">
              <dt className="text-slate-500 dark:text-slate-400">Price</dt>
              <dd className="text-slate-900 dark:text-slate-200">₹{med.price_inr}</dd>
            </div>
          )}
          <div className="flex justify-between">
            <dt className="text-slate-500 dark:text-slate-400">Classification</dt>
            <dd className="text-slate-900 dark:text-slate-200 font-medium">
              {t(style.labelKey)}
            </dd>
          </div>
        </div>
        <p className="text-xs text-slate-600 dark:text-slate-400 italic">
          {med.classification_reason}
        </p>
      </div>
    );
  };

  return (
    <div className="max-w-5xl mx-auto space-y-8">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold text-slate-900 dark:text-white">
          {t('alternativeTitle')}
        </h1>
        <p className="text-slate-600 dark:text-slate-300 text-base">
          {t('alternativeSubtitle')}
        </p>
      </div>

      <form
        onSubmit={handleFind}
        className="bg-white dark:bg-slate-800 rounded-3xl p-6 sm:p-8 border border-slate-200 dark:border-slate-700 shadow-sm space-y-5"
      >
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div className="space-y-2">
            <label htmlFor="symptom-input" className="block text-sm font-medium text-slate-700 dark:text-slate-300">
              {t('altLabelSymptom')}
            </label>
            <input
              id="symptom-input"
              type="text"
              value={symptom}
              onChange={(e) => setSymptom(e.target.value)}
              placeholder="e.g., fever, headache, pain"
              className="w-full pl-4 pr-4 py-3 rounded-2xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-900 dark:text-white text-base focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <div className="space-y-2">
            <label htmlFor="medicine-input" className="block text-sm font-medium text-slate-700 dark:text-slate-300">
              {t('altLabelMedicine')}
            </label>
            <input
              id="medicine-input"
              type="text"
              value={medicine}
              onChange={(e) => setMedicine(e.target.value)}
              placeholder="e.g., Dolo 650, Paracetamol, Crocin"
              className="w-full pl-4 pr-4 py-3 rounded-2xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-900 dark:text-white text-base focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <div className="space-y-2">
            <label htmlFor="age-input" className="block text-sm font-medium text-slate-700 dark:text-slate-300">
              {t('altLabelAge')}
            </label>
            <input
              id="age-input"
              type="number"
              value={age}
              onChange={(e) => setAge(e.target.value)}
              placeholder="e.g., 65"
              min="0"
              max="120"
              className="w-full pl-4 pr-4 py-3 rounded-2xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-900 dark:text-white text-base focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800 text-red-800 dark:text-red-200 p-4 rounded-2xl text-sm"
          >
            {error}
          </div>
        )}

        <button
          type="submit"
          disabled={loading || !medicine.trim()}
          className="w-full sm:w-auto inline-flex items-center justify-center gap-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white font-bold px-10 py-4 rounded-2xl shadow-lg transition text-lg"
        >
          {loading ? (
            <>
              <Loader2 className="w-5 h-5 animate-spin" aria-hidden="true" />
              <span>FINDING ALTERNATIVES...</span>
            </>
          ) : (
            <>
              <ShieldAlert className="w-6 h-6" aria-hidden="true" />
              <span>{t('altBtnFind')}</span>
            </>
          )}
        </button>
      </form>

      {result && (
        <div className="space-y-6">
          <div className="flex items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => setResult(null)}
              className="inline-flex items-center gap-2 text-blue-600 dark:text-blue-400 font-medium hover:underline"
            >
              <ArrowLeft className="w-4 h-4" aria-hidden="true" />
              <span>Search another medicine</span>
            </button>
            <button
              type="button"
              onClick={() =>
                speak(
                  result.original_medicine
                    ? `${result.original_medicine.name}. Active ingredient ${result.original_medicine.generic_name || 'not detected'}. ${result.alternatives.length} alternatives found.`
                    : t('altNoOriginal')
                )
              }
              className="inline-flex items-center gap-1.5 bg-white/80 dark:bg-slate-900/60 px-3.5 py-2 rounded-xl text-sm font-semibold shadow-sm"
            >
              <Volume2 className="w-4 h-4" aria-hidden="true" />
              <span>{t('readAloud')}</span>
            </button>
          </div>

          <div className="bg-white dark:bg-slate-800 rounded-3xl p-5 border border-slate-200 dark:border-slate-700 shadow-sm space-y-4">
            {result.original_medicine ? (
              <>
                <div className="border-b border-slate-200 dark:border-slate-700 pb-3">
                  <h2 className="text-lg font-bold text-slate-900 dark:text-white flex items-center gap-2">
                    <ShieldAlert className="w-5 h-5" aria-hidden="true" />
                    {t('altYourMedicine')}
                  </h2>
                </div>
                {renderMedicineCard(result.original_medicine, true)}
              </>
            ) : (
              <div className="bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 rounded-2xl p-4">
                <p className="text-amber-900 dark:text-amber-200 text-sm">{t('altNoOriginal')}</p>
              </div>
            )}

            {result.original_medicine && result.original_medicine.generic_name && (
              <div className="bg-blue-50 dark:bg-blue-950/40 border border-blue-200 dark:border-blue-800 rounded-2xl p-4">
                <h3 className="text-sm font-bold text-blue-900 dark:text-blue-300 mb-1">
                  {t('altActiveIngredient')}
                </h3>
                <p className="text-slate-900 dark:text-slate-200 text-sm">
                  {result.original_medicine.generic_name}
                </p>
              </div>
            )}

            <div className="space-y-3">
              <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                {t('altPossibleAlternatives')}
              </h2>
              {result.alternatives.length === 0 ? (
                <div className="bg-slate-50 dark:bg-slate-800/50 rounded-2xl p-6 text-center border border-slate-200 dark:border-slate-700">
                  <p className="text-slate-600 dark:text-slate-400 text-sm">
                    {t('altNoAlternatives')}
                  </p>
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  {result.alternatives.map((med) => renderMedicineCard(med, false))}
                </div>
              )}
            </div>

            <div className="bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 rounded-2xl p-4">
              <h3 className="text-sm font-bold text-amber-900 dark:text-amber-300 mb-2 flex items-center gap-2">
                <AlertTriangle className="w-4 h-4" aria-hidden="true" />
                {t('altSafetyWarnings')}
              </h3>
              <ul className="list-disc pl-5 text-sm text-amber-900 dark:text-amber-200 space-y-1">
                <li>{t('altConsult')}</li>
                <li>
                  Same ingredient does not always mean interchangeable. Strength and formulation matter.
                </li>
                <li>{t('altCatalogueNote')}</li>
              </ul>
            </div>
          </div>

          {result.symptom_info && (
            <div className="bg-blue-50 dark:bg-blue-950/40 border border-blue-200 dark:border-blue-800 rounded-2xl p-4">
              <h3 className="text-sm font-bold text-blue-900 dark:text-blue-300 mb-1">
                About your symptom
              </h3>
              <p className="text-slate-900 dark:text-slate-200 text-sm">{result.symptom_info}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

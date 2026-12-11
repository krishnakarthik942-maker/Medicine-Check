import { useState, useEffect } from 'react';
import {
  Search,
  Volume2,
  ExternalLink,
  AlertTriangle,
  CheckCircle2,
  Clock,
  HelpCircle,
  ArrowLeft,
} from 'lucide-react';
import { apiRequest } from '../services/api';
import { useAccessibility } from '../context/AccessibilityContext';

const UNAVAILABLE = 'Information not available in the verified database.';

function VerificationBadge({ status }) {
  const styles = {
    VERIFIED: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-300',
    PROVISIONAL: 'bg-amber-100 text-amber-800 dark:bg-amber-900/50 dark:text-amber-300',
    UNVERIFIED: 'bg-slate-200 text-slate-800 dark:bg-slate-700 dark:text-slate-300',
  };
  const icons = {
    VERIFIED: CheckCircle2,
    PROVISIONAL: Clock,
    UNVERIFIED: HelpCircle,
  };
  const Icon = icons[status] || HelpCircle;
  return (
    <span
      className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold ${
        styles[status] || styles.UNVERIFIED
      }`}
    >
      <Icon className="w-3.5 h-3.5" aria-hidden="true" />
      <span>{status}</span>
    </span>
  );
}

export default function MedicineSearchPage({ initialQuery = '' }) {
  const [query, setQuery] = useState(initialQuery);
  const [results, setResults] = useState([]);
  const [total, setTotal] = useState(0);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const { speak } = useAccessibility();

  const mapCatalogueItem = (cat) => {
    const comp1 = cat.short_composition1 || '';
    const comp2 = cat.short_composition2 || '';
    const strengthMatch = comp1.match(/\(?\s*(\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%))\s*\)/i)
      || comp1.match(/(\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%))/i);
    const strength = strengthMatch ? strengthMatch[1] : null;
    const genericName = comp1.replace(/\(\s*\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%)\s*\)/i, '').trim() || comp1 || null;
    const activeIngredients = [comp1, comp2].filter(Boolean).join(' + ') || null;
    return {
      id: cat.id,
      brand_name: cat.name,
      generic_name: genericName,
      active_ingredients: activeIngredients,
      strength: strength,
      dosage_form: cat.product_type || cat.pack_size_label || null,
      manufacturer: cat.manufacturer_name || null,
      verification_status: 'UNVERIFIED',
      price_inr: cat.price_inr,
      pack_size_label: cat.pack_size_label,
      is_discontinued: cat.is_discontinued || false,
      dataset_id: cat.dataset_id,
      source_name: 'Indian Medicine Catalogue',
      source_url: null,
      approved_uses: null,
      common_side_effects: null,
      warnings: null,
      interactions: null,
      storage_information: null,
      prescription_category: null,
      updated_at: null,
    };
  };

  const fetchMedicines = async (searchTerm) => {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams();
      if (searchTerm.trim()) {
        params.set('q', searchTerm.trim());
      }
      params.set('limit', '20');
      const endpoint = `/api/medicines/catalogue/search?${params.toString()}`;
      const data = await apiRequest(endpoint);
      setResults((data.items || []).map(mapCatalogueItem));
      setTotal(data.total || 0);
    } catch (err) {
      setError(err.message || 'Failed to load medicines');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchMedicines(initialQuery);
  }, [initialQuery]);

  const handleSubmit = (e) => {
    e.preventDefault();
    setSelected(null);
    fetchMedicines(query);
  };

  if (selected) {
    const fields = [
      { label: 'Brand Name', value: selected.brand_name },
      { label: 'Generic Name', value: selected.generic_name },
      { label: 'Active Ingredients', value: selected.active_ingredients },
      { label: 'Strength', value: selected.strength },
      { label: 'Dosage Form', value: selected.dosage_form },
      { label: 'Manufacturer', value: selected.manufacturer },
      { label: 'Approved Indications / Uses', value: selected.approved_uses },
      { label: 'Common Side Effects', value: selected.common_side_effects },
      { label: 'Important Warnings', value: selected.warnings },
      { label: 'Drug Interactions', value: selected.interactions },
      { label: 'Storage Instructions', value: selected.storage_information },
      { label: 'Prescription Category', value: selected.prescription_category },
      { label: 'Source of Information', value: selected.source_name },
      {
        label: 'Last Updated Date',
        value: selected.updated_at ? new Date(selected.updated_at).toLocaleDateString() : null,
      },
    ];

    return (
      <div className="max-w-4xl mx-auto space-y-6">
        <button
          type="button"
          onClick={() => setSelected(null)}
          className="inline-flex items-center gap-2 text-blue-600 dark:text-blue-400 font-medium hover:underline"
        >
          <ArrowLeft className="w-4 h-4" aria-hidden="true" />
          <span>Back to search results</span>
        </button>

        <div className="bg-white dark:bg-slate-800 rounded-3xl p-6 sm:p-8 border border-slate-200 dark:border-slate-700 shadow-sm space-y-6">
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-200 dark:border-slate-700 pb-5">
            <div>
              <div className="flex flex-wrap items-center gap-3">
                <h1 className="text-2xl sm:text-3xl font-bold text-slate-900 dark:text-white">
                  {selected.brand_name}
                </h1>
                <VerificationBadge status={selected.verification_status} />
              </div>
              <p className="text-slate-600 dark:text-slate-300 mt-1 text-lg">
                {selected.generic_name} &bull; {selected.strength} ({selected.dosage_form})
              </p>
            </div>

            <button
              type="button"
              onClick={() =>
                speak(
                  `${selected.brand_name}, ${selected.generic_name}, ${selected.strength}. Uses: ${
                    selected.approved_uses || UNAVAILABLE
                  }. Warnings: ${selected.warnings || UNAVAILABLE}`
                )
              }
              className="inline-flex items-center gap-2 bg-blue-600 hover:bg-blue-700 text-white px-4 py-2.5 rounded-xl font-medium transition"
            >
              <Volume2 className="w-4 h-4" aria-hidden="true" />
              <span>Read Aloud</span>
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {fields.map((f) => (
              <div
                key={f.label}
                className="bg-slate-50 dark:bg-slate-900/60 rounded-2xl p-4 border border-slate-100 dark:border-slate-700"
              >
                <dt className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  {f.label}
                </dt>
                <dd className="mt-1.5 text-slate-900 dark:text-slate-100 text-sm sm:text-base">
                  {f.value || UNAVAILABLE}
                </dd>
              </div>
            ))}
          </div>

          {selected.source_url && (
            <div className="pt-2">
              <a
                href={selected.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 text-sm text-blue-600 dark:text-blue-400 hover:underline"
              >
                <span>View reference source</span>
                <ExternalLink className="w-4 h-4" aria-hidden="true" />
              </a>
            </div>
          )}

          <div className="bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 rounded-2xl p-4 flex items-start gap-3 text-sm text-amber-900 dark:text-amber-200">
            <AlertTriangle className="w-5 h-5 shrink-0 mt-0.5 text-amber-600" aria-hidden="true" />
            <p>
              This information is for general educational reference only. Do not start, stop, or
              change any prescribed dose without consulting a qualified doctor or pharmacist.
            </p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold text-slate-900 dark:text-white">Medicine Search</h1>
        <p className="text-slate-600 dark:text-slate-300">
          Search by brand name, generic name, active ingredient, manufacturer, strength, or dosage
          form.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col sm:flex-row gap-3">
        <label htmlFor="medicine-search-input" className="sr-only">
          Search medicines
        </label>
        <div className="relative flex-1">
          <Search
            className="w-5 h-5 text-slate-400 absolute left-4 top-1/2 -translate-y-1/2"
            aria-hidden="true"
          />
          <input
            id="medicine-search-input"
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="e.g., Dolo 650, Calpol 500, Telma 40, Paracetamol, Metformin..."
            className="w-full pl-12 pr-4 py-3.5 rounded-2xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-base focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
        <button
          type="submit"
          className="bg-blue-600 hover:bg-blue-700 text-white font-semibold px-7 py-3.5 rounded-2xl transition text-base"
        >
          Search
        </button>
      </form>

      {error && (
        <div
          role="alert"
          className="bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800 text-red-800 dark:text-red-200 p-4 rounded-2xl"
        >
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-slate-600 dark:text-slate-300 py-8 text-center">
          Searching medicine database...
        </p>
      ) : results.length === 0 ? (
        <div className="bg-white dark:bg-slate-800 rounded-2xl p-8 text-center border border-slate-200 dark:border-slate-700">
          <p className="text-slate-700 dark:text-slate-300 text-lg">
            No matching medicines found in the database.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Showing {results.length} of {total} medicines
          </p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {results.map((med) => (
              <button
                key={med.id}
                type="button"
                onClick={() => setSelected(med)}
                className="text-left bg-white dark:bg-slate-800 hover:border-blue-400 dark:hover:border-blue-500 rounded-2xl p-5 border border-slate-200 dark:border-slate-700 shadow-sm transition space-y-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <div className="flex items-start justify-between gap-2">
                  <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                    {med.brand_name}
                  </h2>
                  <VerificationBadge status={med.verification_status} />
                </div>
                <p className="text-sm font-medium text-blue-700 dark:text-blue-300">
                  {med.generic_name} &bull; {med.strength}
                </p>
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  {med.dosage_form} &bull; {med.manufacturer}
                </p>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

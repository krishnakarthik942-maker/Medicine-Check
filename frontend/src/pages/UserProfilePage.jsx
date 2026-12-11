import { useCallback, useEffect, useState } from 'react';
import {
  User,
  Download,
  Trash2,
  LogOut,
  ShieldCheck,
  Camera,
  FileCheck2,
  Search,
  ShieldAlert,
  Loader2,
} from 'lucide-react';
import { API_BASE_URL, apiRequest, clearUserSession, getUserToken, setUserSession } from '../services/api';

export default function UserProfilePage({ onNavigate, onLogoutComplete, onSessionExpired }) {
  const [profile, setProfile] = useState(null);
  const [displayName, setDisplayName] = useState('');
  const [retentionDays, setRetentionDays] = useState(90);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [statusMsg, setStatusMsg] = useState('');

  const loadData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [prof, hist] = await Promise.all([
        apiRequest('/api/user/profile'),
        apiRequest('/api/user/history'),
      ]);
      setProfile(prof);
      setDisplayName(prof.display_name || '');
      setRetentionDays(Number(prof.retention_days || 90));
      setHistory(Array.isArray(hist.items) ? hist.items : []);
    } catch (err) {
      const msg = String(err?.message || '');
      if (msg.toLowerCase().includes('expired') || msg.toLowerCase().includes('401') || msg.toLowerCase().includes('sign in')) {
        clearUserSession();
        if (onSessionExpired) onSessionExpired();
      } else {
        setError(msg || 'Failed to load profile data.');
      }
    } finally {
      setLoading(false);
    }
  }, [onSessionExpired]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    setStatusMsg('');
    try {
      const updated = await apiRequest('/api/user/profile', {
        method: 'PUT',
        body: JSON.stringify({ display_name: displayName.trim(), retention_days: Number(retentionDays) || 90 }),
      });
      setProfile(updated);
      setUserSession(getUserToken(), updated);
      setStatusMsg('Profile & privacy preferences updated.');
    } catch (err) {
      setError(err?.message || 'Could not update profile.');
    } finally {
      setSaving(false);
    }
  };

  const handleDownloadReport = async (reportId) => {
    try {
      const tok = getUserToken();
      const resp = await fetch(`${API_BASE_URL}/api/user/reports/${encodeURIComponent(reportId)}/download`, {
        headers: tok ? { Authorization: `Bearer ${tok}` } : {},
      });
      if (!resp.ok) throw new Error(`Download failed (${resp.status})`);
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${reportId}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err?.message || 'Could not download report.');
    }
  };

  const handleDeleteReport = async (reportId) => {
    try {
      await apiRequest(`/api/user/reports/${encodeURIComponent(reportId)}`, { method: 'DELETE' });
      setHistory((prev) => prev.filter((r) => r.report_id !== reportId));
    } catch (err) {
      setError(err?.message || 'Could not delete report.');
    }
  };

  const handleClearHistory = async () => {
    if (!window.confirm('Permanently delete all saved verification history from your account?')) return;
    try {
      await apiRequest('/api/user/history', { method: 'DELETE' });
      setHistory([]);
      setStatusMsg('All personal verification history deleted.');
    } catch (err) {
      setError(err?.message || 'Failed to clear history.');
    }
  };

  const handleLogout = async () => {
    try {
      await apiRequest('/api/auth/logout', { method: 'POST' });
    } catch {
      // Ignore network errors, always clear local user session
    } finally {
      clearUserSession();
      if (onLogoutComplete) onLogoutComplete();
    }
  };

  if (loading) {
    return (
      <div className="max-w-4xl mx-auto py-12 flex items-center justify-center gap-2 text-blue-600">
        <Loader2 className="w-5 h-5 animate-spin" />
        <span>Loading your account...</span>
      </div>
    );
  }

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="bg-white dark:bg-slate-800 rounded-3xl p-6 border border-slate-200 dark:border-slate-700 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-2xl bg-blue-600 text-white flex items-center justify-center">
            <User className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
              {profile?.display_name || 'Verified Patient Account'}
            </h1>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              Verified Mobile: <strong className="text-blue-700 dark:text-blue-300">{profile?.phone_e164 || profile?.phone_masked}</strong>
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={handleLogout}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-red-50 hover:bg-red-100 text-red-700 font-semibold text-sm cursor-pointer"
        >
          <LogOut className="w-4 h-4" />
          <span>Sign Out</span>
        </button>
      </div>

      {error && (
        <div role="alert" className="bg-red-50 border border-red-200 text-red-800 rounded-2xl p-4 text-sm">
          {error}
        </div>
      )}
      {statusMsg && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-2xl p-4 text-sm">
          {statusMsg}
        </div>
      )}

      {/* Quick Tools */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {[
          { id: 'detect', label: 'Detect Package', icon: Camera },
          { id: 'prescription', label: 'Prescription Match', icon: FileCheck2 },
          { id: 'search', label: 'Medicine Search', icon: Search },
          { id: 'alternatives', label: 'Find Alternatives', icon: ShieldAlert },
        ].map((tool) => {
          const Icon = tool.icon;
          return (
            <button
              key={tool.id}
              type="button"
              onClick={() => onNavigate(tool.id)}
              className="bg-white dark:bg-slate-800 hover:bg-blue-50 dark:hover:bg-slate-700 border border-slate-200 dark:border-slate-700 rounded-2xl p-4 text-left space-y-2 transition cursor-pointer"
            >
              <Icon className="w-5 h-5 text-blue-600" />
              <div className="text-sm font-semibold text-slate-900 dark:text-white">{tool.label}</div>
            </button>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Profile & Privacy Controls */}
        <form onSubmit={handleSaveProfile} className="bg-white dark:bg-slate-800 rounded-3xl p-6 border border-slate-200 dark:border-slate-700 space-y-4">
          <div className="flex items-center gap-2 font-bold text-slate-900 dark:text-white">
            <ShieldCheck className="w-5 h-5 text-blue-600" />
            <span>Profile &amp; Privacy Controls</span>
          </div>
          <div>
            <label htmlFor="prof-name" className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
              Optional Display Name
            </label>
            <input
              id="prof-name"
              type="text"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="e.g. Krishna"
              className="w-full rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="prof-retention" className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
              Report Retention Policy (Days)
            </label>
            <input
              id="prof-retention"
              type="number"
              min={1}
              max={365}
              value={retentionDays}
              onChange={(e) => setRetentionDays(e.target.value)}
              className="w-full rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
            />
          </div>
          <button
            type="submit"
            disabled={saving}
            className="w-full py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold cursor-pointer"
          >
            {saving ? 'Saving...' : 'Save Preferences'}
          </button>
          <button
            type="button"
            onClick={handleClearHistory}
            className="w-full py-2 rounded-xl border border-red-200 text-red-700 hover:bg-red-50 text-xs font-semibold cursor-pointer"
          >
            Delete All My History
          </button>
        </form>

        {/* Personal Verification History */}
        <div className="lg:col-span-2 bg-white dark:bg-slate-800 rounded-3xl p-6 border border-slate-200 dark:border-slate-700 space-y-4">
          <h2 className="text-lg font-bold text-slate-900 dark:text-white">
            Personal Verification History ({history.length})
          </h2>
          {history.length === 0 ? (
            <p className="text-sm text-slate-500 dark:text-slate-400">
              No saved verifications yet. Any package screening or prescription verification performed while signed in appears here.
            </p>
          ) : (
            <div className="space-y-3">
              {history.map((item) => (
                <div
                  key={item.report_id}
                  className="rounded-2xl border border-slate-200 dark:border-slate-700 p-4 flex flex-wrap items-center justify-between gap-3"
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-bold text-sm text-slate-900 dark:text-white">{item.title}</span>
                      <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-blue-100 text-blue-800">
                        {item.verdict}
                      </span>
                    </div>
                    <p className="text-xs text-slate-600 dark:text-slate-300 truncate">{item.summary}</p>
                    <p className="text-[11px] text-slate-400">ID: {item.report_id} · {item.created_at}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => handleDownloadReport(item.report_id)}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold cursor-pointer"
                    >
                      <Download className="w-3.5 h-3.5" />
                      <span>PDF</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDeleteReport(item.report_id)}
                      aria-label={`Delete report ${item.report_id}`}
                      className="p-2 rounded-xl border border-red-200 text-red-600 hover:bg-red-50 cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

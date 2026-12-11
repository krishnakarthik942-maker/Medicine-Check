import { useState, useEffect } from 'react';
import { Lock, Database, LogOut, RefreshCw, CheckCircle2, Clock, HelpCircle } from 'lucide-react';
import { apiRequest } from '../services/api';

export default function AdminDashboardPage() {
  const [token, setToken] = useState(() => sessionStorage.getItem('admin_token') || '');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loginError, setLoginError] = useState('');
  const [dbStatus, setDbStatus] = useState(null);
  const [medicines, setMedicines] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [loading, setLoading] = useState(false);

  const fetchDashboardData = async (authToken) => {
    setLoading(true);
    try {
      const headers = { Authorization: `Bearer ${authToken}` };
      const [statusData, medData, logsData] = await Promise.all([
        apiRequest('/api/admin/db-status', { headers }),
        apiRequest('/api/admin/medicines?limit=50', { headers }),
        apiRequest('/api/admin/audit-logs?limit=20', { headers }),
      ]);
      setDbStatus(statusData);
      setMedicines(medData.items || []);
      setAuditLogs(logsData.items || []);
    } catch (err) {
      if (err.message.includes('401') || err.message.includes('expired')) {
        handleLogout();
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (token) {
      fetchDashboardData(token);
    }
  }, [token]);

  const handleLogin = async (e) => {
    e.preventDefault();
    setLoginError('');
    try {
      const data = await apiRequest('/api/admin/login', {
        method: 'POST',
        body: JSON.stringify({ username, password }),
      });
      sessionStorage.setItem('admin_token', data.access_token);
      setToken(data.access_token);
    } catch (err) {
      setLoginError(err.message || 'Login failed');
    }
  };

  const handleLogout = () => {
    sessionStorage.removeItem('admin_token');
    setToken('');
    setDbStatus(null);
    setMedicines([]);
    setAuditLogs([]);
  };

  const handleStatusChange = async (medId, newStatus) => {
    try {
      await apiRequest(`/api/admin/medicines/${medId}`, {
        method: 'PUT',
        headers: { Authorization: `Bearer ${token}` },
        body: JSON.stringify({ verification_status: newStatus }),
      });
      fetchDashboardData(token);
    } catch (err) {
      alert(err.message || 'Failed to update status');
    }
  };

  if (!token) {
    return (
      <div className="max-w-md mx-auto bg-white dark:bg-slate-800 rounded-3xl p-8 border border-slate-200 dark:border-slate-700 shadow-sm space-y-6">
        <div className="flex items-center gap-3">
          <div className="p-3 bg-blue-100 dark:bg-blue-900/50 text-blue-600 rounded-2xl">
            <Lock className="w-6 h-6" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Admin Login</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              Authorized administrators only
            </p>
          </div>
        </div>

        <form onSubmit={handleLogin} className="space-y-4">
          <div>
            <label htmlFor="admin-user" className="block text-sm font-medium mb-1">
              Username
            </label>
            <input
              id="admin-user"
              type="text"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full rounded-xl border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-slate-900 px-4 py-2.5"
            />
          </div>
          <div>
            <label htmlFor="admin-pass" className="block text-sm font-medium mb-1">
              Password
            </label>
            <input
              id="admin-pass"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-xl border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-slate-900 px-4 py-2.5"
            />
          </div>
          {loginError && (
            <p role="alert" className="text-sm text-red-600 dark:text-red-400">
              {loginError}
            </p>
          )}
          <button
            type="submit"
            className="w-full bg-blue-600 hover:bg-blue-700 text-white font-semibold py-3 rounded-xl transition"
          >
            Sign In
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Database className="w-7 h-7 text-blue-600" aria-hidden="true" />
          <h1 className="text-3xl font-bold text-slate-900 dark:text-white">Admin Dashboard</h1>
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => fetchDashboardData(token)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-600 text-sm font-medium"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
            <span>Refresh</span>
          </button>
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-red-600 text-white text-sm font-medium"
          >
            <LogOut className="w-4 h-4" aria-hidden="true" />
            <span>Logout</span>
          </button>
        </div>
      </div>

      {dbStatus && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-white dark:bg-slate-800 p-5 rounded-2xl border border-slate-200 dark:border-slate-700">
            <p className="text-sm text-slate-500">Total Records</p>
            <p className="text-3xl font-bold mt-1">{dbStatus.total_records}</p>
          </div>
          <div className="bg-emerald-50 dark:bg-emerald-950/30 p-5 rounded-2xl border border-emerald-200 dark:border-emerald-800">
            <p className="text-sm text-emerald-700 dark:text-emerald-300 flex items-center gap-1">
              <CheckCircle2 className="w-4 h-4" /> Verified
            </p>
            <p className="text-3xl font-bold mt-1 text-emerald-900 dark:text-emerald-200">
              {dbStatus.verified_records}
            </p>
          </div>
          <div className="bg-amber-50 dark:bg-amber-950/30 p-5 rounded-2xl border border-amber-200 dark:border-amber-800">
            <p className="text-sm text-amber-700 dark:text-amber-300 flex items-center gap-1">
              <Clock className="w-4 h-4" /> Provisional
            </p>
            <p className="text-3xl font-bold mt-1 text-amber-900 dark:text-amber-200">
              {dbStatus.provisional_records}
            </p>
          </div>
          <div className="bg-slate-100 dark:bg-slate-800 p-5 rounded-2xl border border-slate-200 dark:border-slate-700">
            <p className="text-sm text-slate-600 dark:text-slate-400 flex items-center gap-1">
              <HelpCircle className="w-4 h-4" /> Unverified
            </p>
            <p className="text-3xl font-bold mt-1">{dbStatus.unverified_records}</p>
          </div>
        </div>
      )}

      {/* Medicine Records Management */}
      <div className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700 overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-700">
          <h2 className="text-lg font-bold">Medicine Records &amp; Verification</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-900/50 text-slate-600 dark:text-slate-400">
              <tr>
                <th className="px-6 py-3">Brand</th>
                <th className="px-6 py-3">Generic</th>
                <th className="px-6 py-3">Strength</th>
                <th className="px-6 py-3">Source</th>
                <th className="px-6 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-700">
              {medicines.map((m) => (
                <tr key={m.id}>
                  <td className="px-6 py-3 font-medium">{m.brand_name}</td>
                  <td className="px-6 py-3">{m.generic_name}</td>
                  <td className="px-6 py-3">{m.strength}</td>
                  <td className="px-6 py-3 text-xs text-slate-500">{m.source_name}</td>
                  <td className="px-6 py-3">
                    <select
                      aria-label={`Verification status for ${m.brand_name}`}
                      value={m.verification_status}
                      onChange={(e) => handleStatusChange(m.id, e.target.value)}
                      className="rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 px-2.5 py-1 text-xs font-semibold"
                    >
                      <option value="VERIFIED">VERIFIED</option>
                      <option value="PROVISIONAL">PROVISIONAL</option>
                      <option value="UNVERIFIED">UNVERIFIED</option>
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Audit Logs */}
      <div className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700 p-6 space-y-3">
        <h2 className="text-lg font-bold">Recent Audit Logs</h2>
        {auditLogs.length === 0 ? (
          <p className="text-sm text-slate-500">No audit events recorded yet.</p>
        ) : (
          <ul className="space-y-2 text-sm">
            {auditLogs.map((log) => (
              <li key={log.id} className="border-b border-slate-100 dark:border-slate-700 pb-2">
                <span className="font-semibold">{log.action}</span> by{' '}
                <span className="text-blue-600 dark:text-blue-400">{log.actor}</span> &mdash;{' '}
                {log.details}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

import { useEffect, useState } from 'react';
import { Smartphone, KeyRound, RefreshCw, ArrowLeft, Loader2, ShieldCheck, CheckCircle2 } from 'lucide-react';
import { apiRequest, setUserSession } from '../services/api';

export default function UserLoginPage({ onLoginSuccess, onCancel }) {
  const [step, setStep] = useState('phone'); // 'phone' | 'otp'
  const [phone, setPhone] = useState('');
  const [otp, setOtp] = useState('');
  const [challengeId, setChallengeId] = useState('');
  const [deliveryInfo, setDeliveryInfo] = useState(null);
  const [cooldown, setCooldown] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = setInterval(() => {
      setCooldown((c) => (c > 0 ? c - 1 : 0));
    }, 1000);
    return () => clearInterval(t);
  }, [cooldown]);

  const validatePhoneDigits = (val) => {
    const clean = val.replace(/[\s\-()]/g, '').replace(/^\+?91/, '');
    return /^[6-9]\d{9}$/.test(clean);
  };

  const handleSendOtp = async (e) => {
    if (e) e.preventDefault();
    if (loading) return;
    if (!validatePhoneDigits(phone)) {
      setError('Please enter a valid 10-digit Indian mobile number (starting with 6–9).');
      return;
    }
    setLoading(true);
    setError('');
    try {
      const data = await apiRequest('/api/auth/otp/send', {
        method: 'POST',
        body: JSON.stringify({ phone: phone.trim() }),
      });
      setChallengeId(data.challenge_id || '');
      setDeliveryInfo(data);
      setCooldown(Number(data.resend_after_seconds || 30));
      setStep('otp');
    } catch (err) {
      setError(err?.message || 'Could not send OTP. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOtp = async (e) => {
    e.preventDefault();
    if (loading) return;
    const cleanOtp = otp.replace(/\s+/g, '');
    if (!/^\d{6}$/.test(cleanOtp)) {
      setError('Please enter the 6-digit numeric OTP.');
      return;
    }
    setLoading(true);
    setError('');
    try {
      const data = await apiRequest('/api/auth/otp/verify', {
        method: 'POST',
        body: JSON.stringify({
          phone: phone.trim(),
          otp: cleanOtp,
          challenge_id: challengeId || null,
        }),
      });
      setUserSession(data.access_token, data.user);
      if (onLoginSuccess) onLoginSuccess(data);
    } catch (err) {
      setError(err?.message || 'OTP verification failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-md mx-auto py-8 px-4">
      <div className="bg-white dark:bg-slate-800 rounded-3xl border border-blue-100 dark:border-slate-700 shadow-lg p-6 sm:p-8 space-y-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-2xl bg-blue-600 text-white flex items-center justify-center shadow-sm">
              <ShieldCheck className="w-6 h-6" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-slate-900 dark:text-white">Patient Sign In</h1>
              <p className="text-xs text-slate-500 dark:text-slate-400">Passwordless +91 Mobile OTP Verification</p>
            </div>
          </div>
          {onCancel && (
            <button
              type="button"
              onClick={onCancel}
              className="text-xs font-medium text-blue-600 dark:text-blue-400 hover:underline inline-flex items-center gap-1 cursor-pointer"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              Back
            </button>
          )}
        </div>

        {step === 'phone' ? (
          <form onSubmit={handleSendOtp} className="space-y-4">
            <div>
              <label htmlFor="user-mobile-input" className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1.5">
                Mobile Number
              </label>
              <div className="flex rounded-xl border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-slate-900 overflow-hidden focus-within:ring-2 focus-within:ring-blue-500">
                <span className="inline-flex items-center px-3.5 bg-blue-50 dark:bg-slate-800 text-blue-800 dark:text-blue-200 font-semibold text-sm border-r border-slate-300 dark:border-slate-600">
                  +91
                </span>
                <input
                  id="user-mobile-input"
                  type="tel"
                  inputMode="numeric"
                  autoComplete="tel-national"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="9876543210"
                  className="flex-1 bg-transparent px-3.5 py-2.5 text-slate-900 dark:text-white text-base focus:outline-none"
                />
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-1.5">
                New users are automatically registered after OTP verification. No password required.
              </p>
            </div>

            {error && (
              <div role="alert" className="bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800 text-red-800 dark:text-red-200 rounded-xl p-3 text-sm">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full inline-flex items-center justify-center gap-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white font-semibold py-3 rounded-xl shadow transition cursor-pointer"
            >
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Smartphone className="w-4 h-4" />}
              <span>{loading ? 'Sending OTP...' : 'Send 6-Digit OTP'}</span>
            </button>
          </form>
        ) : (
          <form onSubmit={handleVerifyOtp} className="space-y-4">
            <div className="bg-blue-50 dark:bg-blue-950/40 border border-blue-200 dark:border-blue-800 rounded-xl p-3.5 text-xs text-blue-900 dark:text-blue-200 space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-semibold flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4 text-blue-600" />
                  OTP Challenge Created for {deliveryInfo?.phone_masked || `+91 ${phone}`}
                </span>
              </div>
              <p>{deliveryInfo?.message}</p>
            </div>

            <div>
              <label htmlFor="user-otp-input" className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1.5">
                Enter 6-Digit OTP
              </label>
              <input
                id="user-otp-input"
                type="text"
                inputMode="numeric"
                maxLength={6}
                autoComplete="one-time-code"
                value={otp}
                onChange={(e) => setOtp(e.target.value)}
                placeholder="6-digit code"
                className="w-full rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 px-4 py-3 text-center text-xl tracking-widest font-bold text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            {error && (
              <div role="alert" className="bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800 text-red-800 dark:text-red-200 rounded-xl p-3 text-sm">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full inline-flex items-center justify-center gap-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white font-semibold py-3 rounded-xl shadow transition cursor-pointer"
            >
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <KeyRound className="w-4 h-4" />}
              <span>{loading ? 'Verifying OTP...' : 'Verify OTP & Sign In'}</span>
            </button>

            <div className="flex items-center justify-between pt-1 text-xs">
              <button
                type="button"
                disabled={cooldown > 0 || loading}
                onClick={() => handleSendOtp()}
                className="inline-flex items-center gap-1 font-semibold text-blue-600 dark:text-blue-400 disabled:opacity-40 hover:underline cursor-pointer"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>{cooldown > 0 ? `Resend OTP in ${cooldown}s` : 'Resend OTP'}</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setStep('phone');
                  setOtp('');
                  setError('');
                }}
                className="font-medium text-slate-600 dark:text-slate-400 hover:underline cursor-pointer"
              >
                Change Mobile Number
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}

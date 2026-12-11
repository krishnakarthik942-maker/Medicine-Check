import { useState } from 'react';
import { X, Send, Volume2, AlertTriangle, Loader2, Mic } from 'lucide-react';
import { apiRequest } from '../services/api';
import { useAccessibility } from '../context/AccessibilityContext';

export default function AssistantModal({ isOpen, onClose }) {
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      text: 'Hello! Ask me about any medicine in our database (e.g., Dolo 650, Telma 40, Glycomet 500). I can also read answers aloud.',
      isEmergency: false,
    },
  ]);
  const [loading, setLoading] = useState(false);
  const [listening, setListening] = useState(false);
  const { language, speak, stopSpeaking, t } = useAccessibility();

  const speechSupported =
    typeof window !== 'undefined' &&
    ('SpeechRecognition' in window || 'webkitSpeechRecognition' in window);

  const handleVoiceInput = () => {
    if (!speechSupported) return;
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    const recognition = new SpeechRec();
    const langMap = { en: 'en-IN', hi: 'hi-IN', kn: 'kn-IN', te: 'te-IN' };
    recognition.lang = langMap[language] || 'en-IN';
    recognition.onstart = () => setListening(true);
    recognition.onend = () => setListening(false);
    recognition.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript || '';
      if (transcript) setInput(transcript);
    };
    recognition.start();
  };

  if (!isOpen) return null;

  const handleSend = async (e) => {
    e.preventDefault();
    if (!input.trim() || loading) return;

    const userMsg = input.trim();
    setInput('');
    setMessages((prev) => [...prev, { role: 'user', text: userMsg }]);
    setLoading(true);

    try {
      const data = await apiRequest('/api/assistant/chat', {
        method: 'POST',
        body: JSON.stringify({ message: userMsg, language }),
      });
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', text: data.reply, isEmergency: data.is_emergency },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: err.message || 'Unable to reach assistant right now.',
          isEmergency: false,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="assistant-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <div className="bg-white dark:bg-slate-900 rounded-3xl shadow-2xl border border-slate-200 dark:border-slate-700 w-full max-w-lg flex flex-col max-h-[85vh]">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200 dark:border-slate-800">
          <h2 id="assistant-title" className="text-lg font-bold text-slate-900 dark:text-white">
            Multilingual Medicine Assistant
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close assistant"
            className="p-2 rounded-xl text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {messages.map((m, idx) => (
            <div
              key={idx}
              className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}
            >
              <div
                className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm sm:text-base ${
                  m.role === 'user'
                    ? 'bg-blue-600 text-white'
                    : m.isEmergency
                    ? 'bg-red-50 dark:bg-red-950/50 border border-red-300 dark:border-red-800 text-red-900 dark:text-red-200'
                    : 'bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-slate-100'
                }`}
              >
                {m.isEmergency && (
                  <div className="flex items-center gap-1.5 font-bold mb-1">
                    <AlertTriangle className="w-4 h-4" aria-hidden="true" />
                    <span>Emergency Notice</span>
                  </div>
                )}
                <p>{m.text}</p>
                {m.role === 'assistant' && (
                  <div className="mt-2 flex items-center gap-3">
                    <button
                      type="button"
                      onClick={() => speak(m.text)}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 dark:text-blue-400 hover:underline"
                    >
                      <Volume2 className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>{t('readAloud')}</span>
                    </button>
                    <button
                      type="button"
                      onClick={stopSpeaking}
                      className="text-xs font-semibold text-slate-500 hover:underline"
                    >
                      {t('stopSpeaking')}
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
          {loading && (
            <div className="flex items-center gap-2 text-sm text-slate-500">
              <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
              <span>Thinking...</span>
            </div>
          )}
        </div>

        <form
          onSubmit={handleSend}
          className="p-4 border-t border-slate-200 dark:border-slate-800 flex gap-2"
        >
          <label htmlFor="assistant-input" className="sr-only">
            Ask a question about a medicine
          </label>
          <input
            id="assistant-input"
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about Dolo 650, Telma 40..."
            className="flex-1 rounded-xl border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-slate-800 px-4 py-2.5 text-sm text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          {speechSupported && (
            <button
              type="button"
              onClick={handleVoiceInput}
              aria-label="Voice input"
              className={`px-3 py-2.5 rounded-xl border transition ${
                listening
                  ? 'bg-red-600 text-white border-red-600'
                  : 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-600'
              }`}
            >
              <Mic className="w-4 h-4" aria-hidden="true" />
            </button>
          )}
          <button
            type="submit"
            disabled={loading || !input.trim()}
            aria-label="Send message"
            className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white px-4 py-2.5 rounded-xl transition"
          >
            <Send className="w-4 h-4" aria-hidden="true" />
          </button>
        </form>
      </div>
    </div>
  );
}

import { createContext, useContext, useState, useEffect } from 'react';
import { translate } from '../i18n/translations';

const AccessibilityContext = createContext(null);

export function AccessibilityProvider({ children }) {
  const [darkMode, setDarkMode] = useState(() => {
    try {
      return localStorage.getItem('theme') === 'dark';
    } catch {
      return false;
    }
  });
  const [largeFont, setLargeFont] = useState(false);
  const [highContrast, setHighContrast] = useState(false);
  const [language, setLanguage] = useState('en');

  useEffect(() => {
    const root = document.documentElement;
    if (darkMode) {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    try {
      localStorage.setItem('theme', darkMode ? 'dark' : 'light');
    } catch {
      // ignore storage errors
    }
    if (largeFont) {
      root.style.fontSize = '120%';
    } else {
      root.style.fontSize = '100%';
    }
  }, [darkMode, largeFont]);

  const speak = (text) => {
    if (!('speechSynthesis' in window) || !text) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    const langMap = {
      en: 'en-IN',
      hi: 'hi-IN',
      kn: 'kn-IN',
      te: 'te-IN',
    };
    utterance.lang = langMap[language] || 'en-IN';
    utterance.rate = 0.9; // Slightly slower for elderly users
    window.speechSynthesis.speak(utterance);
  };

  const stopSpeaking = () => {
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
  };

  const t = (key) => translate(language, key);

  return (
    <AccessibilityContext.Provider
      value={{
        darkMode,
        setDarkMode,
        largeFont,
        setLargeFont,
        highContrast,
        setHighContrast,
        language,
        setLanguage,
        speak,
        stopSpeaking,
        t,
      }}
    >
      <div className={highContrast ? 'contrast-125' : ''}>{children}</div>
    </AccessibilityContext.Provider>
  );
}

export function useAccessibility() {
  const ctx = useContext(AccessibilityContext);
  if (!ctx) {
    throw new Error('useAccessibility must be used within AccessibilityProvider');
  }
  return ctx;
}

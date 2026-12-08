import { useState } from 'react';
import { AccessibilityProvider } from './context/AccessibilityContext';
import Navbar from './components/Navbar';
import Footer from './components/Footer';
import HomePage from './pages/HomePage';
import SafetyPage from './pages/SafetyPage';
import AboutPage from './pages/AboutPage';
import MedicineSearchPage from './pages/MedicineSearchPage';
import DetectMedicinePage from './pages/DetectMedicinePage';
import AdminDashboardPage from './pages/AdminDashboardPage';
import PrescriptionMatchPage from './pages/PrescriptionMatchPage';
import AssistantModal from './components/AssistantModal';

export default function App() {
  const [activePage, setActivePage] = useState('home');
  const [searchQuery, setSearchQuery] = useState('');
  const [assistantOpen, setAssistantOpen] = useState(false);

  const handleQuickSearch = (query) => {
    setSearchQuery(query);
    setActivePage('search');
  };

  return (
    <AccessibilityProvider>
      <div className="min-h-screen flex flex-col bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 transition-colors">
        <Navbar
          activePage={activePage}
          onNavigate={setActivePage}
          onOpenAssistant={() => setAssistantOpen(true)}
        />

        <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
          {activePage === 'home' && (
            <HomePage onNavigate={setActivePage} onQuickSearch={handleQuickSearch} />
          )}
          {activePage === 'safety' && <SafetyPage />}
          {activePage === 'about' && <AboutPage />}
          {activePage === 'detect' && <DetectMedicinePage />}
          {activePage === 'prescription' && <PrescriptionMatchPage />}
          {activePage === 'search' && (
            <MedicineSearchPage initialQuery={searchQuery} />
          )}
          {activePage === 'admin' && <AdminDashboardPage />}
        </main>

        <Footer onNavigate={setActivePage} />
        <AssistantModal isOpen={assistantOpen} onClose={() => setAssistantOpen(false)} />
      </div>
    </AccessibilityProvider>
  );
}

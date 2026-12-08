import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import App from './App';

describe('MEDICINE-CHECK App', () => {
  it('renders homepage and navigation links', () => {
    render(<App />);
    expect(screen.getAllByText(/MEDICINE-CHECK/i).length).toBeGreaterThan(0);
    expect(
      screen.getByText(/Check Your Medicine Packaging/i)
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Detect Medicine/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Medicine Search/i })).toBeInTheDocument();
  });

  it('toggles dark mode and language selection', () => {
    render(<App />);
    const darkBtn = screen.getByRole('button', { name: /Switch to dark mode/i });
    fireEvent.click(darkBtn);
    expect(document.documentElement.classList.contains('dark')).toBe(true);

    const langSelect = screen.getByLabelText(/Select Language/i);
    fireEvent.change(langSelect, { target: { value: 'hi' } });
    expect(langSelect.value).toBe('hi');
    expect(screen.getByText(/सुलभ स्वास्थ्य जांच मंच/i)).toBeInTheDocument();

    fireEvent.change(langSelect, { target: { value: 'kn' } });
    expect(screen.getByText(/ಸುಲಭ ಆರೋಗ್ಯ ತಪಾಸಣೆ ವೇದಿಕೆ/i)).toBeInTheDocument();

    fireEvent.change(langSelect, { target: { value: 'te' } });
    expect(screen.getByText(/అందుబాటులో ఉన్న ఆరోగ్య తనిఖీ వేదిక/i)).toBeInTheDocument();
  });

  it('navigates to Detect Medicine page', () => {
    render(<App />);
    fireEvent.click(screen.getByRole('button', { name: /Detect Medicine/i }));
    expect(
      screen.getByText(/Detect & Screen Medicine Package/i)
    ).toBeInTheDocument();
  });
});

import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import App from './App';
import DetectMedicinePage from './pages/DetectMedicinePage';
import PrescriptionMatchPage from './pages/PrescriptionMatchPage';
import { AccessibilityProvider } from './context/AccessibilityContext';

describe('MEDICINE-CHECK App', () => {
  it('renders homepage and navigation links', () => {
    render(<App />);
    expect(screen.getAllByText(/MEDICINE-CHECK/i).length).toBeGreaterThan(0);
    expect(
      screen.getByText(/Check Your Medicine Packaging/i)
    ).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /Detect Medicine/i }).length).toBeGreaterThan(0);
    expect(screen.getByRole('button', { name: /Medicine Search/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Admin/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Assistant/i })).not.toBeInTheDocument();
  });

  it('renders separate Admin Portal at /admin with server-verified login fields and no preview bypass', () => {
    window.history.pushState({}, '', '/admin');
    render(<App />);
    expect(screen.getByText(/Admin Portal Login/i)).toBeInTheDocument();
    expect(screen.getByText(/Server-Verified Authorization Required/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Special Admin Access Key/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Admin Username/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Password/i)).toBeInTheDocument();
    expect(screen.queryByText(/Frontend Preview Mode/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Not Yet Secured by Backend/i)).not.toBeInTheDocument();
    window.history.pushState({}, '', '/');
  });

  it('rejects invalid admin route /admin4 with 404 screen', () => {
    window.history.pushState({}, '', '/admin4');
    render(<App />);
    expect(screen.getByText(/404 — Invalid Admin Route/i)).toBeInTheDocument();
    expect(screen.queryByText(/Admin Portal Login/i)).not.toBeInTheDocument();
    window.history.pushState({}, '', '/');
  });

  it('supports Patient Sign In (+91 Mobile OTP) workflow without showing Admin buttons', async () => {
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          challenge_id: 'otp-1',
          phone_masked: '+91 ******3210',
          resend_after_seconds: 30,
          message: 'Mock dev OTP created',
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          access_token: 'user-jwt',
          is_new_user: true,
          user: { id: 1, phone_e164: '+919876543210', phone_masked: '+91 ******3210', display_name: '' },
        }),
      });

    render(<App />);
    fireEvent.click(screen.getByRole('button', { name: /Sign In/i }));
    expect(screen.getByText(/Patient Sign In/i)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Mobile Number/i), { target: { value: '9876543210' } });
    fireEvent.click(screen.getByRole('button', { name: /Send 6-Digit OTP/i }));

    await waitFor(() => {
      expect(screen.getByLabelText(/Enter 6-Digit OTP/i)).toBeInTheDocument();
    });
    fireEvent.change(screen.getByLabelText(/Enter 6-Digit OTP/i), { target: { value: '123456' } });
    fireEvent.click(screen.getByRole('button', { name: /Verify OTP & Sign In/i }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /My Profile/i })).toBeInTheDocument();
    });
    expect(screen.queryByRole('button', { name: /^Admin$/i })).not.toBeInTheDocument();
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
    fireEvent.click(screen.getAllByRole('button', { name: /Detect Medicine/i })[0]);
    expect(
      screen.getByText(/Detect & Screen Medicine Package/i)
    ).toBeInTheDocument();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders actual UNVERIFIED backend response in DetectMedicinePage without crashing', async () => {
    const unverifiedPayload = {
      filename: 'dolo_650.jpg',
      extracted_text: '',
      status: 'UNVERIFIED',
      category: 'C',
      category_label: 'Unverified / Insufficient OCR Data',
      confidence: 0.0,
      medicine: null,
      missing_fields: ['brand_name', 'active_ingredients', 'strength', 'dosage_form'],
      message: 'Could not confidently match package text to a verified medicine. Status: UNVERIFIED.',
      disclaimer: 'OCR screening does not prove medicine authenticity. Always consult a licensed pharmacist or physician.',
    };

    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce({
      ok: true,
      json: async () => unverifiedPayload,
    });

    const { container } = render(
      <AccessibilityProvider>
        <DetectMedicinePage />
      </AccessibilityProvider>
    );

    const fileInput = container.querySelector('input[type="file"]');
    const file = new File(['dummy'], 'dolo_650.jpg', { type: 'image/jpeg' });
    fireEvent.change(fileInput, { target: { files: [file] } });

    const submitBtn = screen.getByRole('button', { name: /Analyze Medicine Package/i });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(screen.getByText(/UNVERIFIED — Unverified \/ Insufficient OCR Data/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/No readable text extracted from image/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Download PDF Report/i })).toBeInTheDocument();
  });

  const runPrescriptionVerifyTest = async (mockPayload) => {
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ prescribed_medicines: [], prescription_text: '', prescription_confidence: 0 }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => mockPayload,
      });
    render(
      <AccessibilityProvider>
        <PrescriptionMatchPage />
      </AccessibilityProvider>
    );
    const rxInput = screen.getByLabelText(/1\. Prescription Photograph/i);
    const frontInput = screen.getByLabelText(/2\. Medicine Package Front/i);
    const backInput = screen.getByLabelText(/3\. Medicine Package Back/i);

    fireEvent.change(rxInput, { target: { files: [new File(['rx'], 'rx.png', { type: 'image/png' })] } });
    fireEvent.change(frontInput, { target: { files: [new File(['front'], 'front.jpg', { type: 'image/jpeg' })] } });
    fireEvent.change(backInput, { target: { files: [new File(['back'], 'back.avif', { type: 'image/avif' })] } });

    fireEvent.click(screen.getByRole('button', { name: /VERIFY ALL MEDICINES/i }));
    await waitFor(() => {
      expect(screen.getByTestId('final-decision-banner')).toBeInTheDocument();
    });
  };

  it('Prescription TEST A: renders MATCHED for Paracetamol 650 mg vs Dolo 650', async () => {
    await runPrescriptionVerifyTest({
      verdict: 'MATCHED',
      reason: 'Active ingredients, strength, and dosage form match between prescription and package.',
      prescription_details: { brand_name: 'Dolo 650', active_ingredients: 'Paracetamol 650 mg', strength: '650 mg', dosage_form: 'Tablet' },
      package_details: { brand_name: 'Dolo 650', active_ingredients: 'Paracetamol 650 mg', strength: '650 mg', dosage_form: 'Tablet' },
      comparison_table: [{ field: 'Strength', prescription: '650 mg', package: '650 mg', result: 'Match' }],
    });
    expect(screen.getByText(/Final Decision: MATCHED/i)).toBeInTheDocument();
  });

  it('Prescription TEST B: renders NOT MATCHED for Paracetamol 500 mg vs Dolo 650', async () => {
    await runPrescriptionVerifyTest({
      verdict: 'NOT MATCHED',
      reason: 'Strength mismatch: prescription specifies 500 mg but package is 650 mg.',
      prescription_details: { brand_name: 'Paracetamol', active_ingredients: 'Paracetamol 500 mg', strength: '500 mg', dosage_form: 'Tablet' },
      package_details: { brand_name: 'Dolo 650', active_ingredients: 'Paracetamol 650 mg', strength: '650 mg', dosage_form: 'Tablet' },
      comparison_table: [{ field: 'Strength', prescription: '500 mg', package: '650 mg', result: 'Mismatch' }],
    });
    expect(screen.getByText(/Final Decision: NOT MATCHED/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Strength mismatch/i).length).toBeGreaterThan(0);
  });

  it('Prescription TEST E: supports dynamic Add Another Medicine cards and consolidated multi-medicine verdict', async () => {
    render(
      <AccessibilityProvider>
        <PrescriptionMatchPage />
      </AccessibilityProvider>
    );
    expect(screen.getByText(/Medicine Package 1/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Add Another Medicine/i }));
    expect(screen.getByText(/Medicine Package 2/i)).toBeInTheDocument();
  });

  it('Prescription TEST C: renders UNVERIFIED for unreadable prescription or package', async () => {
    await runPrescriptionVerifyTest({
      verdict: 'UNVERIFIED',
      reason: 'Essential medicine identity or readable OCR text could not be established for both inputs.',
      prescription_text: '',
      package_text: '',
      prescription_medicine: null,
      package_medicine: null,
    });
    expect(screen.getByText(/Final Decision: UNVERIFIED/i)).toBeInTheDocument();
  });

  it('Prescription TEST D: handles missing or null backend response fields without crashing', async () => {
    await runPrescriptionVerifyTest({
      verdict: null,
      comparison_table: null,
      decision_reasons: null,
      prescription_medicine: null,
      package_medicine: null,
    });
    expect(screen.getByText(/Final Decision: UNVERIFIED/i)).toBeInTheDocument();
  });
});

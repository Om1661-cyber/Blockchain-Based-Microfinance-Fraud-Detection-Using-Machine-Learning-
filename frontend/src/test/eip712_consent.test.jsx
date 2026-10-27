import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import ApplicationDetails from '../pages/ApplicationDetails';
import * as apiModule from '../services/api';
import * as AuthContextModule from '../context/AuthContext';

describe('Phase 7: EIP-712 Borrower Consent & Lifecycle Visualizer', () => {
  const mockLoan = {
    id: 42,
    user_id: 10,
    loan_amount: 25000,
    loan_duration_months: 12,
    monthly_income: 20000,
    age: 30,
    employment_type: 'Self-Employed',
    purpose: 'Sewing machine expansion',
    credit_score: 720,
    repayment_history: 'Good',
    existing_loans: 0,
    previous_defaults: 0,
    recent_applications: 0,
    status: 'APPROVED',
    created_at: '2026-10-27T10:00:00Z',
    borrower_consent_signature: null,
  };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(apiModule.loanApi, 'getLoanById').mockResolvedValue(mockLoan);
    vi.spyOn(apiModule.fraudApi, 'getPrediction').mockResolvedValue({
      risk_level: 'LOW',
      fraud_probability: 0.12,
      risk_score: 12.0,
      model_hash: '0x1234567890abcdef',
    });
    vi.spyOn(apiModule.fraudApi, 'getExplanation').mockResolvedValue({
      loan_id: 42,
      contributions: [],
      top_risk_mitigators: [],
    });
    vi.spyOn(apiModule.blockchainApi, 'getStatus').mockResolvedValue({
      status: 'connected',
      network: 'Anvil Local (31337)',
      contract_address: '0x9d4454B023096f34B160D6B654540c56A1F81688',
    });
    vi.spyOn(apiModule.blockchainApi, 'getRecord').mockResolvedValue({
      loan_id: 42,
      transaction_hash: '0xabcdef1234567890abcdef1234567890',
      contract_address: '0x9d4454B023096f34B160D6B654540c56A1F81688',
      application_hash: '0x11112222333344445555666677778888',
      blockchain_network: 'Anvil EVM',
      recorded_at: '2026-10-27T10:01:00Z',
    });
    vi.spyOn(apiModule.blockchainApi, 'getConsentMessage').mockResolvedValue({
      domain: { name: 'MicrofinanceLoanRegistry', version: '2' },
      types: { BorrowerConsent: [{ name: 'loanId', type: 'uint256' }] },
      message: { loanId: 42 },
    });
    vi.spyOn(apiModule.blockchainApi, 'submitConsent').mockResolvedValue({
      status: 'recorded',
    });
  });

  it('renders lifecycle progression stepper and privacy visualizer', async () => {
    vi.spyOn(AuthContextModule, 'useAuth').mockReturnValue({
      user: { id: 10, role: 'BORROWER' },
    });

    render(
      <BrowserRouter>
        <ApplicationDetails />
      </BrowserRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Loan Lifecycle Progression/i)).toBeInTheDocument();
      expect(screen.getByText(/Cryptographic Privacy & Data Architecture/i)).toBeInTheDocument();
      expect(screen.getByText(/EIP-712 Borrower Consent/i)).toBeInTheDocument();
    });

    // Verifies privacy side-by-side architecture
    expect(screen.getByText(/OFF-CHAIN PRIVATE/i)).toBeInTheDocument();
    expect(screen.getByText(/ON-CHAIN PUBLIC/i)).toBeInTheDocument();
  });

  it('signs EIP-712 consent using mocked MetaMask wallet', async () => {
    vi.spyOn(AuthContextModule, 'useAuth').mockReturnValue({
      user: { id: 10, role: 'BORROWER' },
    });

    // Mock window.ethereum
    const mockRequest = vi.fn().mockImplementation(({ method }) => {
      if (method === 'eth_requestAccounts') return Promise.resolve(['0x1234567890123456789012345678901234567890']);
      if (method === 'eth_signTypedData_v4') return Promise.resolve('0xmocked_eip712_signature_bytes_string_999');
      return Promise.resolve(null);
    });
    window.ethereum = { request: mockRequest };

    render(
      <BrowserRouter>
        <ApplicationDetails />
      </BrowserRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Sign Consent with MetaMask/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Sign Consent with MetaMask/i }));

    await waitFor(() => {
      expect(mockRequest).toHaveBeenCalledWith({ method: 'eth_requestAccounts' });
      expect(apiModule.blockchainApi.submitConsent).toHaveBeenCalledWith(
        undefined, // id from useParams
        expect.objectContaining({ signature: '0xmocked_eip712_signature_bytes_string_999' })
      );
    });
  });
});

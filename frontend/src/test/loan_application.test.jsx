import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import ApplyLoan from '../pages/ApplyLoan';
import * as apiModule from '../services/api';

describe('Phase 7: Loan Application (No Self-Reported History)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(apiModule.kycApi, 'getMyKYC').mockResolvedValue({
      id: 1,
      user_id: 10,
      kyc_status: 'VERIFIED',
    });
    vi.spyOn(apiModule.groupApi, 'listGroups').mockResolvedValue([]);
  });

  it('strictly excludes self-reported credit score and default fields from DOM', async () => {
    render(
      <BrowserRouter>
        <ApplyLoan />
      </BrowserRouter>
    );

    await waitFor(() => {
      expect(screen.getByLabelText(/Borrower Age/i)).toBeInTheDocument();
    });

    // Validates legitimate borrower fields are present
    expect(screen.getByLabelText(/Borrower Age/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Employment Category/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Requested Loan Amount/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Monthly Net Income/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Repayment Tenure/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Loan Purpose/i)).toBeInTheDocument();

    // Verifies self-reported bureau and default metrics are NEVER exposed to user
    expect(screen.queryByLabelText(/Credit Score/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/CIBIL/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Repayment History/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Previous Defaults/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Existing Loans/i)).not.toBeInTheDocument();
  });

  it('validates mandatory inputs before submission', async () => {
    render(
      <BrowserRouter>
        <ApplyLoan />
      </BrowserRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Submit Loan Application/i })).toBeInTheDocument();
    });

    // Attempt submission with empty form
    fireEvent.click(screen.getByRole('button', { name: /Submit Loan Application/i }));

    expect(screen.getByText(/Age is required/i)).toBeInTheDocument();
    expect(screen.getByText(/Monthly income is required/i)).toBeInTheDocument();
    expect(screen.getByText(/Loan amount is required/i)).toBeInTheDocument();
  });
});

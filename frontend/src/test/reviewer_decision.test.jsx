import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import ReviewerQueue from '../pages/ReviewerQueue';
import * as apiModule from '../services/api';
import * as AuthContextModule from '../context/AuthContext';

describe('Phase 7: Underwriter Review Queue & Separation of Duties', () => {
  const mockLoans = [
    {
      id: 101,
      user_id: 50,
      loan_amount: 35000,
      loan_duration_months: 12,
      monthly_income: 25000,
      age: 28,
      employment_type: 'Self-Employed',
      purpose: 'Dairy livestock purchase',
      credit_score: 710,
      repayment_history: 'Good',
      existing_loans: 1,
      previous_defaults: 0,
      status: 'MANUAL_REVIEW',
      created_at: '2026-10-27T10:00:00Z',
      kyc_verified_by: 88, // Verified by Officer 88
    },
    {
      id: 102,
      user_id: 51,
      loan_amount: 50000,
      loan_duration_months: 6,
      monthly_income: 18000,
      age: 32,
      employment_type: 'Daily Wage',
      purpose: 'Working Capital',
      credit_score: 650,
      repayment_history: 'Fair',
      existing_loans: 3,
      previous_defaults: 1,
      status: 'FRAUD_REVIEW',
      created_at: '2026-10-27T10:05:00Z',
      kyc_verified_by: 2, // Verified by current user (Officer 2)
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(apiModule.loanApi, 'getLoans').mockResolvedValue(mockLoans);
  });

  it('renders reviewable applications with underwriter controls', async () => {
    vi.spyOn(AuthContextModule, 'useAuth').mockReturnValue({
      user: { id: 2, name: 'Officer Priya', role: 'LOAN_OFFICER' },
    });

    render(
      <BrowserRouter>
        <ReviewerQueue />
      </BrowserRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Loan #101')).toBeInTheDocument();
      expect(screen.getByText('Loan #102')).toBeInTheDocument();
    });

    expect(screen.getByText('₹35,000')).toBeInTheDocument();
    expect(screen.getByText('₹50,000')).toBeInTheDocument();
  });

  it('enforces separation of duties warning when reviewer was KYC verifier', async () => {
    vi.spyOn(AuthContextModule, 'useAuth').mockReturnValue({
      user: { id: 2, name: 'Officer Priya', role: 'LOAN_OFFICER' },
    });

    render(
      <BrowserRouter>
        <ReviewerQueue />
      </BrowserRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Separation of Duties Notice/i)).toBeInTheDocument();
    });
  });

  it('requires mandatory underwriter remarks for decision submission', async () => {
    vi.spyOn(AuthContextModule, 'useAuth').mockReturnValue({
      user: { id: 99, name: 'Independent Officer', role: 'LOAN_OFFICER' },
    });

    render(
      <BrowserRouter>
        <ReviewerQueue />
      </BrowserRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Loan #101')).toBeInTheDocument();
    });

    // Click Approve on Loan #101
    const approveButtons = screen.getAllByRole('button', { name: /Approve Loan/i });
    fireEvent.click(approveButtons[0]);

    // Modal opens
    expect(screen.getByText(/Approve Application #101/i)).toBeInTheDocument();

    // Click confirm without remarks
    fireEvent.click(screen.getByRole('button', { name: /Confirm APPROVED/i }));

    expect(screen.getAllByText(/Underwriter remarks\/notes of at least 5 characters are mandatory/i).length).toBeGreaterThan(0);
  });
});

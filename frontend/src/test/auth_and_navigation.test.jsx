import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import Navbar from '../components/Navbar';
import Login from '../pages/Login';
import * as AuthContextModule from '../context/AuthContext';

describe('Phase 7: Frontend Authentication & Navigation Tests', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders public login form with email and password inputs', () => {
    vi.spyOn(AuthContextModule, 'useAuth').mockReturnValue({
      isAuthenticated: false,
      user: null,
      login: vi.fn(),
      loading: false,
    });

    render(
      <BrowserRouter>
        <Login />
      </BrowserRouter>
    );

    expect(screen.getByLabelText(/Email Address/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Password/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Sign In/i })).toBeInTheDocument();
  });

  it('renders role-aware navigation links for BORROWER', () => {
    vi.spyOn(AuthContextModule, 'useAuth').mockReturnValue({
      isAuthenticated: true,
      user: { id: 1, name: 'Ramesh Verma', role: 'BORROWER' },
      logout: vi.fn(),
      loading: false,
    });

    render(
      <BrowserRouter>
        <Navbar />
      </BrowserRouter>
    );

    expect(screen.getByText('Apply Loan')).toBeInTheDocument();
    expect(screen.getByText('My Applications')).toBeInTheDocument();
    expect(screen.getByText('KYC Profile')).toBeInTheDocument();
    expect(screen.getByText('Privacy Center')).toBeInTheDocument();
    expect(screen.queryByText('Review Queue')).not.toBeInTheDocument();
  });

  it('renders role-aware navigation links for LOAN_OFFICER', () => {
    vi.spyOn(AuthContextModule, 'useAuth').mockReturnValue({
      isAuthenticated: true,
      user: { id: 2, name: 'Officer Priya', role: 'LOAN_OFFICER' },
      logout: vi.fn(),
      loading: false,
    });

    render(
      <BrowserRouter>
        <Navbar />
      </BrowserRouter>
    );

    expect(screen.getByText('Review Queue')).toBeInTheDocument();
    expect(screen.getByText('KYC Verification')).toBeInTheDocument();
    expect(screen.getByText('Applications')).toBeInTheDocument();
    expect(screen.queryByText('Apply Loan')).not.toBeInTheDocument();
  });

  it('renders audit trail link for AUDITOR and REGULATOR', () => {
    vi.spyOn(AuthContextModule, 'useAuth').mockReturnValue({
      isAuthenticated: true,
      user: { id: 3, name: 'Auditor Mehra', role: 'AUDITOR' },
      logout: vi.fn(),
      loading: false,
    });

    render(
      <BrowserRouter>
        <Navbar />
      </BrowserRouter>
    );

    expect(screen.getByText('Audit Trail')).toBeInTheDocument();
    expect(screen.getByText('Applications')).toBeInTheDocument();
    expect(screen.queryByText('Apply Loan')).not.toBeInTheDocument();
  });
});

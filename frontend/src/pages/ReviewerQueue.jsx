import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { loanApi, adminApi, fraudApi, blockchainApi, kycApi } from '../services/api';
import { useAuth } from '../context/AuthContext';
import {
  Inbox,
  AlertTriangle,
  CheckCircle,
  XCircle,
  ShieldAlert,
  ArrowRight,
  TrendingUp,
  FileText,
  UserCheck,
  AlertCircle,
  Search,
  RefreshCw,
  ExternalLink
} from 'lucide-react';

const ReviewerQueue = () => {
  const { user } = useAuth();
  const [loans, setLoans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedLoan, setSelectedLoan] = useState(null);
  const [actionDecision, setActionDecision] = useState('APPROVED');
  const [actionNotes, setActionNotes] = useState('');
  const [overrideActiveLoans, setOverrideActiveLoans] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [kycMap, setKycMap] = useState({});

  const fetchQueue = async () => {
    setLoading(true);
    setError('');
    try {
      const allLoans = await loanApi.getLoans();
      // Filter loans requiring underwriting review
      const reviewable = (allLoans || []).filter((l) =>
        ['MANUAL_REVIEW', 'FRAUD_REVIEW', 'PENDING'].includes(l.status)
      );
      setLoans(reviewable);

      // If reviewable loans exist, fetch borrower KYC info to verify separation of duties
      const kMap = {};
      for (const l of reviewable) {
        if (!kMap[l.user_id]) {
          try {
            // Note: in a production dashboard, user_id KYC verifier is enriched in the API
            kMap[l.user_id] = l.borrower_kyc_verified_by || null;
          } catch (e) {}
        }
      }
      setKycMap(kMap);
    } catch (err) {
      setError('Failed to load review queue.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchQueue();
  }, []);

  const openDecisionModal = (loan, decision) => {
    setSelectedLoan(loan);
    setActionDecision(decision);
    setActionNotes('');
    setOverrideActiveLoans(false);
    setError('');
    setModalOpen(true);
  };

  const handleDecisionSubmit = async (e) => {
    e.preventDefault();
    if (!selectedLoan) return;

    if (!actionNotes.trim() || actionNotes.trim().length < 5) {
      setError('Underwriter remarks/notes of at least 5 characters are mandatory for all decisions.');
      return;
    }

    let notesPayload = actionNotes.trim();
    if (overrideActiveLoans && !notesPayload.toLowerCase().includes('override')) {
      notesPayload += ' [EXPLICIT OVERRIDE: Cross-institution active loan limit exception approved by underwriter]';
    }

    setActionLoading(true);
    setError('');
    try {
      await adminApi.updateLoanDecision(selectedLoan.id, {
        decision: actionDecision,
        notes: notesPayload,
      });
      setSuccess(`Loan #${selectedLoan.id} decision (${actionDecision}) recorded successfully.`);
      setModalOpen(false);
      fetchQueue();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to submit decision.');
    } finally {
      setActionLoading(false);
    }
  };

  return (
    <div className="container" style={{ padding: '2.5rem 1.25rem', maxWidth: '1100px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '2rem' }}>
        <div>
          <h1 style={{ fontSize: '1.75rem', marginBottom: '0.35rem' }}>
            Underwriter Review & Fraud Queue
          </h1>
          <p style={{ color: 'var(--color-text-muted)', fontSize: '0.925rem' }}>
            Manage pending microfinance applications, evaluate ML fraud predictions, inspect cross-institution records, and record underwriting decisions.
          </p>
        </div>
        <button onClick={fetchQueue} className="btn btn-secondary btn-sm" disabled={loading}>
          <RefreshCw size={15} style={{ marginRight: '6px' }} />
          Refresh Queue
        </button>
      </div>

      {error && (
        <div className="alert alert-danger" style={{ marginBottom: '1.5rem' }}>
          <AlertCircle size={20} />
          <div>{error}</div>
        </div>
      )}

      {success && (
        <div className="alert alert-success" style={{ marginBottom: '1.5rem' }}>
          <CheckCircle size={20} />
          <div>{success}</div>
        </div>
      )}

      {loading ? (
        <div style={{ display: 'flex', justifyContent: 'center', padding: '4rem 0' }}>
          <div className="spinner spinner-primary"></div>
        </div>
      ) : loans.length === 0 ? (
        <div className="card" style={{ textAlign: 'center', padding: '3.5rem 1.5rem' }}>
          <Inbox size={48} color="#94a3b8" style={{ marginBottom: '1rem', margin: '0 auto 1rem auto' }} />
          <h3 style={{ fontSize: '1.25rem', marginBottom: '0.5rem' }}>Review Queue is Clear</h3>
          <p style={{ color: '#64748b', maxWidth: '480px', margin: '0 auto' }}>
            There are currently no loan applications flagged for manual underwriter review or fraud scrutiny.
          </p>
        </div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '1.25rem' }}>
          {loans.map((loan) => {
            const isSeparationRisk = loan.kyc_verified_by === user?.id;

            return (
              <div key={loan.id} className="card" style={{ borderLeft: loan.status === 'FRAUD_REVIEW' ? '4px solid #ef4444' : '4px solid #f59e0b' }}>
                <div className="card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                    <span style={{ fontWeight: 700, fontSize: '1.1rem' }}>Loan #{loan.id}</span>
                    <span className={`badge ${loan.status === 'FRAUD_REVIEW' ? 'badge-danger' : 'badge-warning'}`}>
                      {loan.status}
                    </span>
                    <span style={{ fontSize: '0.825rem', color: '#64748b' }}>
                      Applied {new Date(loan.created_at).toLocaleDateString()}
                    </span>
                  </div>

                  <div style={{ display: 'flex', gap: '0.5rem' }}>
                    <Link to={`/applications/${loan.id}`} className="btn btn-sm btn-secondary">
                      Full Details <ArrowRight size={14} style={{ marginLeft: '4px' }} />
                    </Link>
                  </div>
                </div>

                <div style={{ padding: '1.25rem' }}>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '1rem', marginBottom: '1rem' }}>
                    <div>
                      <span style={{ fontSize: '0.75rem', color: '#64748b', textTransform: 'uppercase', fontWeight: 600 }}>Loan Request</span>
                      <div style={{ fontSize: '1.2rem', fontWeight: 700, color: '#0f172a' }}>
                        ₹{parseFloat(loan.loan_amount).toLocaleString('en-IN')}
                      </div>
                      <div style={{ fontSize: '0.8rem', color: '#64748b' }}>
                        Tenure: {loan.loan_duration_months} Months
                      </div>
                    </div>

                    <div>
                      <span style={{ fontSize: '0.75rem', color: '#64748b', textTransform: 'uppercase', fontWeight: 600 }}>Borrower Info</span>
                      <div style={{ fontSize: '0.95rem', fontWeight: 600 }}>
                        User #{loan.user_id} &bull; {loan.age} yrs
                      </div>
                      <div style={{ fontSize: '0.8rem', color: '#64748b' }}>
                        ₹{parseFloat(loan.monthly_income).toLocaleString('en-IN')}/mo &bull; {loan.employment_type}
                      </div>
                    </div>

                    <div>
                      <span style={{ fontSize: '0.75rem', color: '#64748b', textTransform: 'uppercase', fontWeight: 600 }}>Derived Bureau Credit</span>
                      <div style={{ fontSize: '0.95rem', fontWeight: 600 }}>
                        Score: {loan.credit_score} &bull; {loan.repayment_history}
                      </div>
                      <div style={{ fontSize: '0.8rem', color: '#64748b' }}>
                        Defaults: {loan.previous_defaults} &bull; Active Loans: {loan.existing_loans}
                      </div>
                    </div>

                    <div>
                      <span style={{ fontSize: '0.75rem', color: '#64748b', textTransform: 'uppercase', fontWeight: 600 }}>Purpose</span>
                      <div style={{ fontSize: '0.95rem', fontWeight: 500, color: '#334155' }}>
                        {loan.purpose}
                      </div>
                      {loan.group_id && (
                        <span className="badge badge-secondary" style={{ marginTop: '4px' }}>
                          Group #{loan.group_id}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Separation of Duties Notice */}
                  {isSeparationRisk && (
                    <div style={{ backgroundColor: '#fffbeb', border: '1px solid #fde68a', borderRadius: '6px', padding: '0.75rem 1rem', marginBottom: '1rem', display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                      <AlertTriangle size={18} color="#d97706" style={{ flexShrink: 0 }} />
                      <span style={{ fontSize: '0.825rem', color: '#92400e' }}>
                        <strong>Separation of Duties Notice:</strong> You verified this borrower's KYC credentials. Under JanSeva compliance policies, you cannot decide on their credit approval. An independent officer must review this application.
                      </span>
                    </div>
                  )}

                  {/* Underwriter Decision Action Bar */}
                  <div style={{ display: 'flex', gap: '0.75rem', borderTop: '1px solid #f1f5f9', paddingTop: '1rem', justifyContent: 'flex-end' }}>
                    <button
                      onClick={() => openDecisionModal(loan, 'REJECTED')}
                      className="btn btn-sm btn-danger"
                      disabled={isSeparationRisk}
                    >
                      <XCircle size={15} style={{ marginRight: '5px' }} />
                      Reject Loan
                    </button>
                    <button
                      onClick={() => openDecisionModal(loan, 'APPROVED')}
                      className="btn btn-sm btn-success"
                      disabled={isSeparationRisk}
                    >
                      <CheckCircle size={15} style={{ marginRight: '5px' }} />
                      Approve Loan
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Decision Modal */}
      {modalOpen && selectedLoan && (
        <div style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(0,0,0,0.5)', display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 1000 }}>
          <div className="card" style={{ width: '100%', maxWidth: '520px', margin: '1rem' }}>
            <div className="card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h3 style={{ fontSize: '1.15rem' }}>
                {actionDecision === 'APPROVED' ? 'Approve Application' : 'Reject Application'} #{selectedLoan.id}
              </h3>
              <button onClick={() => setModalOpen(false)} style={{ background: 'none', border: 'none', cursor: 'pointer', fontSize: '1.25rem' }}>
                &times;
              </button>
            </div>

            <form onSubmit={handleDecisionSubmit} noValidate style={{ padding: '1.5rem' }}>
              {error && (
                <div className="alert alert-danger" style={{ marginBottom: '1rem', display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                  <AlertCircle size={18} style={{ flexShrink: 0 }} />
                  <div>{error}</div>
                </div>
              )}

              <div style={{ marginBottom: '1.25rem' }}>
                <label className="form-label" htmlFor="actionNotes">
                  Underwriter Remarks & Justification *
                </label>
                <textarea
                  id="actionNotes"
                  className="form-control"
                  rows={4}
                  placeholder={
                    actionDecision === 'APPROVED'
                      ? 'Specify underwriting rationale, repayment capability analysis, or verified collateral.'
                      : 'State explicit grounds for credit rejection as required by lending transparency guidelines.'
                  }
                  value={actionNotes}
                  onChange={(e) => setActionNotes(e.target.value)}
                  required
                />
              </div>

              {actionDecision === 'APPROVED' && (
                <div style={{ marginBottom: '1.25rem' }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer', fontSize: '0.875rem' }}>
                    <input
                      type="checkbox"
                      checked={overrideActiveLoans}
                      onChange={(e) => setOverrideActiveLoans(e.target.checked)}
                    />
                    <span>Grant explicit cross-institution active loan exception (override limit 2)</span>
                  </label>
                </div>
              )}

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.75rem' }}>
                <button type="button" onClick={() => setModalOpen(false)} className="btn btn-secondary btn-sm" disabled={actionLoading}>
                  Cancel
                </button>
                <button
                  type="submit"
                  className={`btn btn-sm ${actionDecision === 'APPROVED' ? 'btn-success' : 'btn-danger'}`}
                  disabled={actionLoading}
                >
                  {actionLoading ? 'Recording...' : `Confirm ${actionDecision}`}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default ReviewerQueue;

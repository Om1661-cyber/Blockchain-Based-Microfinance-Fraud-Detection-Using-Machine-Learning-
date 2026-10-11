import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { loanApi } from '../services/api';
import { 
  FileText, 
  FilePlus, 
  AlertTriangle, 
  Info, 
  ArrowRight,
  Clock, 
  CheckCircle2, 
  AlertCircle 
} from 'lucide-react';

const Applications = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';

  const [applications, setApplications] = useState([]);
  const [loading, setLoading] = useState(true);
  const [isScaffolded, setIsScaffolded] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const fetchApplications = async () => {
      try {
        setLoading(true);
        const data = await loanApi.getLoans();
        if (Array.isArray(data)) {
          setApplications(data);
        } else if (data && data.message) {
          setIsScaffolded(true);
          setApplications([]);
        }
      } catch (err) {
        setError('Unable to retrieve loan applications. Please check your connection and try again.');
      } finally {
        setLoading(false);
      }
    };

    fetchApplications();
  }, []);

  const getStatusBadge = (status) => {
    switch (status) {
      case 'APPROVED':
        return <span className="badge badge-approved">Approved</span>;
      case 'MANUAL_REVIEW':
        return <span className="badge badge-manual-review">Manual Review</span>;
      case 'FRAUD_REVIEW':
        return <span className="badge badge-fraud-review">Fraud Review</span>;
      case 'REJECTED':
        return <span className="badge badge-rejected">Rejected</span>;
      case 'PENDING':
      default:
        return <span className="badge badge-pending">Pending Review</span>;
    }
  };

  const getRiskBadge = (prediction) => {
    if (!prediction || !prediction.risk_level) {
      return <span style={{ color: 'var(--color-text-subtle)', fontSize: '0.825rem' }}>Pending Evaluation</span>;
    }

    const level = prediction.risk_level;
    if (level === 'LOW') {
      return <span className="badge badge-low-risk">Low Risk ({prediction.risk_score}/100)</span>;
    } else if (level === 'MEDIUM') {
      return <span className="badge badge-medium-risk">Medium Risk ({prediction.risk_score}/100)</span>;
    } else {
      return <span className="badge badge-high-risk">High Risk ({prediction.risk_score}/100)</span>;
    }
  };

  return (
    <div className="container" style={{ padding: '2.5rem 1.25rem' }}>
      {/* Header */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '1rem',
          marginBottom: '2rem',
        }}
      >
        <div>
          <h1 style={{ fontSize: '1.75rem', marginBottom: '0.25rem' }}>
            {isAdmin ? 'Platform Loan Applications' : 'My Loan Applications'}
          </h1>
          <p style={{ color: 'var(--color-text-muted)', fontSize: '0.925rem' }}>
            {isAdmin 
              ? 'Review all borrower loan submissions, ML fraud risk assessments, and blockchain audit status across the platform.'
              : 'Track your microfinance loan submissions and review evaluations.'}
          </p>
        </div>

        {!isAdmin && (
          <Link to="/apply-loan" className="btn btn-primary">
            <FilePlus size={18} />
            <span>Apply for New Loan</span>
          </Link>
        )}
      </div>

      {/* Backend Scaffolding Alert */}
      {isScaffolded && (
        <div className="alert alert-info" role="status">
          <Info size={20} style={{ flexShrink: 0, marginTop: '2px' }} />
          <div>
            <strong>Phase 7 Service Notice:</strong> The backend Loan Management API (<code>GET /api/loans/</code>) is currently initialized with scaffolding. In Phase 7, the PostgreSQL persistence layer will return your active and historical loan records here.
          </div>
        </div>
      )}

      {error && (
        <div className="alert alert-danger" role="alert">
          <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
          <div>{error}</div>
        </div>
      )}

      {/* Main Table Card */}
      <div className="card">
        {loading ? (
          <div style={{ textAlign: 'center', padding: '3.5rem' }}>
            <div className="spinner spinner-primary"></div>
            <p style={{ color: 'var(--color-text-muted)', marginTop: '1rem', fontSize: '0.9rem' }}>
              Fetching application records...
            </p>
          </div>
        ) : applications.length === 0 ? (
          <div className="empty-state">
            <div className="empty-icon">
              <FileText size={48} />
            </div>
            <h3 style={{ fontSize: '1.25rem', marginBottom: '0.5rem', color: 'var(--color-text-main)' }}>
              {isAdmin ? 'No Loan Applications on File' : 'No Applications on File'}
            </h3>
            <p style={{ maxWidth: '420px', margin: '0 auto 1.5rem', fontSize: '0.9rem' }}>
              {isAdmin
                ? 'There are currently no loan applications submitted on the platform.'
                : 'You have not submitted any microfinance loan applications yet. Ready to get started?'}
            </p>
            {!isAdmin && (
              <Link to="/apply-loan" className="btn btn-primary">
                <FilePlus size={18} />
                <span>Submit Loan Application</span>
              </Link>
            )}
          </div>
        ) : (
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Application ID</th>
                  <th>Amount (INR)</th>
                  <th>Tenure</th>
                  <th>Submission Date</th>
                  <th>Application Status</th>
                  <th>Risk Evaluation</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {applications.map((app) => (
                  <tr key={app.id}>
                    <td style={{ fontWeight: 600 }}>#{app.id}</td>
                    <td style={{ fontWeight: 600 }}>
                      ₹{Number(app.loan_amount).toLocaleString('en-IN')}
                    </td>
                    <td>{app.loan_duration_months} Months</td>
                    <td>
                      {app.created_at
                        ? new Date(app.created_at).toLocaleDateString('en-IN', {
                            year: 'numeric',
                            month: 'short',
                            day: 'numeric',
                          })
                        : '—'}
                    </td>
                    <td>{getStatusBadge(app.status)}</td>
                    <td>{getRiskBadge(app.fraud_prediction)}</td>
                    <td>
                      <Link
                        to={`/applications/${app.id}`}
                        className="btn btn-secondary btn-sm"
                        style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}
                      >
                        <span>View Details</span>
                        <ArrowRight size={14} />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};

export default Applications;

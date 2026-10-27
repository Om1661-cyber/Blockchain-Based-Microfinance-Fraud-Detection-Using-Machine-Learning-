import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { loanApi, blockchainApi, adminApi } from '../services/api';
import { 
  FilePlus, 
  FileText, 
  Clock, 
  CheckCircle2, 
  AlertTriangle, 
  ArrowRight,
  Info,
  IndianRupee,
  ShieldAlert,
  ShieldCheck,
  Blocks,
  Cpu
} from 'lucide-react';

const Dashboard = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';

  const [applications, setApplications] = useState([]);
  const [metrics, setMetrics] = useState(null);
  const [blockchainStatus, setBlockchainStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [isScaffolded, setIsScaffolded] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const fetchData = async () => {
      try {
        setLoading(true);
        const data = await loanApi.getLoans();
        if (Array.isArray(data)) {
          setApplications(data);
        } else if (data && data.message) {
          setIsScaffolded(true);
          setApplications([]);
        }

        if (isAdmin) {
          try {
            const metricsData = await adminApi.getMetrics();
            if (metricsData && metricsData.total_applications !== undefined) {
              setMetrics(metricsData);
            }
          } catch (mErr) {
            // Metrics fallback
          }

          try {
            const bcStatus = await blockchainApi.getStatus();
            setBlockchainStatus(bcStatus);
          } catch (bErr) {
            // Blockchain offline or unreachable
          }
        }
      } catch (err) {
        setError('Unable to load application records. Please try again later.');
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, [isAdmin]);

  // Common helpers
  const getRiskBadge = (prediction) => {
    if (!prediction || !prediction.risk_level) {
      return <span style={{ color: 'var(--color-text-subtle)', fontSize: '0.825rem' }}>Pending</span>;
    }
    const level = prediction.risk_level;
    if (level === 'LOW') {
      return <span className="badge badge-low-risk">Low ({prediction.risk_score})</span>;
    } else if (level === 'MEDIUM') {
      return <span className="badge badge-medium-risk">Medium ({prediction.risk_score})</span>;
    } else {
      return <span className="badge badge-high-risk">High ({prediction.risk_score})</span>;
    }
  };

  // =========================================================================
  // ADMIN DASHBOARD
  // =========================================================================
  if (isAdmin) {
    const totalCount = metrics?.total_applications ?? applications.length;
    const pendingCount = metrics?.pending_applications ?? applications.filter((app) => app.status === 'PENDING').length;
    const reviewCount = metrics 
      ? (metrics.manual_review_applications + metrics.fraud_review_applications)
      : applications.filter((app) => app.status === 'MANUAL_REVIEW' || app.status === 'FRAUD_REVIEW').length;
    const highRiskCount = metrics?.high_risk_count ?? applications.filter(
      (app) => app.fraud_prediction?.risk_level === 'HIGH' || app.status === 'FRAUD_REVIEW'
    ).length;
    const highRiskApplications = applications.filter(
      (app) => app.fraud_prediction?.risk_level === 'HIGH' || app.status === 'FRAUD_REVIEW'
    );
    const anchoredCount = metrics?.blockchain_anchored_count ?? applications.filter(
      (app) => app.blockchain_transaction !== null && app.blockchain_transaction !== undefined
    ).length;

    return (
      <div className="container" style={{ padding: '2.5rem 1.25rem' }}>
        {/* Admin Welcome Banner */}
        <div
          style={{
            backgroundColor: '#ffffff',
            border: '1px solid var(--color-border)',
            borderRadius: 'var(--radius-lg)',
            padding: '2rem',
            marginBottom: '2rem',
            boxShadow: 'var(--shadow-sm)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '1.5rem',
          }}
        >
          <div>
            <span
              style={{
                display: 'inline-block',
                padding: '0.25rem 0.65rem',
                backgroundColor: '#fef3c7',
                color: '#92400e',
                borderRadius: 'var(--radius-full)',
                fontSize: '0.75rem',
                fontWeight: 700,
                textTransform: 'uppercase',
                letterSpacing: '0.04em',
                marginBottom: '0.5rem',
              }}
            >
              System Administration
            </span>
            <h1 style={{ fontSize: '1.75rem', marginBottom: '0.25rem' }}>
              Welcome back, {user?.name || 'Administrator'}
            </h1>
            <p style={{ color: 'var(--color-text-muted)', fontSize: '0.925rem' }}>
              Staff Account: <strong>{user?.email}</strong> &bull; Role: <strong>ADMIN</strong> &bull; Admin ID: #{user?.id || '1'}
            </p>
          </div>

          <div>
            <Link to="/applications" className="btn btn-primary btn-lg">
              <FileText size={18} />
              <span>Review Applications</span>
            </Link>
          </div>
        </div>

        {error && (
          <div className="alert alert-danger" role="alert">
            <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
            <div>{error}</div>
          </div>
        )}

        {/* Platform Metrics Cards */}
        <div className="stats-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', marginBottom: '2rem' }}>
          <div className="stat-card">
            <div className="stat-icon-wrapper stat-icon-blue">
              <FileText size={24} />
            </div>
            <div>
              <div className="stat-value">{loading ? '—' : totalCount}</div>
              <div className="stat-label">Platform Applications</div>
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-icon-wrapper" style={{ backgroundColor: 'var(--color-risk-high-bg)', color: 'var(--color-risk-high)' }}>
              <ShieldAlert size={24} />
            </div>
            <div>
              <div className="stat-value">{loading ? '—' : highRiskCount}</div>
              <div className="stat-label">High-Risk Fraud Alerts</div>
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-icon-wrapper stat-icon-amber">
              <Clock size={24} />
            </div>
            <div>
              <div className="stat-value">{loading ? '—' : (pendingCount + reviewCount)}</div>
              <div className="stat-label">Pending / In Review</div>
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-icon-wrapper stat-icon-green">
              <Blocks size={24} />
            </div>
            <div>
              <div className="stat-value">{loading ? '—' : anchoredCount}</div>
              <div className="stat-label">Blockchain Anchored</div>
            </div>
          </div>
        </div>

        {/* Blockchain Node Status Banner */}
        <div className="card" style={{ marginBottom: '2rem', padding: '1.25rem 1.5rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '1rem' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem' }}>
              <div
                style={{
                  width: '40px',
                  height: '40px',
                  borderRadius: '10px',
                  backgroundColor: blockchainStatus?.status === 'online' ? '#ecfdf5' : '#fef2f2',
                  color: blockchainStatus?.status === 'online' ? '#059669' : '#dc2626',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <Blocks size={22} />
              </div>
              <div>
                <div style={{ fontWeight: 600, fontSize: '0.95rem' }}>
                  Blockchain Ledger Status: {blockchainStatus?.status === 'online' ? (
                    <span style={{ color: '#059669' }}>Online (Connected)</span>
                  ) : (
                    <span style={{ color: '#dc2626' }}>Offline</span>
                  )}
                </div>
                <div style={{ fontSize: '0.8rem', color: 'var(--color-text-muted)' }}>
                  Network: {blockchainStatus?.network || 'Anvil Local EVM (Chain ID 31337)'} &bull; RPC: {blockchainStatus?.rpc_url || 'http://127.0.0.1:8545'}
                </div>
              </div>
            </div>

            <div style={{ fontSize: '0.8rem', textAlign: 'right' }}>
              <div style={{ color: 'var(--color-text-muted)' }}>Smart Contract Address:</div>
              <div style={{ fontFamily: 'monospace', fontWeight: 600, color: 'var(--color-primary)' }}>
                {blockchainStatus?.contract_address || '0x5FbDB2315678afecb367f032d93F642f64180aa3'}
              </div>
            </div>
          </div>
        </div>

        {/* Admin Sections: High-Risk Queue & Platform Applications */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: '2rem' }}>
          {/* High-Risk / Fraud Alerts Queue */}
          <div className="card">
            <div className="card-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <ShieldAlert size={18} color="#dc2626" />
                <h3 style={{ fontSize: '1.15rem' }}>High-Risk Review Queue</h3>
              </div>
              <span className="badge badge-high-risk">{highRiskApplications.length} Flagged</span>
            </div>

            {loading ? (
              <div style={{ textAlign: 'center', padding: '2rem' }}>
                <div className="spinner spinner-primary"></div>
              </div>
            ) : highRiskApplications.length === 0 ? (
              <div className="empty-state" style={{ padding: '2rem 1rem' }}>
                <ShieldCheck size={36} color="#059669" style={{ margin: '0 auto 0.5rem' }} />
                <p style={{ fontSize: '0.9rem', color: 'var(--color-text-muted)' }}>
                  No high-risk fraud alerts currently flagged across platform applications.
                </p>
              </div>
            ) : (
              <div className="table-responsive">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>App ID</th>
                      <th>Borrower</th>
                      <th>Amount</th>
                      <th>Risk Evaluation</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {highRiskApplications.slice(0, 5).map((app) => (
                      <tr key={app.id}>
                        <td style={{ fontWeight: 600 }}>#{app.id}</td>
                        <td>Borrower #{app.user_id}</td>
                        <td>₹{Number(app.loan_amount).toLocaleString('en-IN')}</td>
                        <td>{getRiskBadge(app.fraud_prediction)}</td>
                        <td>
                          <Link to={`/applications/${app.id}`} className="btn btn-secondary btn-sm">
                            Review
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Recent Platform Submissions */}
          <div className="card">
            <div className="card-header">
              <h3 style={{ fontSize: '1.15rem' }}>Recent Platform Submissions</h3>
              <Link to="/applications" style={{ fontSize: '0.85rem', fontWeight: 500 }}>
                View All
              </Link>
            </div>

            {loading ? (
              <div style={{ textAlign: 'center', padding: '2rem' }}>
                <div className="spinner spinner-primary"></div>
              </div>
            ) : applications.length === 0 ? (
              <div className="empty-state" style={{ padding: '2rem 1rem' }}>
                <p style={{ fontSize: '0.9rem', color: 'var(--color-text-muted)' }}>
                  No loan applications have been submitted on the platform yet.
                </p>
              </div>
            ) : (
              <div className="table-responsive">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>App ID</th>
                      <th>Borrower</th>
                      <th>Amount</th>
                      <th>Status</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {applications.slice(0, 5).map((app) => (
                      <tr key={app.id}>
                        <td>
                          <Link to={`/applications/${app.id}`} style={{ fontWeight: 600 }}>
                            #{app.id}
                          </Link>
                        </td>
                        <td>Borrower #{app.user_id}</td>
                        <td>₹{Number(app.loan_amount).toLocaleString('en-IN')}</td>
                        <td>
                          <span className={`badge badge-${app.status?.toLowerCase() || 'pending'}`}>
                            {app.status || 'PENDING'}
                          </span>
                        </td>
                        <td>
                          <Link to={`/applications/${app.id}`} className="btn btn-secondary btn-sm">
                            Audit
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
      </div>
    );
  }

  // =========================================================================
  // BORROWER DASHBOARD (Existing behavior unchanged)
  // =========================================================================
  const totalCount = applications.length;
  const pendingCount = applications.filter((app) => app.status === 'PENDING').length;
  const reviewCount = applications.filter(
    (app) => app.status === 'MANUAL_REVIEW' || app.status === 'FRAUD_REVIEW'
  ).length;

  return (
    <div className="container" style={{ padding: '2.5rem 1.25rem' }}>
      {/* Welcome Banner */}
      <div
        style={{
          backgroundColor: '#ffffff',
          border: '1px solid var(--color-border)',
          borderRadius: 'var(--radius-lg)',
          padding: '2rem',
          marginBottom: '2rem',
          boxShadow: 'var(--shadow-sm)',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '1.5rem',
        }}
      >
        <div>
          <span
            style={{
              display: 'inline-block',
              padding: '0.25rem 0.65rem',
              backgroundColor: 'var(--color-primary-light)',
              color: 'var(--color-primary)',
              borderRadius: 'var(--radius-full)',
              fontSize: '0.75rem',
              fontWeight: 700,
              textTransform: 'uppercase',
              letterSpacing: '0.04em',
              marginBottom: '0.5rem',
            }}
          >
            Borrower Portal
          </span>
          <h1 style={{ fontSize: '1.75rem', marginBottom: '0.25rem' }}>
            Welcome back, {user?.name || 'Borrower'}
          </h1>
          <p style={{ color: 'var(--color-text-muted)', fontSize: '0.925rem' }}>
            Registered Account: <strong>{user?.email}</strong> &bull; Borrower ID: #{user?.id || '—'}
          </p>
        </div>

        <div>
          <Link to="/apply-loan" className="btn btn-primary btn-lg">
            <FilePlus size={18} />
            <span>Apply for New Loan</span>
          </Link>
        </div>
      </div>

      {/* Notice if Backend is Scaffolded */}
      {isScaffolded && (
        <div className="alert alert-info" role="status">
          <Info size={20} style={{ flexShrink: 0, marginTop: '2px' }} />
          <div>
            <strong>Phase 7 Backend Integration Notice:</strong> The backend Loan Management and ML Evaluation service is currently scheduled for implementation in Phase 7. The borrower UI below is fully wired to live API contracts.
          </div>
        </div>
      )}

      {error && (
        <div className="alert alert-danger" role="alert">
          <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
          <div>{error}</div>
        </div>
      )}

      {/* Summary Cards */}
      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-icon-wrapper stat-icon-blue">
            <FileText size={24} />
          </div>
          <div>
            <div className="stat-value">{loading ? '—' : totalCount}</div>
            <div className="stat-label">Total Applications</div>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon-wrapper stat-icon-amber">
            <Clock size={24} />
          </div>
          <div>
            <div className="stat-value">{loading ? '—' : pendingCount}</div>
            <div className="stat-label">Pending Evaluation</div>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon-wrapper stat-icon-green">
            <CheckCircle2 size={24} />
          </div>
          <div>
            <div className="stat-value">{loading ? '—' : reviewCount}</div>
            <div className="stat-label">Under Verification</div>
          </div>
        </div>
      </div>

      {/* Quick Actions & Recent Applications Grid */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '2rem' }}>
        {/* Quick Action Cards */}
        <div className="card">
          <div className="card-header">
            <h3 style={{ fontSize: '1.15rem' }}>Borrower Services</h3>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <Link
              to="/apply-loan"
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '1rem',
                border: '1px solid var(--color-border)',
                borderRadius: 'var(--radius-md)',
                transition: 'all 0.15s ease',
              }}
              onMouseEnter={(e) => (e.currentTarget.style.backgroundColor = 'var(--color-bg-muted)')}
              onMouseLeave={(e) => (e.currentTarget.style.backgroundColor = 'transparent')}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem' }}>
                <div
                  style={{
                    width: '40px',
                    height: '40px',
                    borderRadius: '8px',
                    backgroundColor: 'var(--color-primary-light)',
                    color: 'var(--color-primary)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  <IndianRupee size={20} />
                </div>
                <div>
                  <div style={{ fontWeight: 600, color: 'var(--color-text-main)' }}>
                    Submit Loan Request
                  </div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--color-text-muted)' }}>
                    Instant financial evaluation with risk analysis
                  </div>
                </div>
              </div>
              <ArrowRight size={18} color="#64748b" />
            </Link>

            <Link
              to="/applications"
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '1rem',
                border: '1px solid var(--color-border)',
                borderRadius: 'var(--radius-md)',
                transition: 'all 0.15s ease',
              }}
              onMouseEnter={(e) => (e.currentTarget.style.backgroundColor = 'var(--color-bg-muted)')}
              onMouseLeave={(e) => (e.currentTarget.style.backgroundColor = 'transparent')}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem' }}>
                <div
                  style={{
                    width: '40px',
                    height: '40px',
                    borderRadius: '8px',
                    backgroundColor: '#ecfdf5',
                    color: '#059669',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  <FileText size={20} />
                </div>
                <div>
                  <div style={{ fontWeight: 600, color: 'var(--color-text-main)' }}>
                    Application Records
                  </div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--color-text-muted)' }}>
                    Review submitted loans and evaluation outcomes
                  </div>
                </div>
              </div>
              <ArrowRight size={18} color="#64748b" />
            </Link>
          </div>
        </div>

        {/* Recent Applications Preview */}
        <div className="card">
          <div className="card-header">
            <h3 style={{ fontSize: '1.15rem' }}>Recent Applications</h3>
            <Link to="/applications" style={{ fontSize: '0.85rem', fontWeight: 500 }}>
              View All
            </Link>
          </div>

          {loading ? (
            <div style={{ textAlign: 'center', padding: '2rem' }}>
              <div className="spinner spinner-primary"></div>
            </div>
          ) : applications.length === 0 ? (
            <div className="empty-state" style={{ padding: '2rem 1rem' }}>
              <p style={{ fontSize: '0.9rem', marginBottom: '1rem' }}>
                You have not submitted any loan applications yet.
              </p>
              <Link to="/apply-loan" className="btn btn-outline btn-sm">
                Apply for your first loan
              </Link>
            </div>
          ) : (
            <div className="table-responsive">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Loan ID</th>
                    <th>Amount</th>
                    <th>Date</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {applications.slice(0, 4).map((app) => (
                    <tr key={app.id}>
                      <td>
                        <Link to={`/applications/${app.id}`} style={{ fontWeight: 600 }}>
                          #{app.id}
                        </Link>
                      </td>
                      <td>₹{Number(app.loan_amount).toLocaleString('en-IN')}</td>
                      <td>{new Date(app.created_at).toLocaleDateString('en-IN')}</td>
                      <td>
                        <span className={`badge badge-${app.status?.toLowerCase() || 'pending'}`}>
                          {app.status || 'PENDING'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default Dashboard;

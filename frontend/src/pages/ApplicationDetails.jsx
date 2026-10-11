import React, { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { loanApi, fraudApi, blockchainApi } from '../services/api';
import { 
  ArrowLeft, 
  IndianRupee, 
  Calendar, 
  Clock, 
  ShieldCheck, 
  ShieldAlert, 
  Shield, 
  Cpu, 
  Blocks, 
  AlertTriangle, 
  CheckCircle2,
  Info,
  User,
  CreditCard,
  Briefcase,
  ExternalLink,
  RefreshCw
} from 'lucide-react';

const ApplicationDetails = () => {
  const { id } = useParams();
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';

  const [loan, setLoan] = useState(null);
  const [prediction, setPrediction] = useState(null);
  const [loading, setLoading] = useState(true);
  const [isScaffolded, setIsScaffolded] = useState(false);
  const [error, setError] = useState('');

  // Blockchain integration states
  const [blockchainRecord, setBlockchainRecord] = useState(null);
  const [blockchainStatus, setBlockchainStatus] = useState(null);
  const [verificationResult, setVerificationResult] = useState(null);
  const [verifying, setVerifying] = useState(false);
  const [anchoring, setAnchoring] = useState(false);
  const [anchorError, setAnchorError] = useState('');
  const [anchorSuccess, setAnchorSuccess] = useState('');

  const handleAnchorToBlockchain = async () => {
    try {
      setAnchoring(true);
      setAnchorError('');
      setAnchorSuccess('');
      const record = await blockchainApi.registerRecord(id);
      setBlockchainRecord(record);
      setAnchorSuccess(`Loan #${id} audit record successfully anchored to smart contract (Block #${record.block_number}).`);
    } catch (err) {
      setAnchorError(err.response?.data?.detail || 'Failed to anchor loan to blockchain. Please ensure Anvil is running.');
    } finally {
      setAnchoring(false);
    }
  };

  useEffect(() => {
    const fetchAllDetails = async () => {
      try {
        setLoading(true);

        // 1. Fetch loan details
        const loanData = await loanApi.getLoanById(id);
        if (loanData && loanData.id) {
          setLoan(loanData);
          if (loanData.fraud_prediction) {
            setPrediction(loanData.fraud_prediction);
          } else {
            try {
              const fraudData = await fraudApi.getPrediction(id);
              if (fraudData && fraudData.risk_level) {
                setPrediction(fraudData);
              }
            } catch (fErr) {
              // Fraud prediction pending
            }
          }
        } else if (loanData && loanData.message) {
          setIsScaffolded(true);
        } else {
          setError('Application not found.');
        }

        // 2. Fetch blockchain status
        try {
          const status = await blockchainApi.getStatus();
          setBlockchainStatus(status);
        } catch (sErr) {
          // Blockchain service offline
        }

        // 3. Fetch blockchain record if anchored
        try {
          const bcData = await blockchainApi.getRecord(id);
          if (bcData && bcData.transaction_hash) {
            setBlockchainRecord(bcData);
          }
        } catch (bErr) {
          // Not anchored yet
          setBlockchainRecord(null);
        }
      } catch (err) {
        setError('Unable to load application details. Please check your network connection.');
      } finally {
        setLoading(false);
      }
    };

    fetchAllDetails();
  }, [id]);

  const handleVerifyOnBlockchain = async () => {
    try {
      setVerifying(true);
      const res = await blockchainApi.verifyRecord(id);
      setVerificationResult(res);
    } catch (e) {
      setVerificationResult({
        verified: false,
        message: e.response?.data?.detail || 'Blockchain verification request failed. Please ensure Anvil is running.',
      });
    } finally {
      setVerifying(false);
    }
  };

  const renderRiskCard = () => {
    if (!prediction || !prediction.risk_level) {
      return (
        <div className="card" style={{ marginBottom: '1.5rem', backgroundColor: '#ffffff' }}>
          <div className="card-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <Cpu size={20} color="#2563eb" />
              <h3 style={{ fontSize: '1.15rem' }}>Machine Learning Risk Evaluation</h3>
            </div>
            <span className="badge badge-pending">Evaluation Pending</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'flex-start', gap: '1rem', padding: '0.5rem 0' }}>
            <div
              style={{
                width: '44px',
                height: '44px',
                borderRadius: '10px',
                backgroundColor: 'var(--color-pending-bg)',
                color: 'var(--color-pending)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                flexShrink: 0,
              }}
            >
              <Clock size={24} />
            </div>
            <div>
              <h4 style={{ fontSize: '1rem', marginBottom: '0.25rem' }}>
                Automated Risk Scoring in Queue
              </h4>
              <p style={{ color: 'var(--color-text-muted)', fontSize: '0.875rem', lineHeight: '1.5' }}>
                The automated machine learning risk assessment is scheduled to be wired during Phase 7 backend integration. No synthetic or fabricated risk scores are displayed in this prototype.
              </p>
            </div>
          </div>
        </div>
      );
    }

    const { risk_level, risk_score, fraud_probability, model_version } = prediction;

    let badgeClass = 'badge-low-risk';
    let alertClass = 'alert-success';
    let Icon = ShieldCheck;
    let message = 'Your application currently shows a lower estimated fraud risk.';

    if (risk_level === 'HIGH') {
      badgeClass = 'badge-high-risk';
      alertClass = 'alert-danger';
      Icon = ShieldAlert;
      message = 'Your application has been flagged for additional review.';
    } else if (risk_level === 'MEDIUM') {
      badgeClass = 'badge-medium-risk';
      alertClass = 'alert-warning';
      Icon = Shield;
      message = 'Your application may require additional review.';
    }

    return (
      <div className="card" style={{ marginBottom: '1.5rem' }}>
        <div className="card-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Cpu size={20} color="#1e40af" />
            <h3 style={{ fontSize: '1.15rem' }}>Automated Risk Evaluation</h3>
          </div>
          <span className={`badge ${badgeClass}`}>{risk_level} Risk Tier</span>
        </div>

        <div className={`alert ${alertClass}`} style={{ marginBottom: '1.25rem' }}>
          <Icon size={20} style={{ flexShrink: 0, marginTop: '2px' }} />
          <div>
            <strong>Assessment Outcome:</strong> {message}
          </div>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '1rem' }}>
          <div style={{ padding: '0.75rem', backgroundColor: 'var(--color-bg-muted)', borderRadius: 'var(--radius-sm)' }}>
            <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>Risk Score</div>
            <div style={{ fontSize: '1.35rem', fontWeight: 700, color: 'var(--color-primary-dark)' }}>
              {risk_score} <span style={{ fontSize: '0.85rem', fontWeight: 400 }}>/ 100</span>
            </div>
          </div>

          <div style={{ padding: '0.75rem', backgroundColor: 'var(--color-bg-muted)', borderRadius: 'var(--radius-sm)' }}>
            <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>Fraud Probability</div>
            <div style={{ fontSize: '1.35rem', fontWeight: 700, color: 'var(--color-primary-dark)' }}>
              {(fraud_probability * 100).toFixed(1)}%
            </div>
          </div>

          <div style={{ padding: '0.75rem', backgroundColor: 'var(--color-bg-muted)', borderRadius: 'var(--radius-sm)' }}>
            <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>ML Engine</div>
            <div style={{ fontSize: '0.95rem', fontWeight: 600, color: 'var(--color-primary-dark)', marginTop: '0.25rem' }}>
              {model_version || 'fraud-model-v1'}
            </div>
          </div>
        </div>
      </div>
    );
  };

  const renderBlockchainCard = () => {
    if (!blockchainRecord) {
      return (
        <div className="card" style={{ backgroundColor: '#ffffff' }}>
          <div className="card-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <Blocks size={20} color="#1e40af" />
              <h3 style={{ fontSize: '1.15rem' }}>Blockchain Audit Verification</h3>
            </div>
            <span className="badge badge-pending">Not Yet Recorded</span>
          </div>

          <div style={{ display: 'flex', alignItems: 'flex-start', gap: '1rem', padding: '0.75rem 0' }}>
            <div
              style={{
                width: '44px',
                height: '44px',
                borderRadius: '10px',
                backgroundColor: 'var(--color-bg-muted)',
                color: 'var(--color-text-muted)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                flexShrink: 0,
              }}
            >
              <Blocks size={22} />
            </div>
            <div>
              <h4 style={{ fontSize: '0.95rem', marginBottom: '0.25rem' }}>
                Blockchain audit record is not available yet.
              </h4>
              <p style={{ color: 'var(--color-text-muted)', fontSize: '0.85rem', lineHeight: '1.5', marginBottom: '0.75rem' }}>
                Blockchain audit records provide a tamper-evident reference for this application's recorded decision. The application data remains stored securely off-chain in PostgreSQL.
              </p>
              <div style={{ fontSize: '0.785rem', color: 'var(--color-text-subtle)' }}>
                <strong>Network Status:</strong> {blockchainStatus?.status === 'online' ? (
                  <span style={{ color: '#059669' }}>
                    Connected to Anvil Local EVM (Chain ID {blockchainStatus.chain_id})
                  </span>
                ) : (
                  <span style={{ color: '#dc2626' }}>Anvil Node Disconnected</span>
                )}
              </div>

              {isAdmin && (
                <div style={{ marginTop: '1.25rem', paddingTop: '1rem', borderTop: '1px solid var(--color-border)' }}>
                  {anchorError && (
                    <div className="alert alert-danger" style={{ marginBottom: '0.75rem', fontSize: '0.85rem' }}>
                      <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: '2px' }} />
                      <div>{anchorError}</div>
                    </div>
                  )}
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '1rem' }}>
                    <p style={{ fontSize: '0.825rem', color: 'var(--color-text-muted)', margin: 0, maxWidth: '480px' }}>
                      As an authorized administrator, you can anchor this loan's deterministic SHA-256 hash onto the Ethereum smart contract for tamper detection.
                    </p>
                    <button
                      onClick={handleAnchorToBlockchain}
                      disabled={anchoring || blockchainStatus?.status !== 'online'}
                      className="btn btn-primary btn-sm"
                      style={{ display: 'inline-flex', alignItems: 'center', gap: '0.45rem' }}
                    >
                      {anchoring ? (
                        <>
                          <span className="spinner"></span>
                          <span>Anchoring On-Chain...</span>
                        </>
                      ) : (
                        <>
                          <Blocks size={16} />
                          <span>Anchor to Blockchain</span>
                        </>
                      )}
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      );
    }

    // When real blockchain record exists
    const isVerified = verificationResult?.verified;
    const hasChecked = verificationResult !== null;

    return (
      <div className="card" style={{ backgroundColor: '#ffffff' }}>
        <div className="card-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Blocks size={20} color="#1e40af" />
            <h3 style={{ fontSize: '1.15rem' }}>Blockchain Audit Verification (Anvil EVM)</h3>
          </div>
          {hasChecked ? (
            <span className={`badge ${isVerified ? 'badge-low-risk' : 'badge-high-risk'}`}>
              {isVerified ? 'Verified (Integrity Intact)' : 'Tamper Detected'}
            </span>
          ) : (
            <span className="badge badge-low-risk">Anchored On-Chain</span>
          )}
        </div>

        {/* Anchor success notification if just performed */}
        {anchorSuccess && (
          <div className="alert alert-success" style={{ marginBottom: '1.25rem' }}>
            <CheckCircle2 size={20} style={{ flexShrink: 0, marginTop: '2px' }} />
            <div>
              <strong>Blockchain Registration Confirmed:</strong> {anchorSuccess}
            </div>
          </div>
        )}

        {/* Verification result banner if run */}
        {hasChecked && (
          <div
            className={`alert ${isVerified ? 'alert-success' : 'alert-danger'}`}
            style={{ marginBottom: '1.25rem' }}
          >
            {isVerified ? (
              <CheckCircle2 size={20} style={{ flexShrink: 0, marginTop: '2px' }} />
            ) : (
              <AlertTriangle size={20} style={{ flexShrink: 0, marginTop: '2px' }} />
            )}
            <div>
              <strong>Cryptographic Verification Result:</strong> {verificationResult.message}
            </div>
          </div>
        )}

        {/* Real On-Chain Metadata Grid */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '1rem', marginBottom: '1.25rem' }}>
          <div style={{ padding: '0.75rem', backgroundColor: 'var(--color-bg-muted)', borderRadius: 'var(--radius-sm)' }}>
            <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>Transaction Hash</div>
            <div style={{ fontSize: '0.825rem', fontFamily: 'monospace', fontWeight: 600, wordBreak: 'break-all', marginTop: '0.2rem' }}>
              {blockchainRecord.transaction_hash}
            </div>
          </div>

          <div style={{ padding: '0.75rem', backgroundColor: 'var(--color-bg-muted)', borderRadius: 'var(--radius-sm)' }}>
            <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>Smart Contract Address</div>
            <div style={{ fontSize: '0.825rem', fontFamily: 'monospace', fontWeight: 600, wordBreak: 'break-all', marginTop: '0.2rem' }}>
              {blockchainRecord.contract_address}
            </div>
          </div>

          <div style={{ padding: '0.75rem', backgroundColor: 'var(--color-bg-muted)', borderRadius: 'var(--radius-sm)' }}>
            <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>Anchored SHA-256 Hash</div>
            <div style={{ fontSize: '0.825rem', fontFamily: 'monospace', fontWeight: 600, wordBreak: 'break-all', marginTop: '0.2rem' }}>
              {blockchainRecord.application_hash}
            </div>
          </div>

          <div style={{ padding: '0.75rem', backgroundColor: 'var(--color-bg-muted)', borderRadius: 'var(--radius-sm)' }}>
            <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>Network & Recorded Time</div>
            <div style={{ fontSize: '0.85rem', fontWeight: 600, marginTop: '0.2rem' }}>
              {blockchainRecord.blockchain_network}
            </div>
            <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginTop: '0.1rem' }}>
              {new Date(blockchainRecord.recorded_at).toLocaleString('en-IN')}
            </div>
          </div>
        </div>

        {/* Verification Trigger Button */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '1rem' }}>
          <p style={{ fontSize: '0.8rem', color: 'var(--color-text-muted)', maxWidth: '500px' }}>
            Clicking the verification button will recompute the canonical SHA-256 hash from the PostgreSQL database and cross-verify it directly against the Anvil smart contract.
          </p>

          <button
            onClick={handleVerifyOnBlockchain}
            disabled={verifying}
            className="btn btn-outline btn-sm"
          >
            {verifying ? (
              <>
                <span className="spinner"></span>
                <span>Verifying On-Chain...</span>
              </>
            ) : (
              <>
                <ShieldCheck size={16} />
                <span>Verify On Blockchain</span>
              </>
            )}
          </button>
        </div>
      </div>
    );
  };

  if (loading) {
    return (
      <div className="container" style={{ padding: '4rem 1.25rem', textAlign: 'center' }}>
        <div className="spinner spinner-primary"></div>
        <p style={{ marginTop: '1rem', color: 'var(--color-text-muted)' }}>
          Loading application details...
        </p>
      </div>
    );
  }

  if (isScaffolded) {
    return (
      <div className="container" style={{ padding: '2.5rem 1.25rem', maxWidth: '800px' }}>
        <Link to="/applications" className="btn btn-secondary btn-sm" style={{ marginBottom: '1.5rem' }}>
          <ArrowLeft size={16} />
          <span>Back to Applications</span>
        </Link>

        <div className="card" style={{ padding: '2rem', textAlign: 'center' }}>
          <div
            style={{
              width: '56px',
              height: '56px',
              margin: '0 auto 1rem',
              borderRadius: '12px',
              backgroundColor: 'var(--color-primary-light)',
              color: 'var(--color-primary)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <Clock size={28} />
          </div>
          <h2 style={{ fontSize: '1.5rem', marginBottom: '0.5rem' }}>Application #{id}</h2>
          <div className="alert alert-info" style={{ textAlign: 'left', margin: '1.5rem 0' }}>
            <Info size={20} style={{ flexShrink: 0, marginTop: '2px' }} />
            <div>
              <strong>Phase 7 Backend Integration Notice:</strong> Detailed loan records and live automated machine learning evaluation will be returned from PostgreSQL once Phase 7 backend persistence is implemented.
            </div>
          </div>
          <p style={{ color: 'var(--color-text-muted)', fontSize: '0.9rem', marginBottom: '1.5rem' }}>
            The frontend routing, state management, and display schemas for <code>/applications/:id</code> are fully prepared and operational.
          </p>
          <Link to="/dashboard" className="btn btn-primary">
            Return to Dashboard
          </Link>
        </div>
      </div>
    );
  }

  if (error || !loan) {
    return (
      <div className="container" style={{ padding: '3rem 1.25rem', maxWidth: '640px' }}>
        <div className="card" style={{ padding: '2rem', textAlign: 'center' }}>
          <AlertTriangle size={40} color="#dc2626" style={{ margin: '0 auto 1rem' }} />
          <h2 style={{ fontSize: '1.35rem', marginBottom: '0.5rem' }}>Unable to Load Application</h2>
          <p style={{ color: 'var(--color-text-muted)', marginBottom: '1.5rem', fontSize: '0.9rem' }}>
            {error || 'The requested application record could not be found.'}
          </p>
          <Link to="/applications" className="btn btn-secondary">
            Back to Applications
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="container" style={{ padding: '2.5rem 1.25rem', maxWidth: '860px' }}>
      {/* Top Navigation */}
      <div style={{ marginBottom: '1.5rem' }}>
        <Link to="/applications" className="btn btn-secondary btn-sm">
          <ArrowLeft size={16} />
          <span>Back to Applications</span>
        </Link>
      </div>

      {/* Header Summary */}
      <div
        style={{
          backgroundColor: '#ffffff',
          border: '1px solid var(--color-border)',
          borderRadius: 'var(--radius-lg)',
          padding: '1.75rem',
          marginBottom: '1.5rem',
          boxShadow: 'var(--shadow-sm)',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '1rem',
        }}
      >
        <div>
          <span style={{ fontSize: '0.8rem', color: 'var(--color-text-muted)', fontWeight: 600 }}>
            LOAN APPLICATION
          </span>
          <h1 style={{ fontSize: '1.75rem', marginTop: '0.15rem', marginBottom: '0.25rem' }}>
            Application #{loan.id}
          </h1>
          <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', fontSize: '0.85rem', color: 'var(--color-text-muted)' }}>
            <span style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
              <Calendar size={14} />
              {loan.created_at ? new Date(loan.created_at).toLocaleDateString('en-IN') : '—'}
            </span>
            <span>&bull;</span>
            <span style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
              <Clock size={14} />
              {loan.loan_duration_months} Months Tenure
            </span>
          </div>
        </div>

        <div style={{ textAlign: 'right' }}>
          <div style={{ fontSize: '0.8rem', color: 'var(--color-text-muted)' }}>Requested Amount</div>
          <div style={{ fontSize: '1.75rem', fontWeight: 700, color: 'var(--color-primary)' }}>
            ₹{Number(loan.loan_amount).toLocaleString('en-IN')}
          </div>
        </div>
      </div>

      {/* Machine Learning Risk Evaluation Card */}
      {renderRiskCard()}

      {/* Financial & Demographic Profile Details */}
      <div className="card" style={{ marginBottom: '1.5rem' }}>
        <div className="card-header">
          <h3 style={{ fontSize: '1.15rem' }}>Submitted Borrower Profile</h3>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '1.25rem' }}>
          <div>
            <div style={{ fontSize: '0.775rem', color: 'var(--color-text-muted)' }}>Borrower Age</div>
            <div style={{ fontSize: '0.95rem', fontWeight: 600 }}>{loan.age} Years</div>
          </div>

          <div>
            <div style={{ fontSize: '0.775rem', color: 'var(--color-text-muted)' }}>Employment Category</div>
            <div style={{ fontSize: '0.95rem', fontWeight: 600 }}>{loan.employment_type}</div>
          </div>

          <div>
            <div style={{ fontSize: '0.775rem', color: 'var(--color-text-muted)' }}>Monthly Income</div>
            <div style={{ fontSize: '0.95rem', fontWeight: 600 }}>
              ₹{Number(loan.monthly_income).toLocaleString('en-IN')}
            </div>
          </div>

          <div>
            <div style={{ fontSize: '0.775rem', color: 'var(--color-text-muted)' }}>CIBIL / Credit Score</div>
            <div style={{ fontSize: '0.95rem', fontWeight: 600 }}>{loan.credit_score}</div>
          </div>

          <div>
            <div style={{ fontSize: '0.775rem', color: 'var(--color-text-muted)' }}>Active Loans with Other MFIs</div>
            <div style={{ fontSize: '0.95rem', fontWeight: 600 }}>{loan.existing_loans}</div>
          </div>

          <div>
            <div style={{ fontSize: '0.775rem', color: 'var(--color-text-muted)' }}>Previous Defaults</div>
            <div style={{ fontSize: '0.95rem', fontWeight: 600 }}>{loan.previous_defaults}</div>
          </div>

          <div>
            <div style={{ fontSize: '0.775rem', color: 'var(--color-text-muted)' }}>Inquiries (Past 90 Days)</div>
            <div style={{ fontSize: '0.95rem', fontWeight: 600 }}>{loan.recent_applications}</div>
          </div>

          <div>
            <div style={{ fontSize: '0.775rem', color: 'var(--color-text-muted)' }}>Repayment Track Record</div>
            <div style={{ fontSize: '0.95rem', fontWeight: 600 }}>{loan.repayment_history}</div>
          </div>
        </div>
      </div>

      {/* Real Blockchain Audit Card */}
      {renderBlockchainCard()}
    </div>
  );
};

export default ApplicationDetails;

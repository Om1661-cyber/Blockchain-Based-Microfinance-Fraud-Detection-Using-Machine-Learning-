import React, { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { loanApi, fraudApi, blockchainApi, adminApi } from '../services/api';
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
  XCircle,
  Info,
  User,
  CreditCard,
  Briefcase,
  ExternalLink,
  RefreshCw,
  TrendingUp,
  TrendingDown,
  Check,
  X,
  FileCheck
} from 'lucide-react';

const ApplicationDetails = () => {
  const { id } = useParams();
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';

  const [loan, setLoan] = useState(null);
  const [prediction, setPrediction] = useState(null);
  const [explanation, setExplanation] = useState(null);
  const [explanationLoading, setExplanationLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [isScaffolded, setIsScaffolded] = useState(false);
  const [error, setError] = useState('');

  // Admin Decision Workflow state
  const [decisionNotes, setDecisionNotes] = useState('');
  const [decisionSubmitting, setDecisionSubmitting] = useState(false);
  const [decisionError, setDecisionError] = useState('');
  const [decisionSuccess, setDecisionSuccess] = useState('');

  // Blockchain integration states
  const [blockchainRecord, setBlockchainRecord] = useState(null);
  const [blockchainStatus, setBlockchainStatus] = useState(null);
  const [verificationResult, setVerificationResult] = useState(null);
  const [verifying, setVerifying] = useState(false);
  const [anchoring, setAnchoring] = useState(false);
  const [anchorError, setAnchorError] = useState('');
  const [anchorSuccess, setAnchorSuccess] = useState('');

  // EIP-712 Consent states
  const [consentSubmitting, setConsentSubmitting] = useState(false);
  const [consentError, setConsentError] = useState('');
  const [consentSuccess, setConsentSuccess] = useState('');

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

      // 2. Fetch ML Explainability
      try {
        setExplanationLoading(true);
        const expData = await fraudApi.getExplanation(id);
        if (expData && expData.contributions) {
          setExplanation(expData);
        }
      } catch (expErr) {
        // Explainability not available or unauthenticated
      } finally {
        setExplanationLoading(false);
      }

      // 3. Fetch blockchain status
      try {
        const status = await blockchainApi.getStatus();
        setBlockchainStatus(status);
      } catch (sErr) {
        // Blockchain service offline
      }

      // 4. Fetch blockchain record if anchored
      try {
        const bcData = await blockchainApi.getRecord(id);
        if (bcData && bcData.transaction_hash) {
          setBlockchainRecord(bcData);
        }
      } catch (bErr) {
        setBlockchainRecord(null);
      }
    } catch (err) {
      setError('Unable to load application details. Please check your network connection.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAllDetails();
  }, [id]);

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

  const handleSignConsent = async () => {
    if (!window.ethereum) {
      setConsentError('MetaMask or Web3 wallet extension not detected. Please install MetaMask to sign EIP-712 consent.');
      return;
    }
    setConsentSubmitting(true);
    setConsentError('');
    setConsentSuccess('');
    try {
      const accounts = await window.ethereum.request({ method: 'eth_requestAccounts' });
      const account = accounts[0];
      const typedData = await blockchainApi.getConsentMessage(id);

      const signature = await window.ethereum.request({
        method: 'eth_signTypedData_v4',
        params: [account, JSON.stringify(typedData)],
      });

      await blockchainApi.submitConsent(id, { signature });
      setConsentSuccess('EIP-712 borrower consent cryptographically signed and recorded on-chain.');
      fetchAllDetails();
    } catch (err) {
      setConsentError(err.message || err.response?.data?.detail || 'Consent signing failed.');
    } finally {
      setConsentSubmitting(false);
    }
  };

  const handleMakeDecision = async (decisionChoice) => {
    try {
      setDecisionSubmitting(true);
      setDecisionError('');
      setDecisionSuccess('');

      const updatedLoan = await adminApi.updateLoanDecision(id, {
        decision: decisionChoice,
        notes: decisionNotes,
      });

      setLoan(updatedLoan);
      setDecisionSuccess(`Administrative decision recorded: Loan status successfully updated to ${decisionChoice}.`);
      setDecisionNotes('');
    } catch (err) {
      setDecisionError(
        err.response?.data?.detail || 'Failed to record administrative decision. Please try again.'
      );
    } finally {
      setDecisionSubmitting(false);
    }
  };

  const getStatusBadge = (status) => {
    switch (status) {
      case 'APPROVED':
        return <span className="badge badge-approved" style={{ fontSize: '0.875rem' }}>Approved</span>;
      case 'DISBURSED':
        return <span className="badge badge-success" style={{ fontSize: '0.875rem' }}>Disbursed</span>;
      case 'CLOSED':
        return <span className="badge badge-secondary" style={{ fontSize: '0.875rem' }}>Closed</span>;
      case 'DEFAULTED':
        return <span className="badge badge-danger" style={{ fontSize: '0.875rem' }}>Defaulted</span>;
      case 'MANUAL_REVIEW':
        return <span className="badge badge-manual-review" style={{ fontSize: '0.875rem' }}>Manual Review</span>;
      case 'FRAUD_REVIEW':
        return <span className="badge badge-fraud-review" style={{ fontSize: '0.875rem' }}>Fraud Review</span>;
      case 'REJECTED':
        return <span className="badge badge-rejected" style={{ fontSize: '0.875rem' }}>Rejected</span>;
      case 'APPROVED_FOR_PROCESSING':
        return <span className="badge badge-approved" style={{ fontSize: '0.875rem' }}>Approved for Processing</span>;
      case 'PENDING':
      default:
        return <span className="badge badge-pending" style={{ fontSize: '0.875rem' }}>Pending</span>;
    }
  };

  const renderLifecycleStepper = () => {
    if (!loan) return null;
    const steps = [
      { key: 'SUBMITTED', label: '1. Submitted', active: true },
      { 
        key: 'REVIEW', 
        label: '2. Underwriting Review', 
        active: ['APPROVED_FOR_PROCESSING', 'MANUAL_REVIEW', 'FRAUD_REVIEW', 'APPROVED', 'DISBURSED', 'CLOSED', 'DEFAULTED'].includes(loan.status) 
      },
      { 
        key: 'DECISION', 
        label: loan.status === 'REJECTED' ? '3. Rejected' : '3. Approved', 
        active: ['APPROVED', 'DISBURSED', 'CLOSED', 'DEFAULTED', 'REJECTED'].includes(loan.status),
        failed: loan.status === 'REJECTED'
      },
      { 
        key: 'DISBURSED', 
        label: '4. Disbursed', 
        active: ['DISBURSED', 'CLOSED', 'DEFAULTED'].includes(loan.status) 
      },
      { 
        key: 'CLOSED', 
        label: loan.status === 'DEFAULTED' ? '5. Defaulted' : '5. Closed', 
        active: ['CLOSED', 'DEFAULTED'].includes(loan.status),
        failed: loan.status === 'DEFAULTED'
      },
    ];

    return (
      <div className="card" style={{ marginBottom: '1.5rem', padding: '1.5rem' }}>
        <h3 style={{ fontSize: '1.1rem', marginBottom: '1.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Clock size={18} color="#1e40af" />
          <span>Loan Lifecycle Progression</span>
        </h3>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', position: 'relative', overflowX: 'auto', paddingBottom: '0.5rem' }}>
          {steps.map((st, idx) => {
            const isCompleted = st.active;
            const isFailed = st.failed;

            return (
              <div key={st.key} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', flex: 1, minWidth: '110px', position: 'relative' }}>
                <div style={{
                  width: '32px',
                  height: '32px',
                  borderRadius: '50%',
                  backgroundColor: isFailed ? '#ef4444' : (isCompleted ? '#10b981' : '#e2e8f0'),
                  color: isCompleted || isFailed ? '#ffffff' : '#64748b',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontWeight: 700,
                  fontSize: '0.85rem',
                  marginBottom: '0.5rem',
                  zIndex: 2,
                }}>
                  {isFailed ? '✕' : (isCompleted ? '✓' : idx + 1)}
                </div>
                <div style={{
                  fontSize: '0.775rem',
                  fontWeight: isCompleted ? 600 : 500,
                  color: isFailed ? '#ef4444' : (isCompleted ? '#0f172a' : '#94a3b8'),
                  textAlign: 'center',
                }}>
                  {st.label}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    );
  };

  const renderBorrowerConsentCard = () => {
    if (!loan) return null;
    const isConsentRecorded = Boolean(loan.borrower_consent_signature);

    return (
      <div className="card" style={{ marginBottom: '1.5rem', borderLeft: '4px solid #0284c7' }}>
        <div className="card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <FileCheck size={20} color="#0284c7" />
            <h3 style={{ fontSize: '1.15rem' }}>EIP-712 Borrower Consent & Non-Repudiation</h3>
          </div>
          <div>
            {isConsentRecorded ? (
              <span className="badge badge-success">
                <CheckCircle2 size={13} style={{ marginRight: '4px' }} />
                CONSENT SIGNED
              </span>
            ) : (
              <span className="badge badge-warning">
                <Clock size={13} style={{ marginRight: '4px' }} />
                PENDING SIGNATURE
              </span>
            )}
          </div>
        </div>

        <div style={{ padding: '1.5rem' }}>
          {consentSuccess && (
            <div className="alert alert-success" style={{ marginBottom: '1rem' }}>
              <CheckCircle2 size={18} />
              <div>{consentSuccess}</div>
            </div>
          )}

          {consentError && (
            <div className="alert alert-danger" style={{ marginBottom: '1rem' }}>
              <AlertTriangle size={18} />
              <div>{consentError}</div>
            </div>
          )}

          <p style={{ fontSize: '0.875rem', color: '#475569', marginBottom: '1rem' }}>
            Under DPDP Act and Smart Contract Registry rules, borrowers sign an off-chain EIP-712 typed data message containing the loan ID and application hash. This provides cryptographically verifiable proof of consent without gas fees.
          </p>

          {isConsentRecorded ? (
            <div style={{ backgroundColor: '#f0fdf4', border: '1px solid #bbf7d0', borderRadius: '6px', padding: '0.75rem 1rem' }}>
              <span style={{ fontSize: '0.75rem', color: '#166534', fontWeight: 600, textTransform: 'uppercase' }}>
                Recorded EIP-712 Cryptographic Signature:
              </span>
              <div style={{ fontSize: '0.8rem', fontFamily: 'monospace', color: '#14532d', wordBreak: 'break-all', marginTop: '0.25rem' }}>
                {loan.borrower_consent_signature}
              </div>
            </div>
          ) : (
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '1rem' }}>
              <div style={{ fontSize: '0.825rem', color: '#64748b' }}>
                Connect your linked Web3 wallet (MetaMask) to sign the standardized EIP-712 consent message.
              </div>
              <button
                onClick={handleSignConsent}
                className="btn btn-primary btn-sm"
                disabled={consentSubmitting}
              >
                {consentSubmitting ? 'Awaiting Signature in Wallet...' : 'Sign Consent with MetaMask (EIP-712)'}
              </button>
            </div>
          )}
        </div>
      </div>
    );
  };

  const renderPrivacyVisualizerCard = () => {
    return (
      <div className="card" style={{ marginBottom: '1.5rem' }}>
        <div className="card-header" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <ShieldCheck size={20} color="#1e40af" />
          <h3 style={{ fontSize: '1.15rem' }}>Cryptographic Privacy & Data Architecture</h3>
        </div>

        <div style={{ padding: '1.5rem' }}>
          <p style={{ fontSize: '0.875rem', color: '#475569', marginBottom: '1.25rem' }}>
            JanSeva enforces a zero-knowledge, privacy-preserving hybrid architecture: Private PII is securely encrypted off-chain, while public verifiable cryptographic commitments are anchored to the Ethereum EVM.
          </p>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '1.25rem' }}>
            {/* Left: Private Off-Chain */}
            <div style={{ border: '1px solid #fed7aa', backgroundColor: '#fffaf0', borderRadius: '8px', padding: '1.25rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.75rem' }}>
                <span className="badge badge-warning" style={{ fontWeight: 700 }}>OFF-CHAIN PRIVATE (PostgreSQL)</span>
              </div>
              <ul style={{ fontSize: '0.825rem', color: '#7c2d12', paddingLeft: '1.25rem', margin: 0, lineHeight: 1.6 }}>
                <li><strong>Personal Identity:</strong> Legal Name & Mobile encrypted via AES-256-GCM.</li>
                <li><strong>Government ID:</strong> Raw National ID (Aadhaar) discarded; salted HMAC-SHA256 stored.</li>
                <li><strong>Financial Ratios:</strong> Monthly income, credit bureau score, tenure.</li>
                <li><strong>DPDP Right to Erasure:</strong> Personal PII can be permanently purged without altering financial history.</li>
              </ul>
            </div>

            {/* Right: Public On-Chain */}
            <div style={{ border: '1px solid #bbf7d0', backgroundColor: '#f0fdf4', borderRadius: '8px', padding: '1.25rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.75rem' }}>
                <span className="badge badge-success" style={{ fontWeight: 700 }}>ON-CHAIN PUBLIC (Smart Contract)</span>
              </div>
              <ul style={{ fontSize: '0.825rem', color: '#14532d', paddingLeft: '1.25rem', margin: 0, lineHeight: 1.6 }}>
                <li><strong>Canonical Hash:</strong> Salted HMAC-SHA256 commitment of loan snapshot.</li>
                <li><strong>Risk Assessment:</strong> EIP-712 Oracle-signed risk code (0=LOW, 1=MED, 2=HIGH).</li>
                <li><strong>Model Governance:</strong> Cryptographic SHA-256 hash of ML model weights.</li>
                <li><strong>Non-Repudiation:</strong> Borrower EIP-712 consent signature hash.</li>
              </ul>
            </div>
          </div>
        </div>
      </div>
    );
  };

  // Render Admin Decision Controls
  const renderAdminDecisionCard = () => {
    if (!isAdmin) return null;

    const isFinalized = loan.status === 'APPROVED' || loan.status === 'REJECTED';

    return (
      <div className="card" style={{ marginBottom: '1.5rem', borderLeft: '4px solid #2563eb' }}>
        <div className="card-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <FileCheck size={20} color="#2563eb" />
            <h3 style={{ fontSize: '1.15rem' }}>Administrative Loan Decision</h3>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <span style={{ fontSize: '0.825rem', color: 'var(--color-text-muted)' }}>Current Status:</span>
            {getStatusBadge(loan.status)}
          </div>
        </div>

        {decisionSuccess && (
          <div className="alert alert-success" style={{ marginBottom: '1rem' }}>
            <CheckCircle2 size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
            <div>{decisionSuccess}</div>
          </div>
        )}

        {decisionError && (
          <div className="alert alert-danger" style={{ marginBottom: '1rem' }}>
            <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
            <div>{decisionError}</div>
          </div>
        )}

        {isFinalized ? (
          <div className="alert alert-info" style={{ margin: '0.5rem 0' }}>
            <Info size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
            <div>
              <strong>Finalized Decision:</strong> This loan application has reached a terminal state (<strong>{loan.status}</strong>). Subsequent status modifications are disabled to preserve audit integrity.
            </div>
          </div>
        ) : (
          <div>
            <p style={{ fontSize: '0.875rem', color: 'var(--color-text-muted)', marginBottom: '1rem' }}>
              As an authorized administrator, review the borrower's risk score and financial profile below. You can approve, reject, or assign this application for extended manual review.
            </p>

            <div style={{ marginBottom: '1.25rem' }}>
              <label
                htmlFor="decision-notes"
                style={{ display: 'block', fontSize: '0.825rem', fontWeight: 600, marginBottom: '0.35rem', color: 'var(--color-text-subtle)' }}
              >
                Review Notes / Decision Rationale (Optional)
              </label>
              <textarea
                id="decision-notes"
                rows="2"
                className="form-control"
                placeholder="Enter review remarks, verification notes, or borrower conditions..."
                value={decisionNotes}
                onChange={(e) => setDecisionNotes(e.target.value)}
                disabled={decisionSubmitting}
                style={{ width: '100%', padding: '0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--color-border)', fontSize: '0.875rem' }}
              />
            </div>

            <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => handleMakeDecision('APPROVED')}
                disabled={decisionSubmitting}
                style={{
                  backgroundColor: '#059669',
                  color: '#ffffff',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                  fontWeight: 600,
                  border: 'none',
                  padding: '0.55rem 1rem',
                  borderRadius: 'var(--radius-sm)',
                  cursor: decisionSubmitting ? 'not-allowed' : 'pointer',
                }}
              >
                <Check size={16} />
                <span>Approve Loan</span>
              </button>

              <button
                type="button"
                className="btn btn-sm"
                onClick={() => handleMakeDecision('REJECTED')}
                disabled={decisionSubmitting}
                style={{
                  backgroundColor: '#dc2626',
                  color: '#ffffff',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                  fontWeight: 600,
                  border: 'none',
                  padding: '0.55rem 1rem',
                  borderRadius: 'var(--radius-sm)',
                  cursor: decisionSubmitting ? 'not-allowed' : 'pointer',
                }}
              >
                <X size={16} />
                <span>Reject Loan</span>
              </button>

              <button
                type="button"
                className="btn btn-sm"
                onClick={() => handleMakeDecision('MANUAL_REVIEW')}
                disabled={decisionSubmitting}
                style={{
                  backgroundColor: '#d97706',
                  color: '#ffffff',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                  fontWeight: 600,
                  border: 'none',
                  padding: '0.55rem 1rem',
                  borderRadius: 'var(--radius-sm)',
                  cursor: decisionSubmitting ? 'not-allowed' : 'pointer',
                }}
              >
                <Clock size={16} />
                <span>Send for Manual Review</span>
              </button>
            </div>
          </div>
        )}
      </div>
    );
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
                Automated ML inference generates risk probability directly upon loan submission.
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
      message = 'This application exhibits elevated risk features and has been flagged for fraud review.';
    } else if (risk_level === 'MEDIUM') {
      badgeClass = 'badge-medium-risk';
      alertClass = 'alert-warning';
      Icon = Shield;
      message = 'This application exhibits moderate debt or inquiry velocity and requires administrative review.';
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

  // Render Transparent Prediction Explainability Breakdown
  const renderExplainabilityCard = () => {
    if (!explanation) return null;

    const { top_risk_drivers, top_risk_mitigators, intercept, log_odds, methodology, limitations_notice } = explanation;

    return (
      <div className="card" style={{ marginBottom: '1.5rem', backgroundColor: '#ffffff' }}>
        <div className="card-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Cpu size={20} color="#7c3aed" />
            <h3 style={{ fontSize: '1.15rem' }}>Prediction Explainability & Risk Drivers</h3>
          </div>
          <span style={{ fontSize: '0.785rem', color: 'var(--color-text-muted)' }}>
            Log-Odds Boundary (z = {log_odds})
          </span>
        </div>

        <p style={{ fontSize: '0.85rem', color: 'var(--color-text-muted)', marginBottom: '1.25rem' }}>
          Linear log-odds contribution analysis decomposes this application's fraud probability into specific positive risk drivers and negative risk mitigating factors.
        </p>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '1.25rem', marginBottom: '1.25rem' }}>
          {/* Top Risk Drivers */}
          <div style={{ border: '1px solid #fee2e2', borderRadius: 'var(--radius-sm)', padding: '1rem', backgroundColor: '#fef2f2' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', marginBottom: '0.75rem', color: '#991b1b', fontWeight: 700, fontSize: '0.9rem' }}>
              <TrendingUp size={18} />
              <span>Factors Increasing Fraud Risk</span>
            </div>
            {top_risk_drivers && top_risk_drivers.length > 0 ? (
              <ul style={{ listStyle: 'none', padding: 0, margin: 0, display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                {top_risk_drivers.map((driver, idx) => (
                  <li key={idx} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.825rem', paddingBottom: '0.35rem', borderBottom: '1px solid #fecaca' }}>
                    <span style={{ fontWeight: 600, color: '#374151' }}>{driver.display_name}</span>
                    <span style={{ color: '#dc2626', fontWeight: 700, fontFamily: 'monospace' }}>
                      +{driver.contribution.toFixed(3)}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p style={{ fontSize: '0.8rem', color: '#6b7280', margin: 0 }}>No significant elevated risk factors detected.</p>
            )}
          </div>

          {/* Top Risk Mitigators */}
          <div style={{ border: '1px solid #d1fae5', borderRadius: 'var(--radius-sm)', padding: '1rem', backgroundColor: '#ecfdf5' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', marginBottom: '0.75rem', color: '#065f46', fontWeight: 700, fontSize: '0.9rem' }}>
              <TrendingDown size={18} />
              <span>Factors Mitigating Risk</span>
            </div>
            {top_risk_mitigators && top_risk_mitigators.length > 0 ? (
              <ul style={{ listStyle: 'none', padding: 0, margin: 0, display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                {top_risk_mitigators.map((mitigator, idx) => (
                  <li key={idx} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.825rem', paddingBottom: '0.35rem', borderBottom: '1px solid #a7f3d0' }}>
                    <span style={{ fontWeight: 600, color: '#374151' }}>{mitigator.display_name}</span>
                    <span style={{ color: '#059669', fontWeight: 700, fontFamily: 'monospace' }}>
                      {mitigator.contribution.toFixed(3)}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p style={{ fontSize: '0.8rem', color: '#6b7280', margin: 0 }}>No substantial mitigating factors present.</p>
            )}
          </div>
        </div>

        {/* Technical Notice & Limitations Box */}
        <div style={{ backgroundColor: 'var(--color-bg-muted)', padding: '0.85rem', borderRadius: 'var(--radius-sm)', fontSize: '0.785rem', color: 'var(--color-text-subtle)', lineHeight: '1.5' }}>
          <strong>Explainability Notice & Limitations:</strong> {limitations_notice}
        </div>
      </div>
    );
  };

  const renderBlockchainCard = () => {
    if (loan?.status === 'REJECTED') {
      return (
        <div className="card" style={{ backgroundColor: '#ffffff' }}>
          <div className="card-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <Blocks size={20} color="#6b7280" />
              <h3 style={{ fontSize: '1.15rem' }}>Blockchain Audit Verification</h3>
            </div>
            <span className="badge" style={{ backgroundColor: '#fef2f2', color: '#991b1b', border: '1px solid #fecaca' }}>Not Anchored</span>
          </div>

          <div style={{ display: 'flex', alignItems: 'flex-start', gap: '1rem', padding: '0.75rem 0' }}>
            <div
              style={{
                width: '44px',
                height: '44px',
                borderRadius: '10px',
                backgroundColor: '#fef2f2',
                color: '#dc2626',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                flexShrink: 0,
              }}
            >
              <AlertTriangle size={22} />
            </div>
            <div>
              <h4 style={{ fontSize: '0.95rem', marginBottom: '0.25rem', color: '#991b1b' }}>
                Rejected Loan — Excluded From Blockchain Ledger
              </h4>
              <p style={{ color: 'var(--color-text-muted)', fontSize: '0.85rem', lineHeight: '1.5', margin: 0 }}>
                This loan application was <strong>REJECTED</strong>. Under platform governance, rejected applications are strictly excluded from decentralized EVM smart contract anchoring and remain purely off-chain in internal records.
              </p>
            </div>
          </div>
        </div>
      );
    }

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
                Blockchain audit record is not anchored yet.
              </h4>
              <p style={{ color: 'var(--color-text-muted)', fontSize: '0.85rem', lineHeight: '1.5', marginBottom: '0.75rem' }}>
                Blockchain audit records provide a tamper-evident cryptographic anchor for this application's verified state. The full sensitive financial data remains stored off-chain in PostgreSQL.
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
            <span>&bull;</span>
            <span>{getStatusBadge(loan.status)}</span>
          </div>
        </div>

        <div style={{ textAlign: 'right' }}>
          <div style={{ fontSize: '0.8rem', color: 'var(--color-text-muted)' }}>Requested Amount</div>
          <div style={{ fontSize: '1.75rem', fontWeight: 700, color: 'var(--color-primary)' }}>
            ₹{Number(loan.loan_amount).toLocaleString('en-IN')}
          </div>
        </div>
      </div>

      {/* Lifecycle Progression Stepper */}
      {renderLifecycleStepper()}

      {/* Borrower EIP-712 Consent Card */}
      {renderBorrowerConsentCard()}

      {/* Admin Loan Decision Workflow Card */}
      {renderAdminDecisionCard()}

      {/* Cryptographic Privacy Architecture Card */}
      {renderPrivacyVisualizerCard()}

      {/* Machine Learning Risk Evaluation Card */}
      {renderRiskCard()}

      {/* Prediction Explainability & Feature Drivers Card */}
      {renderExplainabilityCard()}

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

import React, { useState, useEffect } from 'react';
import { privacyApi } from '../services/api';
import { useAuth } from '../context/AuthContext';
import {
  Shield,
  Download,
  Trash2,
  CheckCircle,
  AlertTriangle,
  Lock,
  FileCheck2,
  Clock,
  Eye,
  RefreshCw
} from 'lucide-react';

const PrivacyCenter = () => {
  const { user, logout } = useAuth();
  const [consents, setConsents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [anonymizing, setAnonymizing] = useState(false);
  const [confirmModal, setConfirmModal] = useState(false);
  const [message, setMessage] = useState({ text: '', type: '' });

  const consentTypes = [
    {
      key: 'DATA_PROCESSING',
      label: 'Financial & Demographic Data Processing',
      description: 'Consent for automated risk evaluation, income calibration, and credit verification.',
    },
    {
      key: 'CREDIT_BUREAU_INQUIRY',
      label: 'Institutional Credit Record Inquiries',
      description: 'Consent for server-derived repayment history and active loan count derivation.',
    },
    {
      key: 'BLOCKCHAIN_ANCHORING',
      label: 'Immutable Blockchain Hash Anchoring',
      description: 'Consent to publish salted cryptographic hashes of loan lifecycle snapshots to EVM.',
    },
  ];

  const fetchConsents = async () => {
    try {
      const data = await privacyApi.getConsents();
      setConsents(data || []);
    } catch (err) {
      setConsents([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchConsents();
  }, []);

  const handleToggleConsent = async (consentType, currentlyGranted) => {
    try {
      await privacyApi.recordConsent(consentType, !currentlyGranted);
      setMessage({
        text: `Consent preferences for ${consentType} updated.`,
        type: 'success',
      });
      fetchConsents();
    } catch (err) {
      setMessage({
        text: 'Failed to update consent preferences.',
        type: 'error',
      });
    }
  };

  const handleExportData = async () => {
    setExporting(true);
    try {
      const data = await privacyApi.exportData();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `janseva_privacy_export_user_${user?.id || 'me'}.json`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
      setMessage({ text: 'Personal data archive successfully downloaded.', type: 'success' });
    } catch (err) {
      setMessage({ text: 'Failed to generate data export.', type: 'error' });
    } finally {
      setExporting(false);
    }
  };

  const handleAnonymize = async () => {
    setAnonymizing(true);
    try {
      await privacyApi.anonymize();
      alert('Your personal identifiable data has been successfully redacted under DPDP Act / GDPR. You will now be signed out.');
      logout();
    } catch (err) {
      setMessage({
        text: err.response?.data?.detail || 'Failed to anonymize account.',
        type: 'error',
      });
      setAnonymizing(false);
      setConfirmModal(false);
    }
  };

  return (
    <div className="container" style={{ padding: '2.5rem 1.25rem', maxWidth: '900px' }}>
      <div style={{ marginBottom: '2rem' }}>
        <h1 style={{ fontSize: '1.75rem', marginBottom: '0.35rem' }}>
          Privacy Self-Service & DPDP Act Compliance
        </h1>
        <p style={{ color: 'var(--color-text-muted)', fontSize: '0.925rem' }}>
          Exercise your statutory rights under India's Digital Personal Data Protection (DPDP) Act 2023 and GDPR: Manage active consents, export personal data, or exercise Right to Erasure.
        </p>
      </div>

      {message.text && (
        <div className={`alert ${message.type === 'success' ? 'alert-success' : 'alert-danger'}`} style={{ marginBottom: '1.5rem' }}>
          {message.type === 'success' ? <CheckCircle size={20} /> : <AlertTriangle size={20} />}
          <div>{message.text}</div>
        </div>
      )}

      {/* 1. Consent Management */}
      <div className="card" style={{ marginBottom: '1.5rem' }}>
        <div className="card-header" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Shield size={20} color="#1e40af" />
          <h3 style={{ fontSize: '1.15rem' }}>1. Digital Consent Records</h3>
        </div>

        <div style={{ padding: '1.5rem' }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '1rem' }}>
            {consentTypes.map((type) => {
              const record = consents.find((c) => c.consent_type === type.key);
              const isGranted = record ? record.granted : true;

              return (
                <div key={type.key} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '1rem', border: '1px solid #e2e8f0', borderRadius: '8px' }}>
                  <div style={{ flex: 1, marginRight: '1rem' }}>
                    <div style={{ fontWeight: 600, fontSize: '0.95rem', marginBottom: '0.2rem' }}>
                      {type.label}
                    </div>
                    <div style={{ fontSize: '0.825rem', color: '#64748b' }}>
                      {type.description}
                    </div>
                    {record && (
                      <div style={{ fontSize: '0.75rem', color: '#94a3b8', marginTop: '0.35rem' }}>
                        Last updated: {new Date(record.created_at).toLocaleString()}
                      </div>
                    )}
                  </div>

                  <div>
                    <button
                      onClick={() => handleToggleConsent(type.key, isGranted)}
                      className={`btn btn-sm ${isGranted ? 'btn-success' : 'btn-secondary'}`}
                    >
                      {isGranted ? 'Active / Granted' : 'Revoked'}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* 2. Right to Data Portability */}
      <div className="card" style={{ marginBottom: '1.5rem' }}>
        <div className="card-header" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Download size={20} color="#1e40af" />
          <h3 style={{ fontSize: '1.15rem' }}>2. Right to Data Portability (Data Export)</h3>
        </div>

        <div style={{ padding: '1.5rem' }}>
          <p style={{ fontSize: '0.875rem', color: '#475569', marginBottom: '1rem' }}>
            Download a portable, machine-readable JSON copy of your entire user profile, verified KYC details, loan applications, and digital consent history stored on the JanSeva portal.
          </p>
          <button
            onClick={handleExportData}
            className="btn btn-primary btn-sm"
            disabled={exporting}
            style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}
          >
            <Download size={16} />
            <span>{exporting ? 'Preparing Archive...' : 'Download My Data Archive (JSON)'}</span>
          </button>
        </div>
      </div>

      {/* 3. Right to Erasure / Anonymization */}
      <div className="card" style={{ borderLeft: '4px solid #ef4444' }}>
        <div className="card-header" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Trash2 size={20} color="#dc2626" />
          <h3 style={{ fontSize: '1.15rem', color: '#dc2626' }}>3. Right to Erasure (Anonymization)</h3>
        </div>

        <div style={{ padding: '1.5rem' }}>
          <p style={{ fontSize: '0.875rem', color: '#475569', marginBottom: '1rem' }}>
            Under Section 12 of the DPDP Act 2023, you may request the permanent redaction of your personal identity information. Your legal name, phone number, and email will be purged and replaced with anonymous tokens.
          </p>
          <div style={{ backgroundColor: '#fef2f2', border: '1px solid #fee2e2', borderRadius: '6px', padding: '0.75rem 1rem', marginBottom: '1rem', display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
            <Lock size={18} color="#dc2626" style={{ flexShrink: 0 }} />
            <span style={{ fontSize: '0.825rem', color: '#991b1b' }}>
              <strong>Cryptographic Immutability Note:</strong> Past loan features and canonical blockchain hashes will remain mathematically preserved to satisfy regulatory anti-money-laundering (AML) audit mandates.
            </span>
          </div>
          <button
            onClick={() => setConfirmModal(true)}
            className="btn btn-danger btn-sm"
          >
            Request Personal Data Erasure
          </button>
        </div>
      </div>

      {/* Confirmation Modal */}
      {confirmModal && (
        <div style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(0,0,0,0.5)', display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 1000 }}>
          <div className="card" style={{ width: '100%', maxWidth: '480px', margin: '1rem' }}>
            <div className="card-header">
              <h3 style={{ fontSize: '1.15rem', color: '#dc2626' }}>Confirm Irreversible Erasure</h3>
            </div>
            <div style={{ padding: '1.5rem' }}>
              <p style={{ fontSize: '0.875rem', color: '#334155', marginBottom: '1rem' }}>
                Are you sure you want to permanently erase your personal identification details? You will be immediately logged out and will not be able to log in with this email again.
              </p>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.75rem' }}>
                <button onClick={() => setConfirmModal(false)} className="btn btn-secondary btn-sm" disabled={anonymizing}>
                  Cancel
                </button>
                <button onClick={handleAnonymize} className="btn btn-danger btn-sm" disabled={anonymizing}>
                  {anonymizing ? 'Erasing Data...' : 'Yes, Erase My Personal Data'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default PrivacyCenter;

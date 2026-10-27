import React, { useState, useEffect } from 'react';
import { kycApi } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { 
  ShieldCheck, 
  AlertCircle, 
  CheckCircle, 
  Clock, 
  XCircle, 
  Lock, 
  FileCheck, 
  Send,
  Users
} from 'lucide-react';

const KYCSubmission = () => {
  const { user } = useAuth();
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  // Form fields
  const [fullName, setFullName] = useState('');
  const [phone, setPhone] = useState('');
  const [nationalId, setNationalId] = useState('');

  // Officer pending queue
  const [pendingQueue, setPendingQueue] = useState([]);
  const [queueLoading, setQueueLoading] = useState(false);
  const [activeTab, setActiveTab] = useState(user?.role === 'BORROWER' ? 'my_kyc' : 'queue');

  const isOfficerOrAdmin = user?.role === 'ADMIN' || user?.role === 'LOAN_OFFICER';

  const fetchMyKYC = async () => {
    try {
      const data = await kycApi.getMyKYC();
      setProfile(data);
    } catch (err) {
      setProfile(null);
    } finally {
      setLoading(false);
    }
  };

  const fetchPendingQueue = async () => {
    if (!isOfficerOrAdmin) return;
    setQueueLoading(true);
    try {
      const data = await kycApi.getPending();
      setPendingQueue(data || []);
    } catch (err) {
      setPendingQueue([]);
    } finally {
      setQueueLoading(false);
    }
  };

  useEffect(() => {
    fetchMyKYC();
    if (isOfficerOrAdmin) {
      fetchPendingQueue();
    }
  }, [user]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');

    if (!fullName.trim() || !phone.trim() || !nationalId.trim()) {
      setError('Full name, 10-digit mobile number, and National ID (Aadhaar) are required.');
      return;
    }

    setSubmitting(true);
    try {
      const res = await kycApi.submitKYC({
        full_name: fullName.trim(),
        phone: phone.trim(),
        national_id: nationalId.trim(),
      });
      setProfile(res);
      setSuccess('KYC details submitted successfully. Under review by JanSeva verification officers.');
      setFullName('');
      setPhone('');
      setNationalId('');
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to submit KYC. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleVerify = async (profileId) => {
    try {
      await kycApi.verifyKYC(profileId);
      setSuccess(`Profile #${profileId} verified successfully.`);
      fetchPendingQueue();
    } catch (err) {
      setError(err.response?.data?.detail || 'Verification failed.');
    }
  };

  const handleReject = async (profileId) => {
    const reason = window.prompt('Please enter the rejection reason:');
    if (!reason) return;
    try {
      await kycApi.rejectKYC(profileId, reason);
      setSuccess(`Profile #${profileId} rejected.`);
      fetchPendingQueue();
    } catch (err) {
      setError(err.response?.data?.detail || 'Rejection failed.');
    }
  };

  return (
    <div className="container" style={{ padding: '2.5rem 1.25rem', maxWidth: '960px' }}>
      <div style={{ marginBottom: '2rem' }}>
        <h1 style={{ fontSize: '1.75rem', marginBottom: '0.35rem' }}>
          Customer Due Diligence & KYC Verification
        </h1>
        <p style={{ color: 'var(--color-text-muted)', fontSize: '0.925rem' }}>
          RBI Compliant digital identity verification. Personally identifiable information is encrypted with AES-256-GCM; National IDs are HMAC-hashed to preserve privacy.
        </p>
      </div>

      {isOfficerOrAdmin && (
        <div style={{ display: 'flex', gap: '1rem', marginBottom: '1.5rem', borderBottom: '1px solid #e2e8f0', paddingBottom: '0.75rem' }}>
          <button
            onClick={() => setActiveTab('my_kyc')}
            className={`btn btn-sm ${activeTab === 'my_kyc' ? 'btn-primary' : 'btn-secondary'}`}
          >
            My KYC Profile
          </button>
          <button
            onClick={() => setActiveTab('queue')}
            className={`btn btn-sm ${activeTab === 'queue' ? 'btn-primary' : 'btn-secondary'}`}
          >
            <Users size={16} style={{ marginRight: '6px' }} />
            Pending Verification Queue ({pendingQueue.length})
          </button>
        </div>
      )}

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

      {activeTab === 'my_kyc' && (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '1.5rem' }}>
          {/* Status Overview Card */}
          <div className="card">
            <div className="card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <ShieldCheck size={22} color="#1e40af" />
                <h3 style={{ fontSize: '1.15rem' }}>Identity Verification Status</h3>
              </div>
              <div>
                {profile?.kyc_status === 'VERIFIED' && (
                  <span className="badge badge-success" style={{ fontSize: '0.9rem', padding: '0.35rem 0.85rem' }}>
                    <CheckCircle size={14} style={{ marginRight: '5px' }} />
                    VERIFIED
                  </span>
                )}
                {profile?.kyc_status === 'PENDING' && (
                  <span className="badge badge-warning" style={{ fontSize: '0.9rem', padding: '0.35rem 0.85rem' }}>
                    <Clock size={14} style={{ marginRight: '5px' }} />
                    PENDING REVIEW
                  </span>
                )}
                {profile?.kyc_status === 'REJECTED' && (
                  <span className="badge badge-danger" style={{ fontSize: '0.9rem', padding: '0.35rem 0.85rem' }}>
                    <XCircle size={14} style={{ marginRight: '5px' }} />
                    REJECTED
                  </span>
                )}
                {!profile && !loading && (
                  <span className="badge badge-secondary" style={{ fontSize: '0.9rem', padding: '0.35rem 0.85rem' }}>
                    NOT SUBMITTED
                  </span>
                )}
              </div>
            </div>

            <div style={{ padding: '1.5rem' }}>
              {profile ? (
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '1.25rem' }}>
                  <div>
                    <label style={{ fontSize: '0.75rem', color: '#64748b', textTransform: 'uppercase', fontWeight: 600 }}>Borrower User ID</label>
                    <div style={{ fontSize: '1rem', fontWeight: 600 }}>#{profile.user_id}</div>
                  </div>
                  <div>
                    <label style={{ fontSize: '0.75rem', color: '#64748b', textTransform: 'uppercase', fontWeight: 600 }}>National ID Hash</label>
                    <div style={{ fontSize: '0.825rem', fontFamily: 'monospace', color: '#334155' }}>
                      {profile.national_id_hmac ? `${profile.national_id_hmac.slice(0, 16)}...` : 'N/A'}
                    </div>
                  </div>
                  <div>
                    <label style={{ fontSize: '0.75rem', color: '#64748b', textTransform: 'uppercase', fontWeight: 600 }}>Verified By Officer</label>
                    <div style={{ fontSize: '1rem', fontWeight: 500 }}>
                      {profile.kyc_verified_by ? `Officer #${profile.kyc_verified_by}` : 'Pending assignment'}
                    </div>
                  </div>
                  <div>
                    <label style={{ fontSize: '0.75rem', color: '#64748b', textTransform: 'uppercase', fontWeight: 600 }}>Verification Date</label>
                    <div style={{ fontSize: '0.925rem' }}>
                      {profile.kyc_verified_at ? new Date(profile.kyc_verified_at).toLocaleString() : 'Pending verification'}
                    </div>
                  </div>
                </div>
              ) : (
                <div style={{ textAlign: 'center', padding: '1.5rem 0', color: '#64748b' }}>
                  <AlertCircle size={36} color="#94a3b8" style={{ marginBottom: '0.5rem' }} />
                  <p>You have not yet submitted KYC details. Submit below to unlock loan applications.</p>
                </div>
              )}
            </div>
          </div>

          {/* Submission Form (Shown if not yet verified) */}
          {profile?.kyc_status !== 'VERIFIED' && (
            <div className="card">
              <div className="card-header">
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  <FileCheck size={20} color="#1e40af" />
                  <h3 style={{ fontSize: '1.15rem' }}>
                    {profile ? 'Update KYC Identification' : 'Submit New KYC Identification'}
                  </h3>
                </div>
              </div>

              <div style={{ padding: '1.5rem' }}>
                <form onSubmit={handleSubmit}>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '1.25rem', marginBottom: '1.25rem' }}>
                    <div className="form-group">
                      <label className="form-label" htmlFor="fullName">Full Legal Name (as per Govt ID) *</label>
                      <input
                        id="fullName"
                        type="text"
                        className="form-control"
                        placeholder="e.g. Ramesh Kumar Verma"
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                        required
                        disabled={submitting}
                      />
                    </div>

                    <div className="form-group">
                      <label className="form-label" htmlFor="phone">Mobile Phone (10 digits) *</label>
                      <input
                        id="phone"
                        type="tel"
                        className="form-control"
                        placeholder="e.g. 9876543210"
                        value={phone}
                        onChange={(e) => setPhone(e.target.value)}
                        required
                        disabled={submitting}
                      />
                    </div>

                    <div className="form-group">
                      <label className="form-label" htmlFor="nationalId">National Identity Number (Aadhaar / Voter ID) *</label>
                      <input
                        id="nationalId"
                        type="text"
                        className="form-control"
                        placeholder="e.g. 1234 5678 9012"
                        value={nationalId}
                        onChange={(e) => setNationalId(e.target.value)}
                        required
                        disabled={submitting}
                      />
                    </div>
                  </div>

                  <div style={{ backgroundColor: '#f8fafc', padding: '1rem', borderRadius: '8px', marginBottom: '1.25rem', display: 'flex', gap: '0.75rem', alignItems: 'center' }}>
                    <Lock size={20} color="#0284c7" style={{ flexShrink: 0 }} />
                    <span style={{ fontSize: '0.825rem', color: '#475569' }}>
                      <strong>Cryptographic Privacy Guarantee:</strong> Your raw National ID is processed through a server-side keyed HMAC-SHA256 function. Plaintext numbers are never recorded in application databases or smart contracts.
                    </span>
                  </div>

                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={submitting}
                    style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}
                  >
                    <Send size={16} />
                    <span>{submitting ? 'Submitting KYC...' : 'Submit for Verification'}</span>
                  </button>
                </form>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Officer / Admin Verification Queue */}
      {isOfficerOrAdmin && activeTab === 'queue' && (
        <div className="card">
          <div className="card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <Users size={20} color="#1e40af" />
              <h3 style={{ fontSize: '1.15rem' }}>Pending KYC Verification Queue</h3>
            </div>
            <button onClick={fetchPendingQueue} className="btn btn-sm btn-secondary" disabled={queueLoading}>
              Refresh Queue
            </button>
          </div>

          <div style={{ padding: '1.5rem' }}>
            {pendingQueue.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '2rem 0', color: '#64748b' }}>
                <CheckCircle size={36} color="#10b981" style={{ marginBottom: '0.5rem' }} />
                <p>No borrower KYC submissions currently awaiting review.</p>
              </div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table className="table" style={{ width: '100%' }}>
                  <thead>
                    <tr>
                      <th>Profile ID</th>
                      <th>Borrower User ID</th>
                      <th>Encrypted Phone</th>
                      <th>National ID HMAC</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pendingQueue.map((item) => (
                      <tr key={item.id}>
                        <td>#{item.id}</td>
                        <td>User #{item.user_id}</td>
                        <td style={{ fontSize: '0.75rem', fontFamily: 'monospace' }}>
                          {item.phone_encrypted ? `${item.phone_encrypted.slice(0, 14)}...` : 'Encrypted'}
                        </td>
                        <td style={{ fontSize: '0.75rem', fontFamily: 'monospace' }}>
                          {item.national_id_hmac ? `${item.national_id_hmac.slice(0, 16)}...` : 'N/A'}
                        </td>
                        <td>
                          <span className="badge badge-warning">{item.kyc_status}</span>
                        </td>
                        <td>
                          <div style={{ display: 'flex', gap: '0.5rem' }}>
                            <button
                              onClick={() => handleVerify(item.id)}
                              className="btn btn-sm btn-success"
                              title="Verify identity credentials"
                            >
                              Verify
                            </button>
                            <button
                              onClick={() => handleReject(item.id)}
                              className="btn btn-sm btn-danger"
                              title="Reject identity submission"
                            >
                              Reject
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};

export default KYCSubmission;

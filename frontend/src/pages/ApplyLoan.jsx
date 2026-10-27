import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { loanApi, kycApi, groupApi } from '../services/api';
import { 
  FilePlus, 
  IndianRupee, 
  User, 
  Briefcase, 
  ShieldCheck, 
  AlertCircle, 
  Info, 
  ArrowRight,
  Users
} from 'lucide-react';

const ApplyLoan = () => {
  const navigate = useNavigate();

  const [formData, setFormData] = useState({
    age: '',
    monthly_income: '',
    loan_amount: '',
    loan_duration_months: '12',
    purpose: 'Business Expansion',
    employment_type: 'Self-Employed',
    group_id: '',
  });

  const [kycProfile, setKycProfile] = useState(null);
  const [kycLoading, setKycLoading] = useState(true);
  const [userGroups, setUserGroups] = useState([]);
  const [errors, setErrors] = useState({});
  const [loading, setLoading] = useState(false);
  const [serverError, setServerError] = useState('');

  // Fetch borrower KYC status and groups on mount
  useEffect(() => {
    const fetchStatus = async () => {
      try {
        const profile = await kycApi.getMyKYC();
        setKycProfile(profile);
      } catch (err) {
        // If error fetching KYC, user might not have submitted yet
        setKycProfile({ kyc_status: 'NONE' });
      } finally {
        setKycLoading(false);
      }

      try {
        const groups = await groupApi.listGroups();
        setUserGroups(groups || []);
      } catch (err) {
        setUserGroups([]);
      }
    };
    fetchStatus();
  }, []);

  const validate = () => {
    const newErrors = {};

    // 1. Age
    const ageNum = parseInt(formData.age, 10);
    if (!formData.age || isNaN(ageNum)) {
      newErrors.age = 'Age is required';
    } else if (ageNum < 18 || ageNum > 100) {
      newErrors.age = 'Borrower age must be between 18 and 100 years';
    }

    // 2. Monthly Income
    const incomeNum = parseFloat(formData.monthly_income);
    if (!formData.monthly_income || isNaN(incomeNum)) {
      newErrors.monthly_income = 'Monthly income is required';
    } else if (incomeNum <= 0) {
      newErrors.monthly_income = 'Income must be greater than ₹0';
    }

    // 3. Loan Amount
    const amountNum = parseFloat(formData.loan_amount);
    if (!formData.loan_amount || isNaN(amountNum)) {
      newErrors.loan_amount = 'Loan amount is required';
    } else if (amountNum <= 0) {
      newErrors.loan_amount = 'Loan amount must be greater than ₹0';
    }

    // 4. Loan Duration
    const durationNum = parseInt(formData.loan_duration_months, 10);
    if (!formData.loan_duration_months || isNaN(durationNum) || durationNum <= 0) {
      newErrors.loan_duration_months = 'Please select a valid duration';
    }

    // 5. Purpose
    if (!formData.purpose || formData.purpose.trim().length < 2) {
      newErrors.purpose = 'Loan purpose is required';
    }

    // 6. Employment Type
    if (!formData.employment_type) {
      newErrors.employment_type = 'Employment type is required';
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleChange = (e) => {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
    if (errors[name]) {
      setErrors((prev) => ({ ...prev, [name]: '' }));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setServerError('');

    if (!validate()) return;

    // Construct payload strictly matching updated LoanApplicationCreate schema
    const payload = {
      age: parseInt(formData.age, 10),
      monthly_income: parseFloat(formData.monthly_income),
      loan_amount: parseFloat(formData.loan_amount),
      loan_duration_months: parseInt(formData.loan_duration_months, 10),
      purpose: formData.purpose.trim(),
      employment_type: formData.employment_type,
      group_id: formData.group_id ? parseInt(formData.group_id, 10) : null,
    };

    setLoading(true);
    try {
      const response = await loanApi.createLoan(payload);
      if (response && response.id) {
        navigate(`/applications/${response.id}`);
      }
    } catch (err) {
      const message =
        err.response?.data?.detail ||
        'Failed to submit loan application. Please check KYC status and server connectivity.';
      setServerError(message);
    } finally {
      setLoading(false);
    }
  };

  const isKycVerified = kycProfile && kycProfile.kyc_status === 'VERIFIED';

  return (
    <div className="container" style={{ padding: '2.5rem 1.25rem', maxWidth: '860px' }}>
      <div style={{ marginBottom: '2rem' }}>
        <h1 style={{ fontSize: '1.75rem', marginBottom: '0.35rem' }}>
          Microfinance Loan Application Form
        </h1>
        <p style={{ color: 'var(--color-text-muted)', fontSize: '0.925rem' }}>
          Submit your loan details below. To prevent bias and fraud, historical credit scores and default metrics are computed automatically by the server from verified institutional records.
        </p>
      </div>

      {/* KYC Verification Status Banner */}
      {!kycLoading && !isKycVerified && (
        <div className="alert alert-warning" style={{ marginBottom: '1.5rem', display: 'flex', gap: '0.75rem', alignItems: 'center' }}>
          <AlertCircle size={22} style={{ flexShrink: 0 }} />
          <div style={{ flex: 1 }}>
            <strong>Identity Verification Required:</strong> Your KYC status is currently{' '}
            <span className="badge badge-warning">{kycProfile?.kyc_status || 'NOT SUBMITTED'}</span>.
            Under RBI microfinance guidelines, loan applications require a VERIFIED KYC profile.
          </div>
        </div>
      )}

      {serverError && (
        <div className="alert alert-danger" role="alert">
          <AlertCircle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
          <div>{serverError}</div>
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate>
        {/* Section 1: Borrower Profile */}
        <div className="card" style={{ marginBottom: '1.5rem' }}>
          <div className="card-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <User size={20} color="#1e40af" />
              <h3 style={{ fontSize: '1.15rem' }}>1. Personal & Demographic Details</h3>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '1.25rem' }}>
            {/* Age */}
            <div className="form-group">
              <label className="form-label" htmlFor="age">
                Borrower Age (Years) *
                <span className="form-hint">18 – 100</span>
              </label>
              <input
                id="age"
                name="age"
                type="number"
                min="18"
                max="100"
                className={`form-control ${errors.age ? 'is-invalid' : ''}`}
                placeholder="e.g. 35"
                value={formData.age}
                onChange={handleChange}
                disabled={loading}
              />
              {errors.age && <div className="invalid-feedback">{errors.age}</div>}
            </div>

            {/* Employment Type */}
            <div className="form-group">
              <label className="form-label" htmlFor="employment_type">
                Employment Category *
              </label>
              <select
                id="employment_type"
                name="employment_type"
                className={`form-control ${errors.employment_type ? 'is-invalid' : ''}`}
                value={formData.employment_type}
                onChange={handleChange}
                disabled={loading}
              >
                <option value="Self-Employed">Self-Employed (Shopkeeper, Artisan, Farmer)</option>
                <option value="Salaried">Salaried (Regular Monthly Wage)</option>
                <option value="Daily Wage">Daily Wage (Construction, Agriculture)</option>
                <option value="Informal/Gig">Informal / Gig Worker</option>
                <option value="Unemployed">Unemployed / Occasional</option>
              </select>
              {errors.employment_type && (
                <div className="invalid-feedback">{errors.employment_type}</div>
              )}
            </div>
          </div>
        </div>

        {/* Section 2: Loan Requirements & Purpose */}
        <div className="card" style={{ marginBottom: '1.5rem' }}>
          <div className="card-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <IndianRupee size={20} color="#1e40af" />
              <h3 style={{ fontSize: '1.15rem' }}>2. Loan Parameters & Purpose</h3>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '1.25rem' }}>
            {/* Loan Amount */}
            <div className="form-group">
              <label className="form-label" htmlFor="loan_amount">
                Requested Loan Amount (₹ INR) *
              </label>
              <input
                id="loan_amount"
                name="loan_amount"
                type="number"
                step="500"
                min="1000"
                className={`form-control ${errors.loan_amount ? 'is-invalid' : ''}`}
                placeholder="e.g. 50000"
                value={formData.loan_amount}
                onChange={handleChange}
                disabled={loading}
              />
              {errors.loan_amount && <div className="invalid-feedback">{errors.loan_amount}</div>}
            </div>

            {/* Monthly Income */}
            <div className="form-group">
              <label className="form-label" htmlFor="monthly_income">
                Monthly Net Income (₹ INR) *
              </label>
              <input
                id="monthly_income"
                name="monthly_income"
                type="number"
                step="500"
                min="500"
                className={`form-control ${errors.monthly_income ? 'is-invalid' : ''}`}
                placeholder="e.g. 25000"
                value={formData.monthly_income}
                onChange={handleChange}
                disabled={loading}
              />
              {errors.monthly_income && (
                <div className="invalid-feedback">{errors.monthly_income}</div>
              )}
            </div>

            {/* Loan Duration */}
            <div className="form-group">
              <label className="form-label" htmlFor="loan_duration_months">
                Repayment Tenure (Months) *
              </label>
              <select
                id="loan_duration_months"
                name="loan_duration_months"
                className={`form-control ${errors.loan_duration_months ? 'is-invalid' : ''}`}
                value={formData.loan_duration_months}
                onChange={handleChange}
                disabled={loading}
              >
                <option value="3">3 Months</option>
                <option value="6">6 Months</option>
                <option value="12">12 Months (1 Year)</option>
                <option value="18">18 Months (1.5 Years)</option>
                <option value="24">24 Months (2 Years)</option>
                <option value="36">36 Months (3 Years)</option>
              </select>
              {errors.loan_duration_months && (
                <div className="invalid-feedback">{errors.loan_duration_months}</div>
              )}
            </div>

            {/* Loan Purpose */}
            <div className="form-group">
              <label className="form-label" htmlFor="purpose">
                Loan Purpose *
              </label>
              <select
                id="purpose"
                name="purpose"
                className={`form-control ${errors.purpose ? 'is-invalid' : ''}`}
                value={formData.purpose}
                onChange={handleChange}
                disabled={loading}
              >
                <option value="Business Expansion">Business Expansion / Working Capital</option>
                <option value="Agricultural Equipment">Agricultural Equipment & Inputs</option>
                <option value="Livestock Purchase">Livestock / Dairy Farming</option>
                <option value="Home Improvement">Home Improvement / Sanitation</option>
                <option value="Education Expenses">Vocational / Children Education</option>
                <option value="Emergency Medical">Emergency Medical Needs</option>
              </select>
              {errors.purpose && (
                <div className="invalid-feedback">{errors.purpose}</div>
              )}
            </div>

            {/* Group Lending Linkage */}
            <div className="form-group">
              <label className="form-label" htmlFor="group_id">
                Peer Lending Group (Optional)
                <span className="form-hint">Joint liability group</span>
              </label>
              <select
                id="group_id"
                name="group_id"
                className="form-control"
                value={formData.group_id}
                onChange={handleChange}
                disabled={loading}
              >
                <option value="">Individual Loan (No Group)</option>
                {userGroups.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name} (Group #{g.id})
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {/* Section 3: Authoritative Verification Information */}
        <div className="card" style={{ marginBottom: '2rem', backgroundColor: '#f8fafc', borderColor: '#cbd5e1' }}>
          <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'flex-start' }}>
            <ShieldCheck size={24} color="#059669" style={{ flexShrink: 0, marginTop: '2px' }} />
            <div>
              <h4 style={{ fontSize: '0.975rem', marginBottom: '0.35rem', color: '#0f172a' }}>
                Automated Credit History & Invariant Safeguards
              </h4>
              <p style={{ fontSize: '0.875rem', color: '#475569', lineHeight: 1.5, margin: 0 }}>
                To maintain regulatory compliance and eliminate self-reported bias, credit scores, existing loan obligations, past default histories, and inquiry velocities are securely derived by the platform server across all institutional records.
              </p>
            </div>
          </div>
        </div>

        {/* Submit Button */}
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '1rem' }}>
          <button
            type="button"
            className="btn btn-secondary btn-lg"
            onClick={() => navigate('/dashboard')}
            disabled={loading}
          >
            Cancel
          </button>

          <button
            type="submit"
            className="btn btn-primary btn-lg"
            disabled={loading || (!kycLoading && !isKycVerified)}
            title={!isKycVerified ? "Complete KYC verification first" : "Submit Loan"}
          >
            {loading ? (
              <>
                <span className="spinner"></span>
                <span>Evaluating Loan...</span>
              </>
            ) : (
              <>
                <span>Submit Loan Application</span>
                <ArrowRight size={18} />
              </>
            )}
          </button>
        </div>
      </form>
    </div>
  );
};

export default ApplyLoan;

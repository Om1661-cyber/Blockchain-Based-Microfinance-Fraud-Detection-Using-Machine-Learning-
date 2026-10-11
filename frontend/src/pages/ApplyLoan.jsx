import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { loanApi } from '../services/api';
import { 
  FilePlus, 
  IndianRupee, 
  User, 
  Briefcase, 
  CreditCard, 
  AlertCircle, 
  Info, 
  ArrowRight,
  HelpCircle
} from 'lucide-react';

const ApplyLoan = () => {
  const navigate = useNavigate();

  const [formData, setFormData] = useState({
    age: '',
    monthly_income: '',
    loan_amount: '',
    loan_duration_months: '12',
    employment_type: 'Self-Employed',
    existing_loans: '0',
    previous_defaults: '0',
    credit_score: '650',
    recent_applications: '0',
    repayment_history: 'Good',
  });

  const [errors, setErrors] = useState({});
  const [loading, setLoading] = useState(false);
  const [serverError, setServerError] = useState('');
  const [scaffoldNotice, setScaffoldNotice] = useState(null);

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

    // 5. Employment Type
    if (!formData.employment_type) {
      newErrors.employment_type = 'Employment type is required';
    }

    // 6. Existing Loans
    const existingNum = parseInt(formData.existing_loans, 10);
    if (formData.existing_loans === '' || isNaN(existingNum) || existingNum < 0) {
      newErrors.existing_loans = 'Must be 0 or greater';
    }

    // 7. Previous Defaults
    const defaultsNum = parseInt(formData.previous_defaults, 10);
    if (formData.previous_defaults === '' || isNaN(defaultsNum) || defaultsNum < 0) {
      newErrors.previous_defaults = 'Must be 0 or greater';
    }

    // 8. Credit Score
    const creditNum = parseInt(formData.credit_score, 10);
    if (!formData.credit_score || isNaN(creditNum)) {
      newErrors.credit_score = 'Credit score is required';
    } else if (creditNum < 300 || creditNum > 850) {
      newErrors.credit_score = 'Credit score must range between 300 and 850';
    }

    // 9. Recent Applications
    const recentNum = parseInt(formData.recent_applications, 10);
    if (formData.recent_applications === '' || isNaN(recentNum) || recentNum < 0) {
      newErrors.recent_applications = 'Must be 0 or greater';
    }

    // 10. Repayment History
    if (!formData.repayment_history) {
      newErrors.repayment_history = 'Repayment history is required';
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
    setScaffoldNotice(null);

    if (!validate()) return;

    // Construct payload strictly matching LoanApplicationCreate schema
    const payload = {
      age: parseInt(formData.age, 10),
      monthly_income: parseFloat(formData.monthly_income),
      loan_amount: parseFloat(formData.loan_amount),
      loan_duration_months: parseInt(formData.loan_duration_months, 10),
      employment_type: formData.employment_type,
      existing_loans: parseInt(formData.existing_loans, 10),
      previous_defaults: parseInt(formData.previous_defaults, 10),
      credit_score: parseInt(formData.credit_score, 10),
      recent_applications: parseInt(formData.recent_applications, 10),
      repayment_history: formData.repayment_history,
    };

    setLoading(true);
    try {
      const response = await loanApi.createLoan(payload);

      // Check if backend returned a real persisted loan
      if (response && response.id) {
        navigate(`/applications/${response.id}`);
      } else {
        // Backend returned scaffolding (Phase 7 dependency)
        setScaffoldNotice(
          response?.message ||
            'Loan request received by API gateway. Database persistence and automated ML risk scoring will become active upon completion of Phase 7.'
        );
      }
    } catch (err) {
      const message =
        err.response?.data?.detail ||
        'Failed to submit loan application. Please check server connectivity and try again.';
      setServerError(message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="container" style={{ padding: '2.5rem 1.25rem', maxWidth: '860px' }}>
      <div style={{ marginBottom: '2rem' }}>
        <h1 style={{ fontSize: '1.75rem', marginBottom: '0.35rem' }}>
          Microfinance Loan Application Form
        </h1>
        <p style={{ color: 'var(--color-text-muted)', fontSize: '0.925rem' }}>
          Please complete all financial and credit details below. Our automated machine learning risk system will evaluate your application once processed.
        </p>
      </div>

      {serverError && (
        <div className="alert alert-danger" role="alert">
          <AlertCircle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
          <div>{serverError}</div>
        </div>
      )}

      {scaffoldNotice && (
        <div className="alert alert-info" role="status">
          <Info size={20} style={{ flexShrink: 0, marginTop: '2px' }} />
          <div>
            <strong>Phase 7 Backend Dependency Status:</strong> {scaffoldNotice}
            <div style={{ marginTop: '0.5rem', fontSize: '0.825rem', color: '#1e3a8a' }}>
              Your loan application form data has been verified on the frontend and transmitted to <code>POST /api/loans/</code>. The Phase 7 backend implementation will save this record to PostgreSQL and run the Phase 3 ML fraud detection pipeline.
            </div>
          </div>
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
                <option value="Unemployed">Unemployed / Seeking Work</option>
              </select>
              {errors.employment_type && (
                <div className="invalid-feedback">{errors.employment_type}</div>
              )}
            </div>
          </div>
        </div>

        {/* Section 2: Loan Requirements */}
        <div className="card" style={{ marginBottom: '1.5rem' }}>
          <div className="card-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <IndianRupee size={20} color="#1e40af" />
              <h3 style={{ fontSize: '1.15rem' }}>2. Loan Request & Monthly Income</h3>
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
          </div>
        </div>

        {/* Section 3: Credit & Repayment Background */}
        <div className="card" style={{ marginBottom: '2rem' }}>
          <div className="card-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <CreditCard size={20} color="#1e40af" />
              <h3 style={{ fontSize: '1.15rem' }}>3. Credit History & Debt Profile</h3>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '1.25rem' }}>
            {/* Credit Score */}
            <div className="form-group">
              <label className="form-label" htmlFor="credit_score">
                CIBIL / Credit Score *
                <span className="form-hint">300 – 850</span>
              </label>
              <input
                id="credit_score"
                name="credit_score"
                type="number"
                min="300"
                max="850"
                className={`form-control ${errors.credit_score ? 'is-invalid' : ''}`}
                placeholder="e.g. 680"
                value={formData.credit_score}
                onChange={handleChange}
                disabled={loading}
              />
              {errors.credit_score && (
                <div className="invalid-feedback">{errors.credit_score}</div>
              )}
            </div>

            {/* Repayment History */}
            <div className="form-group">
              <label className="form-label" htmlFor="repayment_history">
                Past Repayment Track Record *
              </label>
              <select
                id="repayment_history"
                name="repayment_history"
                className={`form-control ${errors.repayment_history ? 'is-invalid' : ''}`}
                value={formData.repayment_history}
                onChange={handleChange}
                disabled={loading}
              >
                <option value="Excellent">Excellent (Always Paid on Time)</option>
                <option value="Good">Good (Occasional Minor Delay)</option>
                <option value="Fair">Fair (Several Delays)</option>
                <option value="Poor">Poor (Frequent Late Payments)</option>
                <option value="Critical">Critical (History of Default / NPA)</option>
              </select>
              {errors.repayment_history && (
                <div className="invalid-feedback">{errors.repayment_history}</div>
              )}
            </div>

            {/* Existing Loans */}
            <div className="form-group">
              <label className="form-label" htmlFor="existing_loans">
                Active Loans with Other MFIs *
                <span className="form-hint">Number of active loans</span>
              </label>
              <input
                id="existing_loans"
                name="existing_loans"
                type="number"
                min="0"
                className={`form-control ${errors.existing_loans ? 'is-invalid' : ''}`}
                placeholder="0"
                value={formData.existing_loans}
                onChange={handleChange}
                disabled={loading}
              />
              {errors.existing_loans && (
                <div className="invalid-feedback">{errors.existing_loans}</div>
              )}
            </div>

            {/* Previous Defaults */}
            <div className="form-group">
              <label className="form-label" htmlFor="previous_defaults">
                Past Default Count *
                <span className="form-hint">Defaulted accounts</span>
              </label>
              <input
                id="previous_defaults"
                name="previous_defaults"
                type="number"
                min="0"
                className={`form-control ${errors.previous_defaults ? 'is-invalid' : ''}`}
                placeholder="0"
                value={formData.previous_defaults}
                onChange={handleChange}
                disabled={loading}
              />
              {errors.previous_defaults && (
                <div className="invalid-feedback">{errors.previous_defaults}</div>
              )}
            </div>

            {/* Recent Applications */}
            <div className="form-group">
              <label className="form-label" htmlFor="recent_applications">
                Inquiries in Past 90 Days *
                <span className="form-hint">Recent loan inquiries</span>
              </label>
              <input
                id="recent_applications"
                name="recent_applications"
                type="number"
                min="0"
                className={`form-control ${errors.recent_applications ? 'is-invalid' : ''}`}
                placeholder="0"
                value={formData.recent_applications}
                onChange={handleChange}
                disabled={loading}
              />
              {errors.recent_applications && (
                <div className="invalid-feedback">{errors.recent_applications}</div>
              )}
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
            disabled={loading}
          >
            {loading ? (
              <>
                <span className="spinner"></span>
                <span>Transmitting Application...</span>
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

import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request Interceptor: Attach JWT Bearer token if present
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response Interceptor: Handle session expiration (401)
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response && error.response.status === 401) {
      // Clear expired credentials from localStorage
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      // If not already on /login or /register, redirect to login
      if (
        !window.location.pathname.includes('/login') &&
        !window.location.pathname.includes('/register')
      ) {
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);

// Authentication Endpoints (Phase 5)
export const authApi = {
  register: async (userData) => {
    const response = await api.post('/api/auth/register', userData);
    return response.data;
  },
  login: async (credentials) => {
    const response = await api.post('/api/auth/login', credentials);
    return response.data;
  },
  getMe: async () => {
    const response = await api.get('/api/auth/me');
    return response.data;
  },
};

// Loan Application Endpoints (Scaffolded Phase 6/7)
export const loanApi = {
  createLoan: async (loanData) => {
    const response = await api.post('/api/loans/', loanData);
    return response.data;
  },
  getLoans: async () => {
    const response = await api.get('/api/loans/');
    return response.data;
  },
  getLoanById: async (id) => {
    const response = await api.get(`/api/loans/${id}`);
    return response.data;
  },
};

// Fraud Prediction Endpoints
export const fraudApi = {
  getPrediction: async (loanId) => {
    const response = await api.get(`/api/fraud/${loanId}`);
    return response.data;
  },
  getExplanation: async (loanId) => {
    const response = await api.get(`/api/fraud/${loanId}/explain`);
    return response.data;
  },
};

// Admin Management Endpoints
export const adminApi = {
  getMetrics: async () => {
    const response = await api.get('/api/admin/metrics');
    return response.data;
  },
  updateLoanDecision: async (loanId, decisionData) => {
    const response = await api.patch(`/api/admin/loans/${loanId}/decision`, decisionData);
    return response.data;
  },
};

// Wallet ownership proof endpoints. No private key is ever sent to the backend.
export const walletApi = {
  createChallenge: async () => {
    const response = await api.post('/api/wallet/challenge');
    return response.data;
  },
  linkWallet: async (payload) => {
    const response = await api.post('/api/wallet/link', payload);
    return response.data;
  },
};

// Blockchain Audit & Verification Endpoints
export const blockchainApi = {
  getStatus: async () => {
    const response = await api.get('/api/blockchain/status');
    return response.data;
  },
  getRecord: async (loanId) => {
    const response = await api.get(`/api/blockchain/${loanId}`);
    return response.data;
  },
  verifyRecord: async (loanId) => {
    const response = await api.get(`/api/blockchain/verify/${loanId}`);
    return response.data;
  },
  registerRecord: async (loanId) => {
    const response = await api.post(`/api/blockchain/register/${loanId}`);
    return response.data;
  },
  getConsentMessage: async (loanId) => {
    const response = await api.get(`/api/blockchain/consent-message/${loanId}`);
    return response.data;
  },
  submitConsent: async (loanId, payload) => {
    const response = await api.post(`/api/blockchain/consent/${loanId}`, payload);
    return response.data;
  },
  getReconciliationStatus: async () => {
    const response = await api.get('/api/blockchain/reconciliation/status');
    return response.data;
  },
};

// KYC Identity Verification Endpoints
export const kycApi = {
  submitKYC: async (kycData) => {
    const response = await api.post('/api/kyc/', kycData);
    return response.data;
  },
  getMyKYC: async () => {
    const response = await api.get('/api/kyc/me');
    return response.data;
  },
  getPending: async () => {
    const response = await api.get('/api/kyc/pending');
    return response.data;
  },
  verifyKYC: async (profileId) => {
    const response = await api.patch(`/api/kyc/${profileId}/verify`);
    return response.data;
  },
  rejectKYC: async (profileId, reason) => {
    const response = await api.patch(`/api/kyc/${profileId}/reject`, { reason });
    return response.data;
  },
};

// Privacy & DPDP Act Endpoints
export const privacyApi = {
  recordConsent: async (consentType, granted = true) => {
    const response = await api.post('/api/privacy/consent', { consent_type: consentType, granted });
    return response.data;
  },
  getConsents: async () => {
    const response = await api.get('/api/privacy/consents');
    return response.data;
  },
  exportData: async () => {
    const response = await api.get('/api/privacy/export');
    return response.data;
  },
  anonymize: async () => {
    const response = await api.post('/api/privacy/anonymize');
    return response.data;
  },
};

// Audit Trail Endpoints
export const auditApi = {
  getLogs: async (page = 1, pageSize = 20, action = null) => {
    const params = { page, page_size: pageSize };
    if (action) params.action = action;
    const response = await api.get('/api/audit/', { params });
    return response.data;
  },
};

// Group Lending Endpoints
export const groupApi = {
  createGroup: async (groupData) => {
    const response = await api.post('/api/groups/', groupData);
    return response.data;
  },
  addMember: async (groupId, userId) => {
    const response = await api.post(`/api/groups/${groupId}/members`, { user_id: userId });
    return response.data;
  },
  getGroup: async (groupId) => {
    const response = await api.get(`/api/groups/${groupId}`);
    return response.data;
  },
  listGroups: async () => {
    const response = await api.get('/api/groups/');
    return response.data;
  },
};

export default api;


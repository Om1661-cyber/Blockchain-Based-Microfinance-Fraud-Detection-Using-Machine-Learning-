import React from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import Navbar from './components/Navbar';
import ProtectedRoute from './components/ProtectedRoute';

// Pages
import Login from './pages/Login';
import Register from './pages/Register';
import Dashboard from './pages/Dashboard';
import ApplyLoan from './pages/ApplyLoan';
import Applications from './pages/Applications';
import ApplicationDetails from './pages/ApplicationDetails';
import KYCSubmission from './pages/KYCSubmission';
import ReviewerQueue from './pages/ReviewerQueue';
import PrivacyCenter from './pages/PrivacyCenter';
import AuditLogViewer from './pages/AuditLogViewer';

function App() {
  return (
    <Router>
      <AuthProvider>
        <div style={{ display: 'flex', flexDirection: 'column', minHeight: '100vh' }}>
          <Navbar />
          
          <main style={{ flex: '1 0 auto' }}>
            <Routes>
              {/* Public Routes */}
              <Route path="/login" element={<Login />} />
              <Route path="/register" element={<Register />} />

              {/* Protected Routes */}
              <Route
                path="/dashboard"
                element={
                  <ProtectedRoute>
                    <Dashboard />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/apply-loan"
                element={
                  <ProtectedRoute allowedRoles={['BORROWER', 'ADMIN']}>
                    <ApplyLoan />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/applications"
                element={
                  <ProtectedRoute>
                    <Applications />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/applications/:id"
                element={
                  <ProtectedRoute>
                    <ApplicationDetails />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/kyc"
                element={
                  <ProtectedRoute>
                    <KYCSubmission />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/reviewer-queue"
                element={
                  <ProtectedRoute allowedRoles={['ADMIN', 'LOAN_OFFICER']}>
                    <ReviewerQueue />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/privacy"
                element={
                  <ProtectedRoute>
                    <PrivacyCenter />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/audit-logs"
                element={
                  <ProtectedRoute allowedRoles={['ADMIN', 'AUDITOR', 'REGULATOR']}>
                    <AuditLogViewer />
                  </ProtectedRoute>
                }
              />

              {/* Root & Fallback Redirects */}
              <Route path="/" element={<Navigate to="/dashboard" replace />} />
              <Route path="*" element={<Navigate to="/dashboard" replace />} />
            </Routes>
          </main>

          <footer className="footer">
            <div className="container">
              <p>
                &copy; {new Date().getFullYear()} JanSeva Microfinance Portal. All rights reserved.
              </p>
              <p style={{ marginTop: '0.25rem', fontSize: '0.75rem', color: '#94a3b8' }}>
                Secure Lending &bull; Machine Learning Fraud Prevention &bull; Blockchain Audit Trail
              </p>
            </div>
          </footer>
        </div>
      </AuthProvider>
    </Router>
  );
}

export default App;

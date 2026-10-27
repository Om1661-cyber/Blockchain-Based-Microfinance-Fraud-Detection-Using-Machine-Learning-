import React from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { 
  Building2, 
  LayoutDashboard, 
  FilePlus, 
  FileText, 
  LogOut, 
  User as UserIcon,
  LogIn,
  UserPlus
} from 'lucide-react';
import WalletConnect from './WalletConnect';

const Navbar = () => {
  const { user, isAuthenticated, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <nav className="navbar">
      <div className="container navbar-inner">
        {/* Brand / Logo */}
        <Link to={isAuthenticated ? "/dashboard" : "/login"} className="navbar-brand">
          <div className="brand-icon-box">
            <Building2 size={22} />
          </div>
          <div>
            <span style={{ letterSpacing: '-0.02em' }}>JanSeva Microfinance</span>
            <div style={{ fontSize: '0.685rem', color: '#64748b', fontWeight: 500, marginTop: '-2px' }}>
              Microfinance Loan & Risk Verification
            </div>
          </div>
        </Link>

        {/* Navigation Links */}
        <div className="navbar-nav">
          {isAuthenticated ? (
            <>
              <NavLink 
                to="/dashboard" 
                className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
              >
                <LayoutDashboard size={17} />
                <span>Dashboard</span>
              </NavLink>

              {user?.role !== 'ADMIN' && (
                <NavLink 
                  to="/apply-loan" 
                  className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                >
                  <FilePlus size={17} />
                  <span>Apply for Loan</span>
                </NavLink>
              )}

              <NavLink 
                to="/applications" 
                className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
              >
                <FileText size={17} />
                <span>{user?.role === 'ADMIN' ? 'Review Applications' : 'My Applications'}</span>
              </NavLink>

              <WalletConnect />

              {/* User Profile Badge */}
              <div className="user-badge">
                <UserIcon size={15} color="#1e40af" />
                <span>{user?.name || (user?.role === 'ADMIN' ? 'Administrator' : 'Borrower')}</span>
                <span className="role-pill">{user?.role || 'BORROWER'}</span>
              </div>

              {/* Logout Button */}
              <button 
                onClick={handleLogout} 
                className="btn btn-secondary btn-sm"
                title="Sign out of your account"
              >
                <LogOut size={15} />
                <span>Logout</span>
              </button>
            </>
          ) : (
            <>
              <NavLink 
                to="/login" 
                className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
              >
                <LogIn size={17} />
                <span>Login</span>
              </NavLink>

              <NavLink 
                to="/register" 
                className="btn btn-primary btn-sm"
              >
                <UserPlus size={16} />
                <span>Register</span>
              </NavLink>
            </>
          )}
        </div>
      </div>
    </nav>
  );
};

export default Navbar;

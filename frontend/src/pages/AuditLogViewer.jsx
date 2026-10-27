import React, { useState, useEffect } from 'react';
import { auditApi } from '../services/api';
import {
  ShieldAlert,
  Search,
  Filter,
  Clock,
  User,
  FileText,
  Globe,
  RefreshCw,
  AlertCircle
} from 'lucide-react';

const AuditLogViewer = () => {
  const [logs, setLogs] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(15);
  const [actionFilter, setActionFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const fetchLogs = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await auditApi.getLogs(page, pageSize, actionFilter || null);
      setLogs(data.items || []);
      setTotal(data.total || 0);
    } catch (err) {
      setError('Failed to fetch system audit logs. Permission denied or server error.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLogs();
  }, [page, pageSize, actionFilter]);

  const totalPages = Math.ceil(total / pageSize) || 1;

  return (
    <div className="container" style={{ padding: '2.5rem 1.25rem', maxWidth: '1100px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '2rem', flexWrap: 'wrap', gap: '1rem' }}>
        <div>
          <h1 style={{ fontSize: '1.75rem', marginBottom: '0.35rem' }}>
            System Audit & Regulatory Compliance Log
          </h1>
          <p style={{ color: 'var(--color-text-muted)', fontSize: '0.925rem' }}>
            Immutable append-only record of security events, administrative decisions, KYC actions, and user consent modifications.
          </p>
        </div>

        <button onClick={fetchLogs} className="btn btn-secondary btn-sm" disabled={loading}>
          <RefreshCw size={15} style={{ marginRight: '6px' }} />
          Refresh Logs
        </button>
      </div>

      {error && (
        <div className="alert alert-danger" style={{ marginBottom: '1.5rem' }}>
          <AlertCircle size={20} />
          <div>{error}</div>
        </div>
      )}

      {/* Filter Bar */}
      <div className="card" style={{ marginBottom: '1.5rem', padding: '1rem 1.25rem' }}>
        <div style={{ display: 'flex', gap: '1rem', alignItems: 'center', flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Filter size={18} color="#64748b" />
            <span style={{ fontSize: '0.875rem', fontWeight: 600 }}>Filter Action:</span>
          </div>

          <select
            className="form-control"
            style={{ width: 'auto', minWidth: '220px' }}
            value={actionFilter}
            onChange={(e) => {
              setActionFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Actions ({total} total)</option>
            <option value="LOAN_SUBMITTED">LOAN_SUBMITTED</option>
            <option value="ADMIN_APPROVED">ADMIN_APPROVED</option>
            <option value="ADMIN_REJECTED">ADMIN_REJECTED</option>
            <option value="KYC_SUBMITTED">KYC_SUBMITTED</option>
            <option value="KYC_VERIFIED">KYC_VERIFIED</option>
            <option value="KYC_REJECTED">KYC_REJECTED</option>
            <option value="USER_ANONYMIZED">USER_ANONYMIZED</option>
            <option value="USER_LOGIN">USER_LOGIN</option>
          </select>
        </div>
      </div>

      {/* Table Card */}
      <div className="card">
        <div style={{ padding: '1rem 1.25rem', overflowX: 'auto' }}>
          {loading ? (
            <div style={{ display: 'flex', justifyContent: 'center', padding: '3rem 0' }}>
              <div className="spinner spinner-primary"></div>
            </div>
          ) : logs.length === 0 ? (
            <div style={{ textAlign: 'center', padding: '3rem 0', color: '#64748b' }}>
              <p>No audit entries match the current filter.</p>
            </div>
          ) : (
            <table className="table" style={{ width: '100%', fontSize: '0.875rem' }}>
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Action</th>
                  <th>Actor</th>
                  <th>Loan Ref</th>
                  <th>IP / User-Agent</th>
                  <th>Event Description</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((log) => (
                  <tr key={log.id}>
                    <td style={{ whiteSpace: 'nowrap', color: '#64748b', fontSize: '0.8rem' }}>
                      {new Date(log.timestamp).toLocaleString()}
                    </td>
                    <td>
                      <span className="badge badge-secondary" style={{ fontFamily: 'monospace' }}>
                        {log.action}
                      </span>
                    </td>
                    <td>
                      {log.user_id ? (
                        <span style={{ fontWeight: 600 }}>User #{log.user_id}</span>
                      ) : (
                        <span style={{ color: '#94a3b8' }}>System</span>
                      )}
                    </td>
                    <td>
                      {log.loan_application_id ? (
                        <span style={{ fontWeight: 600, color: '#1e40af' }}>#{log.loan_application_id}</span>
                      ) : (
                        <span style={{ color: '#94a3b8' }}>—</span>
                      )}
                    </td>
                    <td style={{ fontSize: '0.75rem', color: '#64748b' }}>
                      <div>{log.ip_address || '127.0.0.1'}</div>
                      <div style={{ maxWidth: '150px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={log.user_agent}>
                        {log.user_agent || 'Browser'}
                      </div>
                    </td>
                    <td style={{ maxWidth: '380px' }}>
                      <div style={{ color: '#334155', lineHeight: 1.4 }}>
                        {log.description}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        {/* Pagination Bar */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '1rem 1.25rem', borderTop: '1px solid #e2e8f0' }}>
          <div style={{ fontSize: '0.825rem', color: '#64748b' }}>
            Showing page {page} of {totalPages} ({total} total entries)
          </div>

          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <button
              onClick={() => setPage((p) => Math.max(p - 1, 1))}
              className="btn btn-secondary btn-sm"
              disabled={page <= 1}
            >
              Previous
            </button>
            <button
              onClick={() => setPage((p) => Math.min(p + 1, totalPages))}
              className="btn btn-secondary btn-sm"
              disabled={page >= totalPages}
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default AuditLogViewer;

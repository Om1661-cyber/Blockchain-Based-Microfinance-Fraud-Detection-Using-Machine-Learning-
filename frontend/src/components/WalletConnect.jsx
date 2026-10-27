import React, { useEffect, useState } from 'react';
import { Wallet, ShieldCheck, AlertCircle, LoaderCircle } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { walletApi } from '../services/api';

const EXPECTED_CHAIN_ID = Number(import.meta.env.VITE_BLOCKCHAIN_CHAIN_ID || 31337);

function toHexMessage(message) {
  return `0x${Array.from(new TextEncoder().encode(message), (byte) => byte.toString(16).padStart(2, '0')).join('')}`;
}

function shortAddress(address) {
  return address ? `${address.slice(0, 6)}...${address.slice(-4)}` : '';
}

export default function WalletConnect() {
  const { user, refreshUser } = useAuth();
  const [account, setAccount] = useState('');
  const [chainId, setChainId] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    if (!window.ethereum) return undefined;
    const onAccountsChanged = (accounts) => {
      setAccount(accounts?.[0] || '');
      setError('');
      setNotice('');
    };
    const onChainChanged = (newChainId) => {
      setChainId(Number.parseInt(newChainId, 16));
      setError('');
    };
    window.ethereum.on?.('accountsChanged', onAccountsChanged);
    window.ethereum.on?.('chainChanged', onChainChanged);
    return () => {
      window.ethereum.removeListener?.('accountsChanged', onAccountsChanged);
      window.ethereum.removeListener?.('chainChanged', onChainChanged);
    };
  }, []);

  async function connectAndLink() {
    setError('');
    setNotice('');
    if (!window.ethereum) {
      setError('MetaMask was not detected. Install the MetaMask browser extension and reload this page.');
      return;
    }
    setBusy(true);
    try {
      const accounts = await window.ethereum.request({ method: 'eth_requestAccounts' });
      const selected = accounts?.[0];
      if (!selected) throw new Error('No wallet account was selected.');
      const currentChain = Number.parseInt(await window.ethereum.request({ method: 'eth_chainId' }), 16);
      setAccount(selected);
      setChainId(currentChain);
      if (currentChain !== EXPECTED_CHAIN_ID) {
        throw new Error(`Wrong network. Switch MetaMask to your local Anvil network (Chain ID ${EXPECTED_CHAIN_ID}).`);
      }

      const challenge = await walletApi.createChallenge();
      const signature = await window.ethereum.request({
        method: 'personal_sign',
        params: [toHexMessage(challenge.message), selected],
      });
      const result = await walletApi.linkWallet({
        address: selected,
        message: challenge.message,
        signature,
      });
      await refreshUser();
      setNotice(result.message || 'Wallet linked successfully.');
    } catch (err) {
      if (err?.code === 4001) setError('Wallet request was rejected in MetaMask.');
      else setError(err?.response?.data?.detail || err?.message || 'Unable to connect or link the wallet.');
    } finally {
      setBusy(false);
    }
  }

  const linkedAddress = user?.wallet_address || '';
  const linkedToConnected = linkedAddress && account && linkedAddress.toLowerCase() === account.toLowerCase();

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }} aria-live="polite">
      <button type="button" className="btn btn-secondary btn-sm" onClick={connectAndLink} disabled={busy}>
        {busy ? <LoaderCircle size={15} className="wallet-spin" /> : linkedToConnected ? <ShieldCheck size={15} /> : <Wallet size={15} />}
        <span>{busy ? 'Checking wallet…' : linkedToConnected ? `Wallet linked ${shortAddress(linkedAddress)}` : linkedAddress ? 'Connect / change wallet' : 'Connect wallet'}</span>
      </button>
      {account && !linkedToConnected && <span style={{ fontSize: '0.75rem', color: '#64748b' }}>{shortAddress(account)}{chainId !== EXPECTED_CHAIN_ID ? ' · Wrong network' : ''}</span>}
      {error && <span style={{ fontSize: '0.75rem', color: '#b91c1c', maxWidth: 260 }}><AlertCircle size={13} style={{ verticalAlign: 'middle', marginRight: 4 }} />{error}</span>}
      {notice && <span style={{ fontSize: '0.75rem', color: '#166534' }}>{notice}</span>}
    </div>
  );
}

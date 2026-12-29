import React, { createContext, useContext, useEffect, useState } from 'react';
import api from '../services/api';

const AuthContext = createContext(null);

// Temporary dev bypass when Supabase isn't configured yet.
// Set VITE_DEV_BYPASS_LOGIN=false in frontend/.env to restore mandatory login.
const DEV_BYPASS_LOGIN = import.meta.env.VITE_DEV_BYPASS_LOGIN !== 'false';
const DEFAULT_DEV_EMAIL = import.meta.env.VITE_DEV_DEFAULT_EMAIL || 'admin@officeops.ai';

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem('officeops_user');
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [token, setToken] = useState(() => localStorage.getItem('officeops_token'));
  const [systemStatus, setSystemStatus] = useState(null);
  const [loading, setLoading] = useState(true);

  const fetchSystemStatus = async () => {
    try {
      const { data } = await api.get('/api/system/status');
      setSystemStatus(data);
      return data;
    } catch {
      // Backend might be booting
      return null;
    }
  };

  const login = async (email, extras = {}) => {
    sessionStorage.removeItem('officeops_signed_out');
    const body = typeof email === 'object' ? email : { email, ...extras };
    const { data } = await api.post('/api/auth/login', body);
    localStorage.setItem('officeops_token', data.access_token);
    localStorage.setItem('officeops_user', JSON.stringify(data.user));
    setToken(data.access_token);
    setUser(data.user);
    return data.user;
  };

  useEffect(() => {
    const init = async () => {
      const status = await fetchSystemStatus();
      if (token) {
        try {
          const { data } = await api.get('/api/auth/me');
          setUser(data.user);
          localStorage.setItem('officeops_user', JSON.stringify(data.user));
          setLoading(false);
          return;
        } catch {
          setUser(null);
          setToken(null);
          localStorage.removeItem('officeops_token');
          localStorage.removeItem('officeops_user');
        }
      }

      // Auto-enter app using a real backend dev JWT when Supabase isn't configured yet.
      const manuallySignedOut = sessionStorage.getItem('officeops_signed_out') === '1';
      const isSupabaseLive = status?.data_mode === 'supabase';
      if (DEV_BYPASS_LOGIN && !isSupabaseLive && !manuallySignedOut) {
        try {
          await login(DEFAULT_DEV_EMAIL);
        } catch {
          // If backend is offline, allow viewing login page gracefully
        }
      }
      setLoading(false);
    };
    init();
  }, []);

  // Keep systemStatus accurate if the backend restarts or was momentarily offline
  useEffect(() => {
    const intervalMs = systemStatus ? 30000 : 5000;
    const id = setInterval(() => {
      fetchSystemStatus();
    }, intervalMs);
    return () => clearInterval(id);
  }, [systemStatus]);

  const logout = () => {
    sessionStorage.setItem('officeops_signed_out', '1');
    localStorage.removeItem('officeops_token');
    localStorage.removeItem('officeops_user');
    setToken(null);
    setUser(null);
  };

  const updatePreferences = async (payloadOrLang) => {
    const body = typeof payloadOrLang === 'string' ? { preferred_language: payloadOrLang } : payloadOrLang;
    const { data } = await api.post('/api/auth/profile', body);
    const updated = {
      ...user,
      full_name: data.profile.full_name,
      avatar_initials: data.profile.avatar_initials,
      preferred_language: data.profile.preferred_language,
    };
    setUser(updated);
    localStorage.setItem('officeops_user', JSON.stringify(updated));
    return data;
  };

  const getAvatarGradient = (email = user?.email) => {
    try {
      return localStorage.getItem(`officeops_avatar_grad_${email}`) || 'from-blue-600 to-violet-600';
    } catch {
      return 'from-blue-600 to-violet-600';
    }
  };

  const setAvatarGradient = (gradient, email = user?.email) => {
    try {
      if (email) localStorage.setItem(`officeops_avatar_grad_${email}`, gradient);
    } catch {
      // ignore
    }
    setUser((prev) => (prev ? { ...prev, _avatarGrad: gradient } : prev));
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        loading,
        systemStatus,
        devBypassEnabled: DEV_BYPASS_LOGIN && systemStatus?.data_mode !== 'supabase',
        login,
        logout,
        updatePreferences,
        getAvatarGradient,
        setAvatarGradient,
        fetchSystemStatus,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}

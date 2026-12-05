import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App.jsx';
import AdminPortal from './components/AdminPortal.jsx';
import TechnicalPortal from './components/TechnicalPortal.jsx';
import GoogleCallback from './components/GoogleCallback.jsx';
import ErrorBoundary from './components/ErrorBoundary.jsx';
import './styles/claude-theme.css';

function PortalRouter() {
  const path = typeof window !== 'undefined' ? window.location.pathname : '/';
  if (path === '/auth/google/callback') {
    return <GoogleCallback />;
  }
  if (path === '/admin' || path.startsWith('/admin/')) {
    return <AdminPortal />;
  }
  if (path === '/technical' || path.startsWith('/technical/')) {
    return <TechnicalPortal />;
  }
  return <App />;
}

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ErrorBoundary>
      <PortalRouter />
    </ErrorBoundary>
  </React.StrictMode>
);

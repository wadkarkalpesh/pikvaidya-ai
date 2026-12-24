import React, { Suspense, lazy } from 'react';
import ReactDOM from 'react-dom/client';
import App from './App.jsx';
import ErrorBoundary from './components/ErrorBoundary.jsx';
import './styles/claude-theme.css';

const AdminPortal = lazy(() => import('./components/AdminPortal.jsx'));
const TechnicalPortal = lazy(() => import('./components/TechnicalPortal.jsx'));
const GoogleCallback = lazy(() => import('./components/GoogleCallback.jsx'));

function PortalRouter() {
  const path = typeof window !== 'undefined' ? window.location.pathname : '/';
  if (path === '/auth/google/callback') {
    return (
      <Suspense fallback={<div style={{ padding: '2rem', textAlign: 'center' }}>Loading...</div>}>
        <GoogleCallback />
      </Suspense>
    );
  }
  if (path === '/admin' || path.startsWith('/admin/')) {
    return (
      <Suspense fallback={<div style={{ padding: '2rem', textAlign: 'center' }}>Loading Admin Portal...</div>}>
        <AdminPortal />
      </Suspense>
    );
  }
  if (path === '/technical' || path.startsWith('/technical/')) {
    return (
      <Suspense fallback={<div style={{ padding: '2rem', textAlign: 'center' }}>Loading Technical Portal...</div>}>
        <TechnicalPortal />
      </Suspense>
    );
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

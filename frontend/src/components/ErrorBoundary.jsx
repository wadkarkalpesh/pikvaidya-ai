import React from 'react';
import { Sprout, RotateCcw } from 'lucide-react';

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, errorMessage: '' };
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      errorMessage: error?.message || 'Unexpected rendering error'
    };
  }

  componentDidCatch(error, errorInfo) {
    console.error('[PikVaidya UI ErrorBoundary]', error, errorInfo);
  }

  handleReload = () => {
    this.setState({ hasError: false, errorMessage: '' });
    if (typeof window !== 'undefined') {
      window.location.reload();
    }
  };

  render() {
    if (this.state.hasError) {
      return (
        <div className="pv-error-boundary" role="alert">
          <div className="pv-error-card">
            <div className="pv-error-icon">
              <Sprout size={28} />
            </div>
            <h2>Something went wrong in PikVaidya AI</h2>
            <p>
              Please refresh the page to continue your farm consultation. Your saved
              conversations and farm details remain safe.
            </p>
            <button
              type="button"
              className="pv-error-reload-btn"
              onClick={this.handleReload}
            >
              <RotateCcw size={16} />
              <span>Reload PikVaidya AI</span>
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

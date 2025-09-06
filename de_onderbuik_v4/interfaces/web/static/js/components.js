/**
 * Core UI Components - Shared JavaScript functionality
 * Provides base utilities and common component behaviors
 */

// Utility functions
const Utils = {
  /**
   * Generate a unique correlation ID for request tracking
   * @returns {string} Unique identifier
   */
  generateCorrelationId: () => {
    return `${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;
  },

  /**
   * Debounce function calls to prevent excessive execution
   * @param {Function} func - Function to debounce
   * @param {number} wait - Milliseconds to wait
   * @returns {Function} Debounced function
   */
  debounce: (func, wait) => {
    let timeout;
    return function executedFunction(...args) {
      const later = () => {
        clearTimeout(timeout);
        func(...args);
      };
      clearTimeout(timeout);
      timeout = setTimeout(later, wait);
    };
  },

  /**
   * Throttle function calls to limit execution frequency
   * @param {Function} func - Function to throttle
   * @param {number} limit - Milliseconds between executions
   * @returns {Function} Throttled function
   */
  throttle: (func, limit) => {
    let inThrottle;
    return function executedFunction(...args) {
      if (!inThrottle) {
        func.apply(this, args);
        inThrottle = true;
        setTimeout(() => inThrottle = false, limit);
      }
    };
  },

  /**
   * Sanitize HTML content to prevent XSS
   * @param {string} str - String to sanitize
   * @returns {string} Sanitized string
   */
  sanitizeHtml: (str) => {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  },

  /**
   * Format content with basic markdown-like formatting
   * @param {string} content - Content to format
   * @returns {string} Formatted HTML content
   */
  formatContent: (content) => {
    if (!content) return '';
    
    // Sanitize first
    const sanitized = Utils.sanitizeHtml(content);
    
    // Apply formatting
    return sanitized
      .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
      .replace(/\*(.*?)\*/g, '<em>$1</em>')
      .replace(/`(.*?)`/g, '<code>$1</code>')
      .replace(/\n/g, '<br>')
      .replace(/```(.*?)```/gs, '<pre><code>$1</code></pre>');
  },

  /**
   * Get CSRF token from meta tag
   * @returns {string} CSRF token
   */
  getCSRFToken: () => {
    const token = document.querySelector('meta[name="csrf-token"]');
    return token ? token.getAttribute('content') : '';
  },

  /**
   * Show toast notification
   * @param {string} message - Message to display
   * @param {string} type - Type: 'success', 'error', 'warning', 'info'
   * @param {number} duration - Duration in milliseconds
   */
  showToast: (message, type = 'info', duration = 3000) => {
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.textContent = message;
    toast.style.cssText = `
      position: fixed;
      top: 20px;
      right: 20px;
      background: var(--color-bg-elevated);
      color: var(--color-text);
      border: 1px solid var(--color-border);
      border-radius: var(--radius-md);
      padding: var(--spacing-md);
      z-index: var(--z-toast);
      font-family: var(--font-primary);
      font-size: var(--font-size-sm);
      max-width: 300px;
      animation: slideIn 0.3s ease-out;
    `;

    // Add type-specific styling
    if (type === 'error') {
      toast.style.borderColor = 'var(--color-error)';
      toast.style.color = 'var(--color-error)';
    } else if (type === 'success') {
      toast.style.borderColor = 'var(--color-success)';
      toast.style.color = 'var(--color-success)';
    } else if (type === 'warning') {
      toast.style.borderColor = 'var(--color-warning)';
      toast.style.color = 'var(--color-warning)';
    }

    document.body.appendChild(toast);

    // Auto remove
    setTimeout(() => {
      toast.style.animation = 'slideOut 0.3s ease-out';
      setTimeout(() => {
        if (toast.parentNode) {
          toast.parentNode.removeChild(toast);
        }
      }, 300);
    }, duration);
  }
};

// Theme management - Simplified (dark theme only)
const ThemeManager = {
  init: () => {
    // Always use dark theme
    document.documentElement.setAttribute('data-theme', 'dark');
  }
};

// Language management
const LanguageManager = {
  currentLanguage: 'en',
  
  init: () => {
    const languageToggle = document.getElementById('language-toggle');
    if (languageToggle) {
      languageToggle.addEventListener('click', LanguageManager.toggle);
      LanguageManager.loadSavedLanguage();
    }
  },

  toggle: () => {
    const newLanguage = LanguageManager.currentLanguage === 'en' ? 'nl' : 'en';
    LanguageManager.setLanguage(newLanguage);
  },

  setLanguage: (lang) => {
    LanguageManager.currentLanguage = lang;
    localStorage.setItem('language', lang);
    
    // Update toggle button
    const toggle = document.getElementById('language-toggle');
    if (toggle) {
      const spans = toggle.querySelectorAll('span');
      spans.forEach(span => {
        span.classList.toggle('active', span.dataset.lang === lang);
      });
    }
    
    // Dispatch language change event
    document.dispatchEvent(new CustomEvent('languageChange', { 
      detail: { language: lang } 
    }));
  },

  loadSavedLanguage: () => {
    const savedLanguage = localStorage.getItem('language') || 'en';
    LanguageManager.setLanguage(savedLanguage);
  },

  getCurrentLanguage: () => LanguageManager.currentLanguage
};

// Accessibility helpers
const AccessibilityManager = {
  init: () => {
    AccessibilityManager.setupKeyboardNavigation();
    AccessibilityManager.setupFocusManagement();
  },

  setupKeyboardNavigation: () => {
    document.addEventListener('keydown', (e) => {
      // Escape key handling
      if (e.key === 'Escape') {
        AccessibilityManager.handleEscape();
      }
      
      // Focus management for modals/dropdowns
      if (e.key === 'Tab') {
        AccessibilityManager.handleTabNavigation(e);
      }
    });
  },

  setupFocusManagement: () => {
    // Add focus indicators for keyboard navigation
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Tab') {
        document.body.classList.add('keyboard-navigation');
      }
    });

    document.addEventListener('mousedown', () => {
      document.body.classList.remove('keyboard-navigation');
    });
  },

  handleEscape: () => {
    // Close any open modals or dropdowns
    const modals = document.querySelectorAll('.modal.open, .dropdown.open');
    modals.forEach(modal => {
      modal.classList.remove('open');
    });
  },

  handleTabNavigation: (e) => {
    // Custom tab navigation logic for complex components
    const activeElement = document.activeElement;
    const focusableElements = document.querySelectorAll(
      'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
    );
    
    // Additional tab logic can be added here for specific components
  },

  announceToScreenReader: (message) => {
    const announcement = document.createElement('div');
    announcement.setAttribute('aria-live', 'polite');
    announcement.setAttribute('aria-atomic', 'true');
    announcement.className = 'sr-only';
    announcement.textContent = message;
    
    document.body.appendChild(announcement);
    
    setTimeout(() => {
      document.body.removeChild(announcement);
    }, 1000);
  }
};

// Error handling
const ErrorHandler = {
  init: () => {
    window.addEventListener('error', ErrorHandler.handleError);
    window.addEventListener('unhandledrejection', ErrorHandler.handlePromiseRejection);
  },

  handleError: (event) => {
    console.error('JavaScript error:', event.error);
    
    // Log error for debugging
    ErrorHandler.logError({
      type: 'javascript_error',
      message: event.error?.message || 'Unknown error',
      filename: event.filename,
      lineno: event.lineno,
      colno: event.colno,
      stack: event.error?.stack
    });

    // Show user-friendly message
    Utils.showToast(
      'Something went wrong. Please refresh the page if the problem persists.',
      'error',
      5000
    );
  },

  handlePromiseRejection: (event) => {
    console.error('Unhandled promise rejection:', event.reason);
    
    ErrorHandler.logError({
      type: 'promise_rejection',
      message: event.reason?.message || 'Promise rejected',
      stack: event.reason?.stack
    });
  },

  logError: (errorInfo) => {
    // Send error to logging endpoint (if available)
    if (typeof fetch !== 'undefined') {
      fetch('/api/v1/logs/frontend-error', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRF-Token': Utils.getCSRFToken()
        },
        body: JSON.stringify({
          ...errorInfo,
          timestamp: new Date().toISOString(),
          userAgent: navigator.userAgent,
          url: window.location.href
        })
      }).catch(() => {
        // Ignore logging errors to prevent infinite loops
      });
    }
  }
};

// Initialize all components when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
  ThemeManager.init();  // Sets dark theme only
  LanguageManager.init();
  AccessibilityManager.init();
  ErrorHandler.init();
  
  // Add CSS animations
  const style = document.createElement('style');
  style.textContent = `
    @keyframes slideIn {
      from {
        transform: translateX(100%);
        opacity: 0;
      }
      to {
        transform: translateX(0);
        opacity: 1;
      }
    }
    
    @keyframes slideOut {
      from {
        transform: translateX(0);
        opacity: 1;
      }
      to {
        transform: translateX(100%);
        opacity: 0;
      }
    }
    
    .keyboard-navigation *:focus {
      outline: 2px solid var(--color-primary) !important;
      outline-offset: 2px !important;
    }
  `;
  document.head.appendChild(style);
});

// Export for use in other modules
window.Utils = Utils;
window.LanguageManager = LanguageManager;
window.AccessibilityManager = AccessibilityManager;
window.ErrorHandler = ErrorHandler;

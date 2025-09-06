/**
 * Server-Sent Events Handler
 * Manages SSE connections for real-time streaming with automatic reconnection
 */

class SSEHandler {
  constructor(options = {}) {
    this.eventSource = null;
    this.options = options;
    this.reconnectAttempts = 0;
    this.maxReconnects = 5;
    this.reconnectDelay = 1000; // Start with 1 second
    this.maxReconnectDelay = 30000; // Max 30 seconds
    this.isConnecting = false;
    this.isManuallyDisconnected = false;
    
    // Event handlers
    this.onMessage = options.onMessage || (() => {});
    this.onError = options.onError || (() => {});
    this.onComplete = options.onComplete || (() => {});
    this.onReconnect = options.onReconnect || (() => {});
    this.onMaxReconnects = options.onMaxReconnects || (() => {});
    
    console.log('SSEHandler initialized with options:', options);
  }

  /**
   * Connect to SSE endpoint with custom event handlers
   * @param {string} url - SSE endpoint URL
   * @param {Object} handlers - Event-specific handlers
   */
  connect(url, handlers = {}) {
    if (this.isConnecting) {
      console.warn('SSE connection already in progress');
      return;
    }

    this.isConnecting = true;
    this.isManuallyDisconnected = false;
    this.currentUrl = url;
    this.currentHandlers = handlers;

    // Close existing connection
    this.disconnect();

    console.log('Connecting to SSE:', url);

    try {
      // Create new EventSource
      this.eventSource = new EventSource(url);

      // Connection opened
      this.eventSource.onopen = (e) => {
        console.log('SSE connection opened');
        this.isConnecting = false;
        this.reconnectAttempts = 0;
        this.reconnectDelay = 1000; // Reset delay
        
        // Send connection confirmation
        if (handlers.onConnect) {
          handlers.onConnect();
        }
      };

      // Handle different event types
      this.setupEventListeners(handlers);

      // Handle connection errors
      this.eventSource.onerror = (e) => {
        console.error('SSE connection error:', e);
        this.isConnecting = false;
        
        if (!this.isManuallyDisconnected) {
          this.handleConnectionError();
        }
      };

    } catch (error) {
      console.error('Failed to create SSE connection:', error);
      this.isConnecting = false;
      this.handleError(error.message);
    }
  }

  /**
   * Set up event listeners for different SSE event types
   * @param {Object} handlers - Event-specific handlers
   */
  setupEventListeners(handlers) {
    // Content streaming
    this.eventSource.addEventListener('content', (e) => {
      try {
        const data = JSON.parse(e.data);
        console.log('SSE content received:', data);
        
        if (handlers.onContent) {
          handlers.onContent(data.data || data.content);
        }
      } catch (error) {
        console.error('Error parsing content event:', error);
      }
    });

    // Citations
    this.eventSource.addEventListener('citation', (e) => {
      try {
        const data = JSON.parse(e.data);
        console.log('SSE citation received:', data);
        
        if (handlers.onCitation) {
          handlers.onCitation(data);
        }
      } catch (error) {
        console.error('Error parsing citation event:', error);
      }
    });

    // Follow-up suggestions
    this.eventSource.addEventListener('suggestions', (e) => {
      try {
        const data = JSON.parse(e.data);
        console.log('SSE suggestions received:', data);
        
        if (handlers.onSuggestions) {
          handlers.onSuggestions(data.suggestions);
        }
      } catch (error) {
        console.error('Error parsing suggestions event:', error);
      }
    });

    // Metadata (processing time, tokens, etc.)
    this.eventSource.addEventListener('metadata', (e) => {
      try {
        const data = JSON.parse(e.data);
        console.log('SSE metadata received:', data);
        
        if (handlers.onMetadata) {
          handlers.onMetadata(data);
        }
      } catch (error) {
        console.error('Error parsing metadata event:', error);
      }
    });

    // Progress updates
    this.eventSource.addEventListener('progress', (e) => {
      try {
        const data = JSON.parse(e.data);
        console.log('SSE progress received:', data);
        
        if (handlers.onProgress) {
          handlers.onProgress(data.progress);
        }
      } catch (error) {
        console.error('Error parsing progress event:', error);
      }
    });

    // Stream completion
    this.eventSource.addEventListener('done', (e) => {
      console.log('SSE stream completed');
      
      if (handlers.onComplete) {
        handlers.onComplete();
      }
      
      this.disconnect();
    });

    // Error events from server
    this.eventSource.addEventListener('error', (e) => {
      try {
        const data = e.data ? JSON.parse(e.data) : {};
        console.error('SSE server error:', data);
        
        const errorMessage = data.content || data.message || 'Server error';
        
        if (handlers.onError) {
          handlers.onError(errorMessage);
        }
        
        this.handleError(errorMessage);
      } catch (error) {
        console.error('Error parsing error event:', error);
        this.handleError('Unknown server error');
      }
    });

    // Connected confirmation
    this.eventSource.addEventListener('connected', (e) => {
      console.log('SSE connection confirmed by server');
      
      if (handlers.onConnect) {
        handlers.onConnect();
      }
    });
  }

  /**
   * Disconnect from SSE endpoint
   */
  disconnect() {
    this.isManuallyDisconnected = true;
    this.isConnecting = false;
    
    if (this.eventSource) {
      console.log('Disconnecting SSE');
      this.eventSource.close();
      this.eventSource = null;
    }
    
    this.reconnectAttempts = 0;
    this.clearReconnectTimer();
  }

  /**
   * Handle connection errors with exponential backoff reconnection
   */
  handleConnectionError() {
    if (this.isManuallyDisconnected) {
      return;
    }

    // Check if we should attempt reconnection
    if (this.reconnectAttempts >= this.maxReconnects) {
      console.error('Max reconnection attempts reached');
      this.handleMaxReconnectsReached();
      return;
    }

    this.reconnectAttempts++;
    console.log(`SSE reconnection attempt ${this.reconnectAttempts}/${this.maxReconnects}`);

    // Notify about reconnection attempt
    if (this.onReconnect) {
      this.onReconnect(this.reconnectAttempts);
    }

    // Calculate exponential backoff delay
    const delay = Math.min(
      this.reconnectDelay * Math.pow(2, this.reconnectAttempts - 1),
      this.maxReconnectDelay
    );

    console.log(`Reconnecting in ${delay}ms`);

    // Schedule reconnection
    this.reconnectTimer = setTimeout(() => {
      if (!this.isManuallyDisconnected && this.currentUrl) {
        this.connect(this.currentUrl, this.currentHandlers);
      }
    }, delay);
  }

  /**
   * Handle max reconnection attempts reached
   */
  handleMaxReconnectsReached() {
    console.error('SSE connection failed permanently');
    
    if (this.onMaxReconnects) {
      this.onMaxReconnects();
    }
    
    // Show user notification
    if (typeof Utils !== 'undefined') {
      Utils.showToast(
        'Connection lost. Please refresh the page to continue.',
        'error',
        10000
      );
    }
  }

  /**
   * Handle general errors
   * @param {string} message - Error message
   */
  handleError(message) {
    console.error('SSE error:', message);
    
    if (this.onError) {
      this.onError(message);
    }
  }

  /**
   * Clear reconnection timer
   */
  clearReconnectTimer() {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }

  /**
   * Get current connection state
   * @returns {string} Connection state
   */
  getState() {
    if (!this.eventSource) {
      return 'disconnected';
    }
    
    switch (this.eventSource.readyState) {
      case EventSource.CONNECTING:
        return 'connecting';
      case EventSource.OPEN:
        return 'connected';
      case EventSource.CLOSED:
        return 'disconnected';
      default:
        return 'unknown';
    }
  }

  /**
   * Check if currently connected
   * @returns {boolean} True if connected
   */
  isConnected() {
    return this.eventSource && this.eventSource.readyState === EventSource.OPEN;
  }

  /**
   * Force reconnection (useful for testing)
   */
  forceReconnect() {
    if (this.currentUrl && this.currentHandlers) {
      console.log('Forcing SSE reconnection');
      this.disconnect();
      setTimeout(() => {
        this.connect(this.currentUrl, this.currentHandlers);
      }, 100);
    }
  }

  /**
   * Update reconnection settings
   * @param {Object} settings - New settings
   */
  updateSettings(settings) {
    if (settings.maxReconnects !== undefined) {
      this.maxReconnects = settings.maxReconnects;
    }
    
    if (settings.reconnectDelay !== undefined) {
      this.reconnectDelay = settings.reconnectDelay;
    }
    
    if (settings.maxReconnectDelay !== undefined) {
      this.maxReconnectDelay = settings.maxReconnectDelay;
    }
    
    console.log('SSE settings updated:', settings);
  }

  /**
   * Get connection statistics
   * @returns {Object} Connection stats
   */
  getStats() {
    return {
      state: this.getState(),
      reconnectAttempts: this.reconnectAttempts,
      maxReconnects: this.maxReconnects,
      isConnecting: this.isConnecting,
      isManuallyDisconnected: this.isManuallyDisconnected,
      currentUrl: this.currentUrl
    };
  }
}

// Utility function to create SSE handler with default settings
function createSSEHandler(options = {}) {
  const defaultOptions = {
    maxReconnects: 5,
    reconnectDelay: 1000,
    maxReconnectDelay: 30000,
    onError: (error) => {
      console.error('SSE Error:', error);
    },
    onReconnect: (attempts) => {
      console.log(`SSE Reconnecting (attempt ${attempts})`);
    },
    onMaxReconnects: () => {
      console.error('SSE Max reconnection attempts reached');
    }
  };

  return new SSEHandler({ ...defaultOptions, ...options });
}

// Export for use in other modules
window.SSEHandler = SSEHandler;
window.createSSEHandler = createSSEHandler;

// Add CSS for connection status indicators
document.addEventListener('DOMContentLoaded', () => {
  const style = document.createElement('style');
  style.textContent = `
    .sse-status {
      position: fixed;
      top: 10px;
      right: 10px;
      padding: 4px 8px;
      border-radius: 4px;
      font-size: 11px;
      font-family: var(--font-primary);
      z-index: var(--z-toast);
      transition: all 0.3s ease;
    }
    
    .sse-status.connected {
      background: rgba(76, 175, 80, 0.2);
      color: var(--color-success);
      border: 1px solid var(--color-success);
    }
    
    .sse-status.connecting {
      background: rgba(255, 152, 0, 0.2);
      color: var(--color-warning);
      border: 1px solid var(--color-warning);
    }
    
    .sse-status.disconnected {
      background: rgba(244, 67, 54, 0.2);
      color: var(--color-error);
      border: 1px solid var(--color-error);
    }
    
    .sse-status.hidden {
      opacity: 0;
      pointer-events: none;
    }
  `;
  document.head.appendChild(style);
});

console.log('SSE handler module loaded');

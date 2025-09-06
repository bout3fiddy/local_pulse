/**
 * Chat Interface Controller
 * Manages chat interactions, SSE streaming, and UI updates
 */

class ChatInterface {
  constructor() {
    this.contextId = null;
    this.isProcessing = false;
    this.correlationId = Utils.generateCorrelationId();
    
    // DOM elements
    this.messageInput = document.getElementById('message-input');
    this.conversationArea = document.getElementById('conversation-area');
    this.conversationWrapper = document.getElementById('conversation-wrapper');
    this.fileInput = document.getElementById('file-input');
    this.filePreview = document.getElementById('file-preview');
    this.previewImage = document.getElementById('preview-image');
    this.chatForm = document.getElementById('chat-form');
    this.sendButton = document.getElementById('send-button');
    this.fileButton = document.getElementById('file-button');
    
    this.selectedFile = null;
    this.messageHistory = [];
    
    this.initializeEventListeners();
    this.initializeSSE();
    
    console.log('ChatInterface initialized with correlation ID:', this.correlationId);
  }

  initializeEventListeners() {
    // Form submission
    this.chatForm.addEventListener('submit', (e) => {
      e.preventDefault();
      this.sendMessage();
    });

    // File upload
    this.fileButton.addEventListener('click', () => {
      this.fileInput.click();
    });

    this.fileInput.addEventListener('change', (e) => {
      this.handleFileSelect(e);
    });

    // Remove file
    document.getElementById('remove-file').addEventListener('click', () => {
      this.clearFile();
    });

    // Suggestion chips
    document.addEventListener('click', (e) => {
      if (e.target.classList.contains('suggestion-chip')) {
        const message = e.target.dataset.message;
        this.messageInput.value = message;
        this.sendMessage();
      }
    });

    // Auto-resize textarea
    this.messageInput.addEventListener('input', () => {
      this.adjustTextareaHeight();
    });

    // Keyboard shortcuts
    this.messageInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        this.sendMessage();
      }
    });

    // Language change handler
    document.addEventListener('languageChange', (e) => {
      this.handleLanguageChange(e.detail.language);
    });
  }

  initializeSSE() {
    // Initialize SSE handler for streaming responses
    this.sseHandler = new SSEHandler({
      onMessage: (data) => this.handleSSEMessage(data),
      onError: (error) => this.handleSSEError(error),
      onComplete: () => this.handleSSEComplete(),
      onReconnect: (attempts) => this.handleSSEReconnect(attempts)
    });
  }

  async sendMessage() {
    const message = this.messageInput.value.trim();
    if (!message || this.isProcessing) return;

    this.isProcessing = true;
    this.setInputState(false);

    // Add user message to UI
    this.addMessage(message, true);
    this.messageHistory.push({ role: 'user', content: message });

    // Clear input
    this.messageInput.value = '';
    this.adjustTextareaHeight();

    // Prepare form data
    const formData = new FormData();
    formData.append('message', message);
    formData.append('language', LanguageManager.getCurrentLanguage());
    formData.append('correlation_id', this.correlationId);
    
    if (this.contextId) {
      formData.append('context_id', this.contextId);
    }
    
    if (this.selectedFile) {
      formData.append('file', this.selectedFile);
      this.clearFile();
    }

    // Add loading message
    const loadingElement = this.addLoadingMessage();

    try {
      // Send to API
      const response = await fetch('/api/v1/chat', {
        method: 'POST',
        body: formData,
        headers: {
          'X-CSRF-Token': Utils.getCSRFToken(),
          'X-Correlation-ID': this.correlationId
        },
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: ${response.statusText}`);
      }

      const data = await response.json();

      if (data.job_id) {
        // Stream response via SSE
        this.streamResponse(data.job_id, loadingElement);
      } else if (data.response) {
        // Direct response
        this.replaceLoadingWithMessage(loadingElement, data.response);
        this.handleResponseMetadata(data);
      } else {
        throw new Error('Invalid response format');
      }

      // Update context
      if (data.context_id) {
        this.contextId = data.context_id;
        this.updateContextIndicator();
      }

    } catch (error) {
      console.error('Error sending message:', error);
      this.replaceLoadingWithMessage(
        loadingElement,
        'Sorry, I encountered an error processing your request. Please try again.'
      );
      
      Utils.showToast(
        'Failed to send message. Please check your connection and try again.',
        'error'
      );
      
    } finally {
      this.isProcessing = false;
      this.setInputState(true);
    }
  }

  streamResponse(jobId, loadingElement) {
    const streamUrl = `/api/v1/sse/chat/stream?job_id=${encodeURIComponent(jobId)}&correlation_id=${encodeURIComponent(this.correlationId)}`;
    
    this.sseHandler.connect(streamUrl, {
      onContent: (content) => {
        this.updateStreamingMessage(loadingElement, content);
      },
      onCitation: (citation) => {
        this.addCitation(citation);
      },
      onSuggestions: (suggestions) => {
        this.addFollowUpSuggestions(suggestions);
      },
      onMetadata: (metadata) => {
        this.handleResponseMetadata(metadata);
      },
      onComplete: () => {
        this.finalizeStreamingMessage(loadingElement);
      },
      onError: (error) => {
        console.error('SSE stream error:', error);
        this.replaceLoadingWithMessage(
          loadingElement, 
          'Sorry, there was an error streaming the response. Please try again.'
        );
      }
    });
  }

  addMessage(content, isUser = false, isLoading = false) {
    const messageDiv = document.createElement('div');
    messageDiv.className = isUser ? 'message-user' : 'message-bot';
    messageDiv.setAttribute('role', 'article');
    messageDiv.setAttribute('aria-label', isUser ? 'Your message' : 'AI response');

    if (isLoading) {
      messageDiv.classList.add('message-loading');
      messageDiv.innerHTML = '<div class="typing-indicator" aria-label="AI is typing"></div>';
    } else {
      messageDiv.innerHTML = Utils.formatContent(content);
    }

    this.conversationWrapper.appendChild(messageDiv);
    this.scrollToBottom();

    // Add to message history
    if (!isLoading) {
      this.messageHistory.push({ 
        role: isUser ? 'user' : 'assistant', 
        content: content,
        timestamp: new Date().toISOString()
      });
    }

    return messageDiv;
  }

  addLoadingMessage() {
    const loadingMsg = this.addMessage('', false, true);
    
    // Announce to screen readers
    AccessibilityManager.announceToScreenReader('AI is thinking...');
    
    return loadingMsg;
  }

  updateStreamingMessage(element, content) {
    element.classList.remove('message-loading');
    element.innerHTML = Utils.formatContent(content);
    element.setAttribute('aria-label', 'AI response (streaming)');
    
    // Auto-scroll during streaming
    this.scrollToBottom();
  }

  replaceLoadingWithMessage(loadingElement, content) {
    loadingElement.classList.remove('message-loading');
    loadingElement.innerHTML = Utils.formatContent(content);
    loadingElement.setAttribute('aria-label', 'AI response');
    
    // Update message history
    const lastMessage = this.messageHistory[this.messageHistory.length - 1];
    if (!lastMessage || lastMessage.role !== 'assistant') {
      this.messageHistory.push({
        role: 'assistant',
        content: content,
        timestamp: new Date().toISOString()
      });
    }
    
    this.scrollToBottom();
  }

  finalizeStreamingMessage(element) {
    element.setAttribute('aria-label', 'AI response');
    AccessibilityManager.announceToScreenReader('AI response complete');
  }

  addCitation(citation) {
    // Add citation information to the last message
    const lastMessage = this.conversationWrapper.lastElementChild;
    if (lastMessage && lastMessage.classList.contains('message-bot')) {
      const citationElement = document.createElement('div');
      citationElement.className = 'citation';
      citationElement.innerHTML = `
        <small>
          <strong>Source:</strong> 
          <a href="${citation.url}" target="_blank" rel="noopener noreferrer">
            ${citation.title || citation.url}
          </a>
        </small>
      `;
      lastMessage.appendChild(citationElement);
    }
  }

  addFollowUpSuggestions(suggestions) {
    if (!suggestions || suggestions.length === 0) return;
    
    const suggestionsDiv = document.createElement('div');
    suggestionsDiv.className = 'follow-up-suggestions';
    suggestionsDiv.innerHTML = `
      <p class="suggestions-label">You might also ask:</p>
      <ul class="suggestions">
        ${suggestions.map(suggestion => `
          <li>
            <button class="suggestion-chip" data-message="${Utils.sanitizeHtml(suggestion)}">
              ${Utils.sanitizeHtml(suggestion)}
            </button>
          </li>
        `).join('')}
      </ul>
    `;
    
    this.conversationWrapper.appendChild(suggestionsDiv);
    this.scrollToBottom();
  }

  handleResponseMetadata(metadata) {
    if (metadata.processing_time_ms) {
      console.log(`Response processed in ${metadata.processing_time_ms}ms`);
    }
    
    if (metadata.tokens_used) {
      console.log(`Tokens used: ${metadata.tokens_used}`);
    }
  }

  handleFileSelect(event) {
    const file = event.target.files[0];
    if (!file) return;

    // Validate file type
    if (!file.type.startsWith('image/')) {
      Utils.showToast('Please select an image file', 'error');
      return;
    }

    // Validate file size (10MB limit)
    if (file.size > 10 * 1024 * 1024) {
      Utils.showToast('File too large. Maximum size is 10MB', 'error');
      return;
    }

    this.selectedFile = file;
    this.showFilePreview(file);
  }

  showFilePreview(file) {
    const reader = new FileReader();
    reader.onload = (e) => {
      this.previewImage.src = e.target.result;
      this.previewImage.alt = `Preview of ${file.name}`;
      this.filePreview.style.display = 'block';
    };
    reader.readAsDataURL(file);
  }

  clearFile() {
    this.selectedFile = null;
    this.fileInput.value = '';
    this.filePreview.style.display = 'none';
    this.previewImage.src = '';
  }

  adjustTextareaHeight() {
    this.messageInput.style.height = 'auto';
    const newHeight = Math.min(this.messageInput.scrollHeight, 120);
    this.messageInput.style.height = newHeight + 'px';
  }

  scrollToBottom() {
    // Smooth scroll to bottom with a slight delay for content to render
    requestAnimationFrame(() => {
      this.conversationArea.scrollTop = this.conversationArea.scrollHeight;
    });
  }

  setInputState(enabled) {
    this.messageInput.disabled = !enabled;
    this.sendButton.disabled = !enabled;
    this.fileButton.disabled = !enabled;
    
    if (enabled) {
      this.messageInput.focus();
    }
  }

  updateContextIndicator() {
    // Keep simple static indicator
    const indicator = document.querySelector('.context-id');
    if (indicator) {
      indicator.textContent = 'Chat with De Onderbuik';
    }
  }

  handleLanguageChange(language) {
    console.log('Language changed to:', language);
    
    // Update placeholder text
    const placeholders = {
      en: 'Ask about events... (Shift+Enter for new line)',
      nl: 'Vraag naar evenementen... (Shift+Enter voor nieuwe regel)'
    };
    
    if (placeholders[language]) {
      this.messageInput.placeholder = placeholders[language];
    }
    
    // Update welcome message if it's still visible
    const welcomeMessage = document.querySelector('.welcome-message');
    if (welcomeMessage) {
      this.updateWelcomeMessage(language);
    }
  }

  updateWelcomeMessage(language) {
    const welcomeMessages = {
      en: {
        title: '👋 Welcome to De Onderbuik!',
        subtitle: 'I can help you discover events in Amsterdam. Try asking me about:',
        suggestions: [
          "What's happening tonight?",
          'Show me jazz events this weekend',
          'Find free events near me'
        ]
      },
      nl: {
        title: '👋 Welkom bij De Onderbuik!',
        subtitle: 'Ik kan je helpen evenementen in Amsterdam te ontdekken. Probeer me te vragen over:',
        suggestions: [
          'Wat gebeurt er vanavond?',
          'Laat me jazz evenementen dit weekend zien',
          'Vind gratis evenementen bij mij in de buurt'
        ]
      }
    };
    
    const messages = welcomeMessages[language] || welcomeMessages.en;
    const welcomeElement = document.querySelector('.welcome-message');
    
    if (welcomeElement) {
      welcomeElement.innerHTML = `
        <h2>${messages.title}</h2>
        <p>${messages.subtitle}</p>
        <ul class="suggestions">
          ${messages.suggestions.map(suggestion => `
            <li>
              <button class="suggestion-chip" data-message="${suggestion}">
                ${suggestion}
              </button>
            </li>
          `).join('')}
        </ul>
      `;
    }
  }

  // SSE event handlers
  handleSSEMessage(data) {
    console.log('SSE message received:', data);
  }

  handleSSEError(error) {
    console.error('SSE error:', error);
    Utils.showToast('Connection error. Retrying...', 'warning');
  }

  handleSSEComplete() {
    console.log('SSE stream complete');
  }

  handleSSEReconnect(attempts) {
    console.log(`SSE reconnecting (attempt ${attempts})`);
    Utils.showToast(`Reconnecting... (attempt ${attempts})`, 'info', 2000);
  }

  // Public API methods
  sendCustomMessage(message) {
    this.messageInput.value = message;
    this.sendMessage();
  }
}

// Initialize chat interface when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
  window.chatInterface = new ChatInterface();
  console.log('Chat interface ready');
});

// Export for external access
window.ChatInterface = ChatInterface;

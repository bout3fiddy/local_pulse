/**
 * Chat Interface JavaScript
 * 
 * Minimal state management for branching conversation interface.
 * Fast rendering, no animations, text-first approach.
 * 
 * @module: de_onderbuik_v3.interfaces.web.static.js.chat
 */

(function() {
    'use strict';

    // ============================================
    // STATE MANAGEMENT
    // ============================================
    
    let conversation = [];
    let currentFile = null;
    let contextId = null;
    let isProcessing = false;

    // ============================================
    // DOM ELEMENTS
    // ============================================
    
    const elements = {
        conversationArea: document.getElementById('conversationArea'),
        conversationWrapper: document.getElementById('conversationWrapper'),
        messageInput: document.getElementById('messageInput'),
        sendButton: document.getElementById('sendButton'),
        fileButton: document.getElementById('fileButton'),
        fileInput: document.getElementById('fileInput'),
        filePreview: document.getElementById('filePreview'),
        previewImage: document.getElementById('previewImage'),
        removeFile: document.getElementById('removeFile')
    };

    // ============================================
    // MESSAGE FORMATTING
    // ============================================
    
    /**
     * Format content for display.
     * Handles markdown-like formatting and special content blocks.
     * 
     * @param {string} content - Raw content to format
     * @returns {string} Formatted HTML
     */
    function formatContent(content) {
        if (!content) return '';
        
        // Escape HTML
        let formatted = content
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;');
        
        // Format event blocks
        formatted = formatted.replace(
            /━+\n🎭\s*([^\n]+)\n([^\n]+)\n━+\n([^━]+)/g,
            (match, venue, details, description) => {
                return `
                    <div class="event-block">
                        <div class="event-header">🎭 ${venue}</div>
                        <div class="event-details">${details}</div>
                        <div class="event-description">${description.trim()}</div>
                    </div>
                `;
            }
        );
        
        // Format branch hints
        formatted = formatted.replace(
            /\[Branch: ([^\]]+)\]/g,
            '<span class="branch-hint" data-branch="$1">$1</span>'
        );
        
        // Format bold text
        formatted = formatted.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
        
        // Format italic text
        formatted = formatted.replace(/\*([^*]+)\*/g, '<em>$1</em>');
        
        // Format code blocks
        formatted = formatted.replace(/```([^`]+)```/g, '<div class="code-block">$1</div>');
        
        // Format inline code
        formatted = formatted.replace(/`([^`]+)`/g, '<code>$1</code>');
        
        // Convert newlines to paragraphs
        const paragraphs = formatted.split('\n\n');
        if (paragraphs.length > 1) {
            formatted = paragraphs.map(p => `<p>${p.replace(/\n/g, '<br>')}</p>`).join('');
        } else {
            formatted = formatted.replace(/\n/g, '<br>');
        }
        
        return formatted;
    }

    // ============================================
    // MESSAGE HANDLING
    // ============================================
    
    /**
     * Add a message to the conversation.
     * 
     * @param {string} content - Message content
     * @param {boolean} isUser - Whether this is a user message
     * @param {boolean} isLoading - Whether this is a loading indicator
     */
    function addMessage(content, isUser = false, isLoading = false) {
        const messageDiv = document.createElement('div');
        
        if (isLoading) {
            messageDiv.className = 'message-loading';
            messageDiv.innerHTML = '<span class="typing-indicator">Thinking</span>';
        } else {
            messageDiv.className = isUser ? 'message-user' : 'message-bot';
            messageDiv.innerHTML = formatContent(content);
        }
        
        elements.conversationWrapper.appendChild(messageDiv);
        
        // Auto-scroll to bottom
        elements.conversationArea.scrollTop = elements.conversationArea.scrollHeight;
        
        // Store in conversation history
        if (!isLoading) {
            conversation.push({
                content: content,
                isUser: isUser,
                timestamp: new Date().toISOString()
            });
        }
        
        return messageDiv;
    }

    /**
     * Remove a message element.
     * 
     * @param {HTMLElement} element - Element to remove
     */
    function removeMessage(element) {
        if (element && element.parentNode) {
            element.parentNode.removeChild(element);
        }
    }

    // ============================================
    // API INTERACTION
    // ============================================
    
    /**
     * Send a message to the backend.
     * 
     * @param {string} message - User message
     * @param {File} file - Optional file attachment
     */
    async function sendMessage(message, file = null) {
        if (isProcessing) return;
        
        isProcessing = true;
        elements.sendButton.disabled = true;
        
        // Add user message
        addMessage(message, true);
        
        // Clear input
        elements.messageInput.value = '';
        adjustTextareaHeight();
        
        // Clear file if present
        if (file) {
            clearFile();
        }
        
        // Add loading indicator
        const loadingElement = addMessage('', false, true);
        
        try {
            // Prepare form data
            const formData = new FormData();
            formData.append('message', message);
            if (contextId) {
                formData.append('context_id', contextId);
            }
            if (file) {
                formData.append('file', file);
            }
            
            // Send request
            const response = await fetch('/api/chat', {
                method: 'POST',
                body: formData
            });
            
            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
            
            const data = await response.json();
            
            // Remove loading indicator
            removeMessage(loadingElement);
            
            // Add bot response
            addMessage(data.response, false);
            
            // Update context ID
            if (data.context_id) {
                contextId = data.context_id;
                updateContextIndicator();
            }
            
            // Handle branch suggestions
            if (data.branches && data.branches.length > 0) {
                const branchesDiv = document.createElement('div');
                branchesDiv.className = 'branch-suggestions';
                data.branches.forEach(branch => {
                    const hint = document.createElement('span');
                    hint.className = 'branch-hint';
                    hint.textContent = branch;
                    hint.onclick = () => {
                        elements.messageInput.value = branch;
                        elements.messageInput.focus();
                    };
                    branchesDiv.appendChild(hint);
                });
                elements.conversationWrapper.appendChild(branchesDiv);
            }
            
        } catch (error) {
            console.error('Error sending message:', error);
            
            // Remove loading indicator
            removeMessage(loadingElement);
            
            // Show error message
            const errorDiv = document.createElement('div');
            errorDiv.className = 'error-message';
            errorDiv.textContent = 'Failed to send message. Please try again.';
            elements.conversationWrapper.appendChild(errorDiv);
        } finally {
            isProcessing = false;
            elements.sendButton.disabled = false;
            elements.messageInput.focus();
        }
    }

    // ============================================
    // FILE HANDLING
    // ============================================
    
    /**
     * Handle file selection.
     * 
     * @param {Event} event - File input change event
     */
    function handleFileSelect(event) {
        const file = event.target.files[0];
        if (!file) return;
        
        // Check if it's an image
        if (!file.type.startsWith('image/')) {
            alert('Please select an image file.');
            return;
        }
        
        currentFile = file;
        
        // Show preview
        const reader = new FileReader();
        reader.onload = function(e) {
            elements.previewImage.src = e.target.result;
            elements.filePreview.style.display = 'flex';
        };
        reader.readAsDataURL(file);
    }

    /**
     * Clear selected file.
     */
    function clearFile() {
        currentFile = null;
        elements.fileInput.value = '';
        elements.filePreview.style.display = 'none';
        elements.previewImage.src = '';
    }

    // ============================================
    // UI HELPERS
    // ============================================
    
    /**
     * Adjust textarea height based on content.
     */
    function adjustTextareaHeight() {
        elements.messageInput.style.height = 'auto';
        elements.messageInput.style.height = Math.min(
            elements.messageInput.scrollHeight,
            120
        ) + 'px';
    }

    /**
     * Update context indicator in header.
     */
    function updateContextIndicator() {
        const indicator = document.querySelector('.context-indicator');
        if (indicator && contextId) {
            indicator.textContent = `CONTEXT ${contextId.slice(0, 8).toUpperCase()}`;
        }
    }

    // ============================================
    // EVENT LISTENERS
    // ============================================
    
    // Send button click
    elements.sendButton.addEventListener('click', () => {
        const message = elements.messageInput.value.trim();
        if (message || currentFile) {
            sendMessage(message || 'Analyze this image', currentFile);
        }
    });
    
    // Enter key to send (Shift+Enter for new line)
    elements.messageInput.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault();
            const message = elements.messageInput.value.trim();
            if (message || currentFile) {
                sendMessage(message || 'Analyze this image', currentFile);
            }
        }
    });
    
    // Auto-resize textarea
    elements.messageInput.addEventListener('input', adjustTextareaHeight);
    
    // File button click
    elements.fileButton.addEventListener('click', () => {
        elements.fileInput.click();
    });
    
    // File selection
    elements.fileInput.addEventListener('change', handleFileSelect);
    
    // Remove file
    elements.removeFile.addEventListener('click', clearFile);
    
    // Branch hint clicks
    document.addEventListener('click', (event) => {
        if (event.target.classList.contains('branch-hint')) {
            const branch = event.target.getAttribute('data-branch') || event.target.textContent;
            elements.messageInput.value = branch;
            elements.messageInput.focus();
        }
    });
    
    // Keyboard shortcuts
    document.addEventListener('keydown', (event) => {
        // Cmd/Ctrl + K to clear conversation
        if ((event.metaKey || event.ctrlKey) && event.key === 'k') {
            event.preventDefault();
            if (confirm('Clear conversation history?')) {
                conversation = [];
                contextId = null;
                const messages = elements.conversationWrapper.querySelectorAll(
                    '.message-bot:not(.welcome-message), .message-user, .branch-suggestions, .error-message'
                );
                messages.forEach(msg => msg.remove());
                updateContextIndicator();
            }
        }
        
        // Cmd/Ctrl + / to focus input
        if ((event.metaKey || event.ctrlKey) && event.key === '/') {
            event.preventDefault();
            elements.messageInput.focus();
        }
    });
    
    // ============================================
    // INITIALIZATION
    // ============================================
    
    // Focus input on load
    elements.messageInput.focus();
    
    // Set initial textarea height
    adjustTextareaHeight();
    
    // Log initialization
    console.log('Chat interface initialized');
    
})();

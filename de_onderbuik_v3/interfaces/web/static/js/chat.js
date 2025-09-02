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
     * Send a message to the backend with SSE streaming support.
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
            
            // Update context ID
            if (data.context_id) {
                contextId = data.context_id;
                updateContextIndicator();
            }
            
            // Check if we have an immediate response or need to stream/poll
            if (data.job_id && data.response === "Processing your request...") {
                // Try streaming first, fall back to polling if it fails
                try {
                    await streamResponse(data.job_id, loadingElement);
                } catch (error) {
                    console.log("Streaming failed, falling back to polling:", error);
                    await pollJobResult(data.job_id, loadingElement);
                }
            } else {
                // Immediate response
                removeMessage(loadingElement);
                
                // Add bot response
                addMessage(data.response, false);
                
                // Add citations if present
                if (data.citations && data.citations.length > 0) {
                    addCitations(data.citations);
                }
                
                // Add follow-up suggestions if present
                if (data.follow_up_suggestions && data.follow_up_suggestions.length > 0) {
                    addFollowUpSuggestions(data.follow_up_suggestions);
                }
                
                // Add metadata if present
                if (data.processing_time_ms || data.tokens_used) {
                    addMetadata({
                        processing_time_ms: data.processing_time_ms,
                        tokens_used: data.tokens_used
                    });
                }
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

    /**
     * Stream response using Server-Sent Events.
     * 
     * @param {string} jobId - Job ID for streaming
     * @param {HTMLElement} loadingElement - Loading indicator to replace
     */
    async function streamResponse(jobId, loadingElement) {
        return new Promise((resolve, reject) => {
            const eventSource = new EventSource(`/sse/chat/stream?job_id=${jobId}&session_id=${contextId || ''}`);
            let responseElement = null;
            let citations = [];
            let suggestions = [];
            let metadata = {};
            
            // Add timeout for SSE connection
            const timeout = setTimeout(() => {
                eventSource.close();
                reject(new Error('SSE timeout'));
            }, 10000); // 10 second timeout for SSE
            
            eventSource.addEventListener('status', function(event) {
                const data = JSON.parse(event.data);
                if (loadingElement && data.content) {
                    loadingElement.innerHTML = `<span class="typing-indicator">${data.content}</span>`;
                }
            });
            
            eventSource.addEventListener('content', function(event) {
                const data = JSON.parse(event.data);
                
                // Remove loading indicator and add response
                if (loadingElement) {
                    removeMessage(loadingElement);
                    loadingElement = null;
                }
                
                // Add the main response
                responseElement = addMessage(data.data, false);
            });
            
            eventSource.addEventListener('citation', function(event) {
                const citation = JSON.parse(event.data);
                citations.push(citation);
            });
            
            eventSource.addEventListener('suggestions', function(event) {
                const data = JSON.parse(event.data);
                suggestions = data.suggestions || [];
            });
            
            eventSource.addEventListener('metadata', function(event) {
                const data = JSON.parse(event.data);
                metadata = data;
            });
            
            eventSource.addEventListener('done', function(event) {
                clearTimeout(timeout); // Clear timeout on success
                
                // Add citations if any
                if (citations.length > 0) {
                    addCitations(citations);
                }
                
                // Add follow-up suggestions if any
                if (suggestions.length > 0) {
                    addFollowUpSuggestions(suggestions);
                }
                
                // Add metadata if any
                if (Object.keys(metadata).length > 0) {
                    addMetadata(metadata);
                }
                
                eventSource.close();
                resolve();
            });
            
            eventSource.addEventListener('error', function(event) {
                clearTimeout(timeout); // Clear timeout on error
                const data = JSON.parse(event.data);
                
                eventSource.close();
                reject(new Error(data.content || 'Stream error'));
            });
            
            eventSource.onerror = function(event) {
                clearTimeout(timeout); // Clear timeout on connection error
                console.error('EventSource failed:', event);
                eventSource.close();
                
                reject(new Error('Connection error'));
            };
        });
    }

    /**
     * Poll for job result as fallback when streaming fails.
     * 
     * @param {string} jobId - Job ID to poll
     * @param {HTMLElement} loadingElement - Loading indicator to replace
     */
    async function pollJobResult(jobId, loadingElement) {
        const maxAttempts = 60; // 60 attempts = 5 minutes max
        const pollInterval = 5000; // 5 seconds between polls
        let attempts = 0;
        
        return new Promise((resolve, reject) => {
            const poll = async () => {
                try {
                    attempts++;
                    
                    // Update loading message
                    if (loadingElement) {
                        loadingElement.innerHTML = `<span class="typing-indicator">Processing... (${attempts * 5}s)</span>`;
                    }
                    
                    const response = await fetch(`/api/jobs/${jobId}`);
                    if (!response.ok) {
                        throw new Error(`HTTP ${response.status}`);
                    }
                    
                    const job = await response.json();
                    
                    if (job.status === 'complete') {
                        // Remove loading indicator
                        if (loadingElement) {
                            removeMessage(loadingElement);
                        }
                        
                        // Add the response
                        if (job.result && job.result.response) {
                            addMessage(job.result.response, false);
                        }
                        
                        // Add citations if any
                        if (job.result && job.result.citations && job.result.citations.length > 0) {
                            addCitations(job.result.citations);
                        }
                        
                        // Add follow-up suggestions if any
                        if (job.result && job.result.follow_up_suggestions && job.result.follow_up_suggestions.length > 0) {
                            addFollowUpSuggestions(job.result.follow_up_suggestions);
                        }
                        
                        // Add metadata if any
                        if (job.result && (job.result.processing_time_ms || job.result.tokens_used)) {
                            addMetadata({
                                processing_time_ms: job.result.processing_time_ms,
                                tokens_used: job.result.tokens_used,
                                query_type: job.result.query_type,
                                search_results_count: job.result.search_results_count
                            });
                        }
                        
                        resolve();
                    } else if (job.status === 'error') {
                        // Remove loading indicator
                        if (loadingElement) {
                            removeMessage(loadingElement);
                        }
                        
                        // Show error
                        const errorDiv = document.createElement('div');
                        errorDiv.className = 'error-message';
                        errorDiv.textContent = job.error || 'Processing failed. Please try again.';
                        elements.conversationWrapper.appendChild(errorDiv);
                        
                        reject(new Error(job.error || 'Job failed'));
                    } else if (attempts >= maxAttempts) {
                        // Timeout
                        if (loadingElement) {
                            removeMessage(loadingElement);
                        }
                        
                        const errorDiv = document.createElement('div');
                        errorDiv.className = 'error-message';
                        errorDiv.textContent = 'Request timed out. Please try again.';
                        elements.conversationWrapper.appendChild(errorDiv);
                        
                        reject(new Error('Timeout'));
                    } else {
                        // Continue polling
                        setTimeout(poll, pollInterval);
                    }
                } catch (error) {
                    console.error('Polling error:', error);
                    
                    if (attempts >= maxAttempts) {
                        if (loadingElement) {
                            removeMessage(loadingElement);
                        }
                        
                        const errorDiv = document.createElement('div');
                        errorDiv.className = 'error-message';
                        errorDiv.textContent = 'Failed to get response. Please try again.';
                        elements.conversationWrapper.appendChild(errorDiv);
                        
                        reject(error);
                    } else {
                        // Retry polling
                        setTimeout(poll, pollInterval);
                    }
                }
            };
            
            // Start polling
            poll();
        });
    }

    /**
     * Add citations to the conversation.
     * 
     * @param {Array} citations - Array of citation objects
     */
    function addCitations(citations) {
        if (!citations || citations.length === 0) return;
        
        const citationsDiv = document.createElement('div');
        citationsDiv.className = 'citations-container';
        
        const header = document.createElement('div');
        header.className = 'citations-header';
        header.textContent = 'Sources:';
        citationsDiv.appendChild(header);
        
        citations.forEach(citation => {
            const citationDiv = document.createElement('div');
            citationDiv.className = 'citation';
            
            citationDiv.innerHTML = `
                <span class="citation-number">[${citation.number}]</span>
                <span class="citation-preview">${citation.preview}</span>
                <span class="citation-score">Score: ${(citation.score * 100).toFixed(1)}%</span>
            `;
            
            citationsDiv.appendChild(citationDiv);
        });
        
        elements.conversationWrapper.appendChild(citationsDiv);
        elements.conversationArea.scrollTop = elements.conversationArea.scrollHeight;
    }

    /**
     * Add follow-up suggestions to the conversation.
     * 
     * @param {Array} suggestions - Array of suggestion strings
     */
    function addFollowUpSuggestions(suggestions) {
        if (!suggestions || suggestions.length === 0) return;
        
        const suggestionsDiv = document.createElement('div');
        suggestionsDiv.className = 'follow-up-suggestions';
        
        const header = document.createElement('div');
        header.className = 'suggestions-header';
        header.textContent = 'Follow up:';
        suggestionsDiv.appendChild(header);
        
        const suggestionsContainer = document.createElement('div');
        suggestionsContainer.className = 'suggestions-container';
        
        suggestions.forEach(suggestion => {
            const suggestionDiv = document.createElement('div');
            suggestionDiv.className = 'suggestion-item';
            suggestionDiv.textContent = suggestion;
            suggestionDiv.onclick = () => {
                elements.messageInput.value = suggestion;
                elements.messageInput.focus();
            };
            suggestionsContainer.appendChild(suggestionDiv);
        });
        
        suggestionsDiv.appendChild(suggestionsContainer);
        elements.conversationWrapper.appendChild(suggestionsDiv);
        elements.conversationArea.scrollTop = elements.conversationArea.scrollHeight;
    }

    /**
     * Add metadata information to the conversation.
     * 
     * @param {Object} metadata - Metadata object with processing info
     */
    function addMetadata(metadata) {
        if (!metadata || Object.keys(metadata).length === 0) return;
        
        const metadataDiv = document.createElement('div');
        metadataDiv.className = 'metadata-container';
        
        let metadataText = '';
        
        if (metadata.processing_time_ms) {
            metadataText += `⏱️ ${metadata.processing_time_ms}ms`;
        }
        
        if (metadata.tokens_used) {
            metadataText += metadataText ? ` • 🔤 ${metadata.tokens_used} tokens` : `🔤 ${metadata.tokens_used} tokens`;
        }
        
        if (metadata.query_type) {
            metadataText += metadataText ? ` • 🎯 ${metadata.query_type}` : `🎯 ${metadata.query_type}`;
        }
        
        if (metadata.search_results_count !== undefined) {
            metadataText += metadataText ? ` • 🔍 ${metadata.search_results_count} sources` : `🔍 ${metadata.search_results_count} sources`;
        }
        
        if (metadataText) {
            metadataDiv.textContent = metadataText;
            elements.conversationWrapper.appendChild(metadataDiv);
            elements.conversationArea.scrollTop = elements.conversationArea.scrollHeight;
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
    
    // Follow-up suggestion clicks (handled in addFollowUpSuggestions function)
    
    // Keyboard shortcuts
    document.addEventListener('keydown', (event) => {
        // Cmd/Ctrl + K to clear conversation
        if ((event.metaKey || event.ctrlKey) && event.key === 'k') {
            event.preventDefault();
            if (confirm('Clear conversation history?')) {
                conversation = [];
                contextId = null;
                const messages = elements.conversationWrapper.querySelectorAll(
                    '.message-bot:not(.welcome-message), .message-user, .follow-up-suggestions, .citations-container, .metadata-container, .error-message'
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

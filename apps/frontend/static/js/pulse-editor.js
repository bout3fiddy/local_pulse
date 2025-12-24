/**
 * Pulse Script Editor
 * 
 * Split-view markdown editor for editing Pulse Script documents.
 * Left: Markdown textarea editor
 * Right: Live preview rendered via PulseRenderer
 * 
 * Features:
 * - Live preview updates on input
 * - Debounced rendering for performance
 * - Save/Cancel actions
 * - Full-screen editing mode
 */

(function() {
    'use strict';
    
    // Configuration
    const DEBOUNCE_DELAY = 300; // ms delay before re-rendering preview
    
    // State
    let currentPosterId = null;
    let originalPulseScript = null;
    let editorModal = null;
    let debounceTimeout = null;
    
    /**
     * Create the editor modal HTML structure.
     * @returns {HTMLElement} The modal element
     */
    function createEditorModal() {
        const modal = document.createElement('div');
        modal.id = 'pulse-editor-modal';
        modal.className = 'pulse-editor-modal';
        modal.innerHTML = `
            <div class="pulse-editor-overlay"></div>
            <div class="pulse-editor-container">
                <div class="pulse-editor-header">
                    <h2 class="pulse-editor-title">[ EDIT PULSE SCRIPT ]</h2>
                    <div class="pulse-editor-actions">
                        <button class="btn btn--secondary pulse-editor-cancel" aria-label="Cancel">
                            CANCEL
                        </button>
                        <button class="btn btn--primary pulse-editor-save" aria-label="Save">
                            SAVE
                        </button>
                    </div>
                </div>
                <div class="pulse-editor-split">
                    <div class="pulse-editor-pane pulse-editor-source">
                        <div class="pulse-editor-pane-header">
                            <span>PULSE SCRIPT MARKDOWN</span>
                        </div>
                        <textarea class="pulse-editor-textarea" placeholder="Enter Pulse Script markdown..."></textarea>
                    </div>
                    <div class="pulse-editor-divider"></div>
                    <div class="pulse-editor-pane pulse-editor-preview">
                        <div class="pulse-editor-pane-header">
                            <span>LIVE PREVIEW</span>
                        </div>
                        <div class="pulse-editor-preview-content pulse-script-rendered"></div>
                    </div>
                </div>
            </div>
        `;
        
        document.body.appendChild(modal);
        return modal;
    }
    
    /**
     * Get or create the editor modal.
     * @returns {HTMLElement} The modal element
     */
    function getEditorModal() {
        if (!editorModal) {
            editorModal = document.getElementById('pulse-editor-modal');
            if (!editorModal) {
                editorModal = createEditorModal();
                setupEditorEventListeners(editorModal);
            }
        }
        return editorModal;
    }
    
    /**
     * Set up event listeners for the editor.
     * @param {HTMLElement} modal - The modal element
     */
    function setupEditorEventListeners(modal) {
        const overlay = modal.querySelector('.pulse-editor-overlay');
        const cancelBtn = modal.querySelector('.pulse-editor-cancel');
        const saveBtn = modal.querySelector('.pulse-editor-save');
        const textarea = modal.querySelector('.pulse-editor-textarea');
        
        // Close on overlay click
        overlay.addEventListener('click', () => {
            confirmClose();
        });
        
        // Cancel button
        cancelBtn.addEventListener('click', () => {
            confirmClose();
        });
        
        // Save button
        saveBtn.addEventListener('click', () => {
            savePulseScript();
        });
        
        // Live preview on input (debounced)
        textarea.addEventListener('input', () => {
            clearTimeout(debounceTimeout);
            debounceTimeout = setTimeout(() => {
                updatePreview(textarea.value);
            }, DEBOUNCE_DELAY);
        });
        
        // Handle Escape key
        modal.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') {
                confirmClose();
            }
        });
        
        // Handle Ctrl/Cmd+S to save
        textarea.addEventListener('keydown', (e) => {
            if ((e.ctrlKey || e.metaKey) && e.key === 's') {
                e.preventDefault();
                savePulseScript();
            }
        });
    }
    
    /**
     * Update the preview pane with rendered Pulse Script.
     * @param {string} pulseScript - The Pulse Script markdown content
     */
    function updatePreview(pulseScript) {
        const modal = getEditorModal();
        const previewContent = modal.querySelector('.pulse-editor-preview-content');
        
        if (!pulseScript || !pulseScript.trim()) {
            previewContent.innerHTML = '<p style="color: var(--fg-tertiary); font-style: italic;">Start typing to see preview...</p>';
            return;
        }
        
        if (window.PulseRenderer) {
            try {
                const renderedHtml = window.PulseRenderer.render(pulseScript);
                if (renderedHtml) {
                    previewContent.innerHTML = renderedHtml;
                } else {
                    previewContent.innerHTML = '<p style="color: var(--accent-red);">Error rendering preview</p>';
                }
            } catch (e) {
                previewContent.innerHTML = '<p style="color: var(--accent-red);">Error: ' + escapeHtml(e.message) + '</p>';
            }
        } else {
            previewContent.innerHTML = '<p style="color: var(--accent-red);">PulseRenderer not available</p>';
        }
    }
    
    /**
     * Escape HTML special characters for safe display.
     * @param {string} str - String to escape
     * @returns {string} Escaped string
     */
    function escapeHtml(str) {
        const div = document.createElement('div');
        div.textContent = str;
        return div.innerHTML;
    }
    
    /**
     * Check if there are unsaved changes.
     * @returns {boolean} True if there are changes
     */
    function hasUnsavedChanges() {
        const modal = getEditorModal();
        const textarea = modal.querySelector('.pulse-editor-textarea');
        return textarea.value !== originalPulseScript;
    }
    
    /**
     * Confirm close if there are unsaved changes.
     */
    function confirmClose() {
        if (hasUnsavedChanges()) {
            // Use the cancel confirmation modal if available
            if (window.CancelConfirmationModal && window.CancelConfirmationModal.show) {
                window.CancelConfirmationModal.show(
                    () => closeEditor(),
                    null,
                    'You have unsaved changes to this Pulse Script. Are you sure you want to discard them?'
                );
            } else if (confirm('You have unsaved changes. Are you sure you want to discard them?')) {
                closeEditor();
            }
        } else {
            closeEditor();
        }
    }
    
    /**
     * Close the editor modal.
     */
    function closeEditor() {
        const modal = getEditorModal();
        modal.classList.remove('is-visible');
        document.body.classList.remove('pulse-editor-open');
        currentPosterId = null;
        originalPulseScript = null;
    }
    
    /**
     * Save the Pulse Script to the server.
     */
    async function savePulseScript() {
        if (!currentPosterId) {
            showToast('Error: No poster selected', 'error');
            return;
        }
        
        const modal = getEditorModal();
        const textarea = modal.querySelector('.pulse-editor-textarea');
        const saveBtn = modal.querySelector('.pulse-editor-save');
        const newPulseScript = textarea.value;
        
        // Disable save button during request
        saveBtn.disabled = true;
        saveBtn.textContent = 'SAVING...';
        
        try {
            const response = await fetch(`/api/events/${currentPosterId}/pulse-script`, {
                method: 'PUT',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    compiled_pulse_script: newPulseScript
                })
            });
            
            if (!response.ok) {
                const errorData = await response.json().catch(() => ({}));
                throw new Error(errorData.detail || `HTTP ${response.status}`);
            }
            
            // Success - update original and close
            originalPulseScript = newPulseScript;
            showToast('Pulse Script saved successfully', 'success');
            closeEditor();
            
            // Refresh the page or update the displayed content
            if (window.EventExpander && window.EventExpander.refreshCard) {
                window.EventExpander.refreshCard(currentPosterId);
            } else {
                // Fallback: reload the page
                location.reload();
            }
            
        } catch (error) {
            showToast('Failed to save: ' + error.message, 'error');
        } finally {
            saveBtn.disabled = false;
            saveBtn.textContent = 'SAVE';
        }
    }
    
    /**
     * Show a toast notification.
     * @param {string} message - Message to display
     * @param {string} type - Toast type (success, error, info)
     */
    function showToast(message, type) {
        // Use global toast function if available
        if (window.showToast) {
            window.showToast(message, type);
            return;
        }
        
        // Fallback: create simple toast
        const container = document.getElementById('toast-container') || document.body;
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;
        toast.textContent = message;
        toast.style.cssText = `
            position: fixed;
            bottom: 20px;
            right: 20px;
            padding: 12px 24px;
            background: var(--bg-tertiary);
            border: 1px solid ${type === 'error' ? 'var(--accent-red)' : 'var(--accent-green)'};
            color: ${type === 'error' ? 'var(--accent-red)' : 'var(--accent-green)'};
            z-index: 10001;
            font-family: var(--font-mono);
            font-size: 0.9em;
        `;
        container.appendChild(toast);
        
        setTimeout(() => {
            toast.remove();
        }, 3000);
    }
    
    /**
     * Open the Pulse Script editor for a poster.
     * @param {string} posterId - The poster ID
     * @param {string} pulseScript - The current Pulse Script content
     */
    function openEditor(posterId, pulseScript) {
        currentPosterId = posterId;
        originalPulseScript = pulseScript || '';
        
        const modal = getEditorModal();
        const textarea = modal.querySelector('.pulse-editor-textarea');
        
        // Set initial content
        textarea.value = originalPulseScript;
        
        // Show modal
        modal.classList.add('is-visible');
        document.body.classList.add('pulse-editor-open');
        
        // Update preview
        updatePreview(originalPulseScript);
        
        // Focus textarea
        setTimeout(() => textarea.focus(), 100);
    }
    
    /**
     * Fetch and open editor for a poster ID.
     * @param {string} posterId - The poster ID
     */
    async function openEditorForPoster(posterId) {
        try {
            // Fetch current Pulse Script from API
            const response = await fetch(`/api/events/${posterId}`);
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }
            
            const data = await response.json();
            const pulseScript = data.poster?.compiled_pulse_script || '';
            
            openEditor(posterId, pulseScript);
            
        } catch (error) {
            showToast('Failed to load Pulse Script: ' + error.message, 'error');
        }
    }
    
    // Export public API
    window.PulseEditor = {
        open: openEditor,
        openForPoster: openEditorForPoster,
        close: closeEditor,
        hasUnsavedChanges: hasUnsavedChanges
    };
    
})();


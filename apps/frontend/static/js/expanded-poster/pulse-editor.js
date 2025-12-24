/**
 * Pulse Script Editor
 *
 * Split-view markdown editor for editing Pulse Script documents.
 * Features:
 * - Desktop: Split view (source | preview)
 * - Mobile: Toggle view (source OR preview)
 * - Live preview updates on input
 * - Debounced rendering for performance
 * - Save/Cancel actions
 * - Keyboard shortcuts (Ctrl/Cmd+S, Escape)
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
    let _currentView = 'source'; // 'source' or 'preview' for mobile toggle (tracked for future use)

    /**
     * Detect if viewport is mobile (for initial view state).
     * @returns {boolean} True if mobile viewport
     */
    function isMobileViewport() {
        return window.innerWidth <= 768;
    }

    /**
     * Create the editor modal HTML structure using design system classes.
     * @returns {HTMLElement} The modal element
     */
    function createEditorModal() {
        const modal = document.createElement('div');
        modal.id = 'pulse-editor-modal';
        modal.className = 'split-editor-modal';
        modal.innerHTML = `
            <div class="split-editor-overlay"></div>
            <div class="split-editor">
                <div class="split-editor__header">
                    <h2 class="split-editor__title">[ EDIT PULSE SCRIPT ]</h2>

                    <!-- Mobile Toggle Buttons -->
                    <div class="split-editor__toggle">
                        <button class="split-editor__toggle-btn split-editor__toggle-btn--active" data-view="source">
                            EDIT
                        </button>
                        <button class="split-editor__toggle-btn" data-view="preview">
                            PREVIEW
                        </button>
                    </div>

                    <!-- Action Buttons -->
                    <div class="split-editor__actions">
                        <button class="btn btn--secondary split-editor__cancel" aria-label="Cancel">
                            CANCEL
                        </button>
                        <button class="btn btn--primary split-editor__save" aria-label="Save">
                            SAVE
                        </button>
                    </div>
                </div>

                <div class="split-editor__content">
                    <!-- Source Pane -->
                    <div class="split-editor__pane split-editor__pane--source split-editor__pane--active">
                        <div class="split-editor__pane-header">
                            PULSE SCRIPT MARKDOWN
                        </div>
                        <textarea class="split-editor__textarea" placeholder="Enter Pulse Script markdown..."></textarea>
                    </div>

                    <!-- Divider (desktop only) -->
                    <div class="split-editor__divider"></div>

                    <!-- Preview Pane -->
                    <div class="split-editor__pane split-editor__pane--preview">
                        <div class="split-editor__pane-header">
                            LIVE PREVIEW
                        </div>
                        <div class="split-editor__preview-content pulse-script-rendered"></div>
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
        const overlay = modal.querySelector('.split-editor-overlay');
        const cancelBtn = modal.querySelector('.split-editor__cancel');
        const saveBtn = modal.querySelector('.split-editor__save');
        const textarea = modal.querySelector('.split-editor__textarea');
        const toggleBtns = modal.querySelectorAll('.split-editor__toggle-btn');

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

        // Mobile toggle buttons
        toggleBtns.forEach(btn => {
            btn.addEventListener('click', () => {
                const view = btn.dataset.view;
                toggleView(view);
            });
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

        // Handle window resize - reset view on desktop
        window.addEventListener('resize', () => {
            if (!isMobileViewport()) {
                // On desktop, show both panes
                const panes = modal.querySelectorAll('.split-editor__pane');
                panes.forEach(pane => pane.classList.add('split-editor__pane--active'));
            }
        });
    }

    /**
     * Toggle between source and preview on mobile.
     * @param {string} view - 'source' or 'preview'
     */
    function toggleView(view) {
        const modal = getEditorModal();
        const sourcePane = modal.querySelector('.split-editor__pane--source');
        const previewPane = modal.querySelector('.split-editor__pane--preview');
        const toggleBtns = modal.querySelectorAll('.split-editor__toggle-btn');

        _currentView = view;

        // Update active panes
        if (view === 'source') {
            sourcePane.classList.add('split-editor__pane--active');
            previewPane.classList.remove('split-editor__pane--active');
        } else {
            sourcePane.classList.remove('split-editor__pane--active');
            previewPane.classList.add('split-editor__pane--active');

            // Update preview when switching to preview view
            const textarea = modal.querySelector('.split-editor__textarea');
            updatePreview(textarea.value);
        }

        // Update button states
        toggleBtns.forEach(btn => {
            if (btn.dataset.view === view) {
                btn.classList.add('split-editor__toggle-btn--active');
            } else {
                btn.classList.remove('split-editor__toggle-btn--active');
            }
        });
    }

    /**
     * Update the preview pane with rendered Pulse Script.
     * @param {string} pulseScript - The Pulse Script markdown content
     */
    function updatePreview(pulseScript) {
        const modal = getEditorModal();
        const previewContent = modal.querySelector('.split-editor__preview-content');

        if (!pulseScript || !pulseScript.trim()) {
            previewContent.innerHTML = '<div class="split-editor__preview-empty">Start typing to see preview...</div>';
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
        const textarea = modal.querySelector('.split-editor__textarea');
        return textarea.value !== originalPulseScript;
    }

    /**
     * Confirm close if there are unsaved changes.
     */
    async function confirmClose() {
        if (hasUnsavedChanges()) {
            // Use the cancel confirmation modal if available
            if (window.CancelConfirmModal && window.CancelConfirmModal.show) {
                const confirmed = await window.CancelConfirmModal.show();
                if (confirmed) {
                    closeEditor();
                }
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
        _currentView = 'source';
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
        const textarea = modal.querySelector('.split-editor__textarea');
        const newPulseScript = textarea.value;
        const savedPosterId = currentPosterId; // Save before closing

        try {
            // Save to database first (with auth)
            const fetchFn = window.Auth && window.Auth.authFetch ? window.Auth.authFetch : fetch;
            const response = await fetchFn(`/api/events/${savedPosterId}/pulse-script`, {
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

            // Success - update original and close editor
            originalPulseScript = newPulseScript;
            closeEditor();

            // Immediately refresh the card to show new content
            if (window.EventExpander && window.EventExpander.refreshCard) {
                await window.EventExpander.refreshCard(savedPosterId);
            }

            showToast('Pulse Script saved successfully', 'success');

        } catch (error) {
            showToast('Failed to save: ' + error.message, 'error');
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
        const textarea = modal.querySelector('.split-editor__textarea');

        // Set initial content
        textarea.value = originalPulseScript;

        // Show modal
        modal.classList.add('is-visible');
        document.body.classList.add('pulse-editor-open');

        // Set initial view based on viewport
        if (isMobileViewport()) {
            toggleView('source'); // Start with source on mobile
        } else {
            // Desktop: show both panes
            const panes = modal.querySelectorAll('.split-editor__pane');
            panes.forEach(pane => pane.classList.add('split-editor__pane--active'));
        }

        // Update preview
        updatePreview(originalPulseScript);

        // Focus textarea
        setTimeout(() => textarea.focus(), 100);
    }

    /**
     * Check if user can edit a poster.
     * @param {string} posterId - The poster ID
     * @returns {Promise<boolean>} True if user can edit
     */
    async function checkCanEdit(posterId) {
        try {
            if (!window.Auth || !window.Auth.isAuthenticated()) {
                return false;
            }

            const token = await window.Auth.getAccessToken();
            if (!token) {
                return false;
            }

            const response = await window.Auth.authFetch(`/api/poster/${posterId}/can-edit`);
            if (!response.ok) {
                return false;
            }

            const data = await response.json();
            return data.can_edit === true;
        } catch (error) {
            console.error('Error checking edit permission:', error);
            return false;
        }
    }

    /**
     * Fetch and open editor for a poster ID.
     * @param {string} posterId - The poster ID
     */
    async function openEditorForPoster(posterId) {
        try {
            // Check if user can edit first
            const canEdit = await checkCanEdit(posterId);
            if (!canEdit) {
                showToast('You do not have permission to edit this poster', 'error');
                return;
            }

            // Fetch current Pulse Script from API (with auth)
            const fetchFn = window.Auth && window.Auth.authFetch ? window.Auth.authFetch : fetch;
            const response = await fetchFn(`/api/events/${posterId}`);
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
        hasUnsavedChanges: hasUnsavedChanges,
        checkCanEdit: checkCanEdit
    };

})();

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

    // @venue feature state
    let cursorTracker = null;
    let venueAutocomplete = null;
    let isEditingVenue = false; // Flag to prevent re-render while venue input is focused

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
            // @venue pattern detection (show autocomplete dropdown)
            if (cursorTracker && venueAutocomplete) {
                const pattern = cursorTracker.detectPattern();
                if (pattern && pattern.matched && !venueAutocomplete.visible()) {
                    // Show autocomplete dropdown at cursor
                    venueAutocomplete.show(pattern);
                } else if (!pattern && venueAutocomplete.visible()) {
                    // Hide autocomplete if pattern no longer matches
                    venueAutocomplete.hide();
                }
            }

            // Debounced preview update
            clearTimeout(debounceTimeout);
            debounceTimeout = setTimeout(() => {
                updatePreview(textarea.value);
                makeEntityCardsEditable(); // Always make venue cards editable after preview update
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

        // Initialize @venue feature components
        if (window.CursorTracker && window.VenueAutocomplete) {
            cursorTracker = new window.CursorTracker(textarea);
            venueAutocomplete = new window.VenueAutocomplete(textarea, cursorTracker, (pattern) => {
                // On completion: insert template and show editable entity card
                const template = '[Venue Name](@venue), Address';
                cursorTracker.insertText(template, pattern.start, pattern.end);

                // Mobile: auto-toggle to preview to see the entity card
                if (isMobileViewport()) {
                    toggleView('preview');
                }

                // Trigger preview update to render the entity card
                setTimeout(() => {
                    updatePreview(textarea.value);
                    makeEntityCardsEditable();
                }, 100);
            });
        }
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
        if (isEditingVenue) {
            return;
        }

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
     * Make venue entities in preview editable for placeholder values.
     * Detects inline venue chips with "Venue Name" placeholder and transforms to editable section.
     */
    function makeEntityCardsEditable() {
        const modal = getEditorModal();
        const previewContent = modal.querySelector('.split-editor__preview-content');
        const textarea = modal.querySelector('.split-editor__textarea');

        let venueChips = previewContent.querySelectorAll('.expanded-venue-inline[data-entity-type="venue"]');

        if (venueChips.length === 0) {
            venueChips = previewContent.querySelectorAll('.expanded-venue-inline');
        }

        venueChips.forEach((chip) => {
            const nameText = chip.textContent.trim();

            if (nameText.includes('VENUE NAME') || nameText.includes('Venue Name')) {
                transformToEditableVenue(chip, textarea);
            }
        });
    }

    /**
     * Transform inline venue chip into editable venue section with Google Places search.
     * @param {HTMLElement} chip - The inline venue chip
     * @param {HTMLTextAreaElement} textarea - The textarea to update
     */
    function transformToEditableVenue(chip, textarea) {
        isEditingVenue = true;

        const venueSection = document.createElement('div');
        venueSection.className = 'expanded-venue-section editable-venue';
        venueSection.innerHTML = `
            <span class="expanded-section-header">[ VENUE ]</span>
            <div class="expanded-venue-info">
                <input type="text"
                       class="venue-edit-input"
                       placeholder="Search for venue..."
                       value="">
            </div>
        `;

        chip.replaceWith(venueSection);

        const venueInput = venueSection.querySelector('.venue-edit-input');
        if (venueInput) {
            venueInput.addEventListener('focus', () => {
                isEditingVenue = true;
            });

            venueInput.addEventListener('blur', () => {
                setTimeout(() => {
                    if (document.activeElement !== venueInput) {
                        isEditingVenue = false;
                    }
                }, 200);
            });

            requestAnimationFrame(() => {
                if (venueInput.isConnected) {
                    initializeVenueAutocomplete(venueInput, textarea);
                    venueInput.focus();
                } else {
                    isEditingVenue = false;
                }
            });
        } else {
            isEditingVenue = false;
        }
    }

    /**
     * Initialize Google Places Autocomplete on venue input (production config).
     * @param {HTMLInputElement} input - Input element
     * @param {HTMLTextAreaElement} textarea - The textarea to update
     */
    async function initializeVenueAutocomplete(input, textarea) {
        if (!input.isConnected) {
            return;
        }

        let attempts = 0;
        const maxAttempts = 10;
        while (input.offsetParent === null && attempts < maxAttempts) {
            await new Promise(resolve => setTimeout(resolve, 100));
            attempts++;
        }

        const apiAvailable = await waitForGooglePlacesAPI();

        if (!apiAvailable) {
            showVenueError(input, 'Venue autocomplete unavailable. You can still type manually.');
            return;
        }

        try {
            const autocomplete = new window.google.maps.places.Autocomplete(input, {
                types: ['establishment'],
                componentRestrictions: { country: 'nl' },
                fields: ['place_id', 'name', 'formatted_address', 'geometry']
            });

            autocomplete.addListener('place_changed', () => {
                const place = autocomplete.getPlace();

                if (place && place.place_id) {
                    const venueName = place.name || 'Venue';
                    const venueAddress = place.formatted_address || 'Address';

                    input.dataset.placeId = place.place_id;
                    input.dataset.placeName = venueName;
                    input.dataset.placeAddress = venueAddress;

                    isEditingVenue = false;
                    updateMarkdownVenue(textarea, venueName, venueAddress);
                }
            });

            input.focus();
        } catch (error) {
            showVenueError(input, 'Failed to initialize autocomplete.');
        }
    }

    /**
     * Wait for Google Places API to load with retry logic.
     * @param {number} maxAttempts - Maximum retry attempts
     * @param {number} initialDelay - Initial delay in ms
     * @param {number} maxDelay - Maximum delay in ms
     * @returns {Promise<boolean>} True if API available
     */
    async function waitForGooglePlacesAPI(maxAttempts = 10, initialDelay = 100, maxDelay = 1000) {
        return new Promise((resolve) => {
            let attempts = 0;
            let currentDelay = initialDelay;

            const checkAPI = () => {
                attempts++;

                if (window.google && window.google.maps && window.google.maps.places) {
                    resolve(true);
                    return;
                }

                if (attempts >= maxAttempts) {
                    resolve(false);
                    return;
                }

                // Exponential backoff with max cap
                currentDelay = Math.min(currentDelay * 1.5, maxDelay);
                setTimeout(checkAPI, currentDelay);
            };

            checkAPI();
        });
    }

    /**
     * Show error message for venue autocomplete.
     * @param {HTMLInputElement} input - Input element
     * @param {string} message - Error message
     */
    function showVenueError(input, message) {
        const errorEl = document.createElement('div');
        errorEl.className = 'venue-autocomplete-error';
        errorEl.style.cssText = `
            font-size: 0.85em;
            color: var(--accent-yellow);
            margin-top: 0.5em;
            padding: 0.5em;
            background: rgba(255, 215, 0, 0.1);
            border-left: 2px solid var(--accent-yellow);
        `;
        errorEl.textContent = `⚠️ ${message}`;

        const container = input.parentElement;
        if (container) {
            container.appendChild(errorEl);
        }
    }

    /**
     * Update markdown source with venue data.
     * Finds [Venue Name](@venue), Address and replaces it.
     * @param {HTMLTextAreaElement} textarea - The textarea
     * @param {string} venueName - The venue name
     * @param {string} venueAddress - The venue address
     */
    function updateMarkdownVenue(textarea, venueName, venueAddress) {
        const currentValue = textarea.value;

        // Find the pattern [Venue Name](@venue), Address or similar placeholders
        const pattern = /\[(Venue Name|enter name)\]\(@venue\),?\s*(Address|enter address)?/gi;

        const newValue = currentValue.replace(pattern, `[${venueName}](@venue), ${venueAddress}`);

        if (newValue !== currentValue) {
            textarea.value = newValue;

            // Trigger input event to update preview
            const inputEvent = new Event('input', { bubbles: true });
            textarea.dispatchEvent(inputEvent);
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

        // Cleanup @venue autocomplete if visible
        if (venueAutocomplete && venueAutocomplete.visible()) {
            venueAutocomplete.hide();
        }

        // Reset venue editing flag
        isEditingVenue = false;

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

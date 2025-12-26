/**
 * Venue Search Modal
 *
 * Modal component that appears in the preview pane for searching venues
 * via Google Places API. Provides interactive back-and-forth editing.
 */

(function() {
    'use strict';

    class VenueSearchModal {
        /**
         * @param {HTMLElement} previewPane - The preview pane element where modal will appear
         * @param {Object} options - Configuration options
         * @param {Function} options.onSelect - Callback when venue is selected (venueText) => void
         * @param {Function} options.onClose - Callback when modal is closed () => void
         */
        constructor(previewPane, options = {}) {
            if (!previewPane) {
                throw new Error('VenueSearchModal requires a preview pane element');
            }

            this.previewPane = previewPane;
            this.onSelect = options.onSelect || (() => {});
            this.onClose = options.onClose || (() => {});

            this._isVisible = false;
            this.modalElement = null;
            this.inputElement = null;
            this.autocompleteInstance = null;
        }

        /**
         * Check if modal is currently visible.
         * @returns {boolean}
         */
        isVisible() {
            return this._isVisible;
        }

        /**
         * Create the modal HTML structure.
         * @returns {HTMLElement} Modal element
         */
        createModal() {
            const modal = document.createElement('div');
            modal.className = 'venue-search-modal';
            modal.innerHTML = `
                <div class="venue-search-modal__header">
                    <h3 class="venue-search-modal__title">[ SEARCH VENUE ]</h3>
                    <button class="venue-search-modal__close" aria-label="Close">✕</button>
                </div>
                <div class="venue-search-modal__body">
                    <button class="venue-search-modal__template-btn">
                        Use Template: [Venue Name](@venue), Address
                    </button>
                    <div class="venue-search-modal__divider">OR</div>
                    <input type="text"
                           class="venue-search-modal__input"
                           placeholder="Search for a venue..."
                           aria-label="Venue search" />
                    <div class="venue-search-modal__hint">
                        Search venues via Google Places
                    </div>
                </div>
            `;

            // Get input and button references
            this.inputElement = modal.querySelector('.venue-search-modal__input');
            const closeButton = modal.querySelector('.venue-search-modal__close');
            const templateButton = modal.querySelector('.venue-search-modal__template-btn');

            // Event listeners
            closeButton.addEventListener('click', () => this.close());

            // Template button - insert placeholder text
            templateButton.addEventListener('click', () => {
                const templateText = '[Venue Name](@venue), Address';
                this.onSelect(templateText);
                this.close();
            });

            // Handle Escape key
            modal.addEventListener('keydown', (e) => {
                if (e.key === 'Escape') {
                    e.preventDefault();
                    this.close();
                }
            });

            return modal;
        }

        /**
         * Show the modal in the preview pane.
         */
        show() {
            // Create modal if it doesn't exist
            if (!this.modalElement) {
                this.modalElement = this.createModal();
            }

            // Append to preview pane
            this.previewPane.appendChild(this.modalElement);
            this._isVisible = true;

            // Setup Google Places autocomplete
            this.setupGooglePlaces(this.inputElement);

            // Focus input after brief delay (allows render to complete)
            setTimeout(() => {
                if (this.inputElement) {
                    this.inputElement.focus();
                }
            }, 100);
        }

        /**
         * Close the modal and restore preview pane.
         */
        close() {
            if (!this._isVisible) {
                return;
            }

            // Remove modal from DOM
            if (this.modalElement && this.modalElement.parentNode) {
                this.modalElement.parentNode.removeChild(this.modalElement);
            }

            // Cleanup autocomplete instance
            if (this.autocompleteInstance && typeof this.autocompleteInstance.destroy === 'function') {
                this.autocompleteInstance.destroy();
                this.autocompleteInstance = null;
            }

            this._isVisible = false;

            // Call onClose callback
            this.onClose();
        }

        /**
         * Setup Google Places Autocomplete on the input field.
         * @param {HTMLInputElement} input - The input element
         */
        setupGooglePlaces(input) {
            if (!input) {
                return;
            }

            if (window.Autocomplete && window.Autocomplete.createGooglePlacesAutocomplete) {
                try {
                    this.autocompleteInstance = window.Autocomplete.createGooglePlacesAutocomplete(input, {
                        onPlaceSelect: (place) => this.handleVenueSelect(place)
                    });
                    return;
                } catch (e) {
                    // Fall through to direct API
                }
            }

            if (window.google && window.google.maps && window.google.maps.places) {
                try {
                    const autocomplete = new window.google.maps.places.Autocomplete(input, {
                        types: ['establishment'],
                        componentRestrictions: { country: 'nl' },
                        fields: ['place_id', 'name', 'formatted_address', 'geometry']
                    });

                    autocomplete.addListener('place_changed', () => {
                        const place = autocomplete.getPlace();
                        if (place && place.place_id) {
                            this.handleVenueSelect(place);
                        }
                    });

                    this.autocompleteInstance = autocomplete;
                } catch (e) {
                    this.showError('Google Places API not available');
                }
            } else {
                this.showError('Google Places API not loaded. Please refresh the page.');
            }
        }

        /**
         * Handle venue selection from Google Places.
         * @param {Object} place - Google Places place object
         */
        handleVenueSelect(place) {
            if (!place || !place.name) {
                return;
            }

            const venueText = this.formatVenueText(place);

            // Call onSelect callback with formatted text
            this.onSelect(venueText);

            // Close modal
            this.close();
        }

        /**
         * Format venue data for insertion into editor.
         * @param {Object} place - Google Places place object
         * @returns {string} Formatted venue text
         */
        formatVenueText(place) {
            const name = place.name || 'Venue';
            const address = place.formatted_address || 'Address not available';

            return `[${name}](@venue), ${address}`;
        }

        /**
         * Show error message in modal body.
         * @param {string} message - Error message
         */
        showError(message) {
            if (!this.modalElement) {
                return;
            }

            const body = this.modalElement.querySelector('.venue-search-modal__body');
            if (body) {
                const errorDiv = document.createElement('div');
                errorDiv.className = 'venue-search-modal__error';
                errorDiv.style.cssText = `
                    color: var(--accent-red);
                    margin-top: var(--space-3);
                    font-size: var(--font-size-sm);
                `;
                errorDiv.textContent = message;
                body.appendChild(errorDiv);

                // Disable input
                if (this.inputElement) {
                    this.inputElement.disabled = true;
                }
            }
        }
    }

    // Export to global scope
    window.VenueSearchModal = VenueSearchModal;

})();

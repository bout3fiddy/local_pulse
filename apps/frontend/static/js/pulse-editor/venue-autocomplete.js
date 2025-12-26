/**
 * Venue Autocomplete
 *
 * Provides inline autocomplete for @venue mentions in the Pulse Script editor.
 * Shows a dropdown near cursor when user types @v, allows Tab completion.
 */

(function() {
    'use strict';

    class VenueAutocomplete {
        /**
         * @param {HTMLTextAreaElement} textarea - The textarea element
         * @param {CursorTracker} cursorTracker - Cursor tracker instance
         * @param {Function} onComplete - Callback when @venue is completed (pattern) => void
         */
        constructor(textarea, cursorTracker, onComplete) {
            this.textarea = textarea;
            this.cursorTracker = cursorTracker;
            this.onComplete = onComplete;

            this.dropdown = null;
            this.ghostText = null;
            this.isVisible = false;

            this.createDropdown();
            this.createGhostText();
            this.setupEventListeners();
        }

        /**
         * Create ghost text overlay for inline completion.
         */
        createGhostText() {
            this.ghostText = document.createElement('div');
            this.ghostText.className = 'venue-ghost-text';
            this.ghostText.style.cssText = `
                position: fixed;
                pointer-events: none;
                color: var(--accent-cyan);
                opacity: 0.7;
                font-family: var(--font-mono);
                font-weight: 700;
                white-space: nowrap;
                display: none;
                z-index: 10000;
            `;

            // Append to body for fixed positioning
            document.body.appendChild(this.ghostText);
        }

        /**
         * Create the autocomplete dropdown element.
         */
        createDropdown() {
            this.dropdown = document.createElement('div');
            this.dropdown.className = 'venue-autocomplete';
            this.dropdown.style.cssText = `
                position: absolute;
                display: none;
                background: var(--bg-secondary);
                border: 2px solid var(--accent-cyan);
                border-radius: var(--radius-md);
                padding: var(--space-2);
                z-index: 10000;
                min-width: 200px;
                box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
            `;

            this.dropdown.innerHTML = `
                <div class="venue-autocomplete__item" data-completion="venue">
                    <span class="venue-autocomplete__match">@venue</span>
                    <span class="venue-autocomplete__hint">Press Tab</span>
                </div>
            `;

            document.body.appendChild(this.dropdown);
        }

        /**
         * Set up event listeners for Tab/Enter completion.
         */
        setupEventListeners() {
            this.textarea.addEventListener('keydown', (e) => {
                if (!this.isVisible) return;

                if (e.key === 'Tab' || e.key === 'Enter') {
                    e.preventDefault();
                    this.complete();
                } else if (e.key === 'Escape') {
                    e.preventDefault();
                    this.hide();
                }
            });

            // Close dropdown on click outside
            document.addEventListener('click', (e) => {
                if (!this.dropdown.contains(e.target) && e.target !== this.textarea) {
                    this.hide();
                }
            });

            // Allow clicking on the dropdown item to complete
            const item = this.dropdown.querySelector('.venue-autocomplete__item');
            item.addEventListener('click', () => {
                this.complete();
            });
        }

        /**
         * Show autocomplete with ghost text.
         * @param {Object} pattern - Pattern match object from cursor tracker
         */
        show(pattern) {
            if (!pattern) return;

            this.isVisible = true;

            // Show ghost text completion
            this.showGhostText(pattern);

            // Position and show dropdown (optional visual hint)
            const coords = this.getCaretCoordinates();
            this.dropdown.style.display = 'block';
            this.dropdown.style.left = `${coords.left}px`;
            this.dropdown.style.top = `${coords.top + 20}px`;

            const item = this.dropdown.querySelector('.venue-autocomplete__item');
            item.classList.add('venue-autocomplete__item--active');
        }

        /**
         * Show ghost text overlay showing completion suggestion.
         * @param {Object} pattern - Pattern match object
         */
        showGhostText(pattern) {
            if (!pattern || !this.ghostText) {
                return;
            }

            const completion = 'venue';
            const typed = pattern.searchQuery;
            const remaining = completion.substring(typed.length);

            if (!remaining) {
                this.hideGhostText();
                return;
            }

            const coords = this.getCaretCoordinates();
            const computed = window.getComputedStyle(this.textarea);

            this.ghostText.style.fontFamily = computed.fontFamily;
            this.ghostText.style.fontSize = computed.fontSize;
            this.ghostText.style.lineHeight = computed.lineHeight;
            this.ghostText.style.left = `${coords.left}px`;
            this.ghostText.style.top = `${coords.top}px`;

            this.ghostText.textContent = remaining;
            this.ghostText.style.display = 'block';
        }

        /**
         * Hide ghost text overlay.
         */
        hideGhostText() {
            if (this.ghostText) {
                this.ghostText.style.display = 'none';
                this.ghostText.innerHTML = '';
            }
        }

        /**
         * Escape HTML for safe rendering.
         * @param {string} str - String to escape
         * @returns {string}
         */
        escapeHtml(str) {
            const div = document.createElement('div');
            div.textContent = str;
            return div.innerHTML;
        }

        /**
         * Hide autocomplete dropdown and ghost text.
         */
        hide() {
            this.dropdown.style.display = 'none';
            this.hideGhostText();
            this.isVisible = false;
        }

        /**
         * Complete the @venue pattern.
         */
        complete() {
            const pattern = this.cursorTracker.detectPattern();
            if (!pattern) {
                this.hide();
                return;
            }

            // Complete to @venue if user typed @v or partial
            if (pattern.pattern !== '@venue') {
                // Replace partial with full @venue
                this.cursorTracker.insertText('@venue', pattern.start, pattern.end);
            }

            this.hide();

            // Trigger completion callback after a brief delay to let the text update
            setTimeout(() => {
                const fullPattern = this.cursorTracker.detectPattern();
                if (fullPattern && fullPattern.pattern === '@venue') {
                    this.onComplete(fullPattern);
                }
            }, 50);
        }

        /**
         * Get caret coordinates relative to viewport.
         * @returns {{left: number, top: number}}
         */
        getCaretCoordinates() {
            const position = this.cursorTracker.getPosition();

            // Create a mirror div to measure text position
            const mirror = document.createElement('div');
            const computed = window.getComputedStyle(this.textarea);

            // Copy textarea styles
            mirror.style.cssText = `
                position: absolute;
                visibility: hidden;
                white-space: pre-wrap;
                word-wrap: break-word;
                font-family: ${computed.fontFamily};
                font-size: ${computed.fontSize};
                line-height: ${computed.lineHeight};
                padding: ${computed.padding};
                border: ${computed.border};
                width: ${this.textarea.clientWidth}px;
            `;

            // Set text up to cursor
            const textBeforeCursor = this.textarea.value.substring(0, position.start);
            mirror.textContent = textBeforeCursor;

            // Append marker at cursor position
            const marker = document.createElement('span');
            marker.textContent = '|';
            mirror.appendChild(marker);

            document.body.appendChild(mirror);

            // Get marker position
            const markerRect = marker.getBoundingClientRect();

            // Cleanup
            document.body.removeChild(mirror);

            return {
                left: markerRect.left,
                top: markerRect.top
            };
        }

        /**
         * Check if dropdown is currently visible.
         * @returns {boolean}
         */
        visible() {
            return this.isVisible;
        }

        /**
         * Destroy autocomplete and cleanup.
         */
        destroy() {
            if (this.dropdown && this.dropdown.parentNode) {
                this.dropdown.parentNode.removeChild(this.dropdown);
            }
        }
    }

    // Export to global scope
    window.VenueAutocomplete = VenueAutocomplete;

})();

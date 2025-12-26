/**
 * Cursor Tracker Utility
 *
 * Tracks cursor position in textarea, detects @venue patterns, and inserts text.
 * Used by the Pulse Script editor to enable interactive @venue autocomplete.
 */

(function() {
    'use strict';

    class CursorTracker {
        /**
         * @param {HTMLTextAreaElement} textarea - The textarea element to track
         */
        constructor(textarea) {
            if (!textarea || !(textarea instanceof HTMLTextAreaElement)) {
                throw new Error('CursorTracker requires a valid textarea element');
            }
            this.textarea = textarea;
        }

        /**
         * Get current cursor position.
         * @returns {{start: number, end: number}} Cursor position
         */
        getPosition() {
            return {
                start: this.textarea.selectionStart,
                end: this.textarea.selectionEnd
            };
        }

        /**
         * Get text before cursor for pattern matching.
         * @param {number} length - Number of characters to retrieve before cursor
         * @returns {string} Text before cursor
         */
        getTextBeforeCursor(length = 20) {
            const pos = this.getPosition();
            const start = Math.max(0, pos.start - length);
            return this.textarea.value.substring(start, pos.start);
        }

        /**
         * Detect @venue pattern at or before cursor.
         * Matches @v followed by any letters (e.g., @v, @ve, @ven, @venue)
         * @returns {{matched: boolean, pattern: string, start: number, end: number, searchQuery: string} | null}
         */
        detectPattern() {
            const textBefore = this.getTextBeforeCursor(20);
            const pos = this.getPosition();

            // Match @v followed by zero or more letters (case insensitive)
            // This triggers on @v and stays triggered as user types @ve, @ven, @venue, etc.
            const pattern = /@(v[a-z]*)$/i;
            const match = textBefore.match(pattern);

            if (match) {
                const matchedText = match[0]; // e.g., "@venue"
                const searchQuery = match[1]; // e.g., "venue" (without @)
                const matchStart = pos.start - matchedText.length;
                const matchEnd = pos.start;

                return {
                    matched: true,
                    pattern: matchedText,
                    start: matchStart,
                    end: matchEnd,
                    searchQuery: searchQuery // For autocomplete filtering
                };
            }

            return null;
        }

        /**
         * Insert text at specified position, replacing any existing text in range.
         * This triggers the 'input' event to update the preview.
         *
         * @param {string} text - Text to insert
         * @param {number} replaceStart - Start position to replace from
         * @param {number} replaceEnd - End position to replace to
         */
        insertText(text, replaceStart, replaceEnd) {
            const value = this.textarea.value;
            const before = value.substring(0, replaceStart);
            const after = value.substring(replaceEnd);

            // Set new value
            this.textarea.value = before + text + after;

            // Position cursor after inserted text
            const newCursorPos = before.length + text.length;

            try {
                this.textarea.setSelectionRange(newCursorPos, newCursorPos);
            } catch (e) {
                // Fallback: just focus
            }

            // Trigger input event to update preview
            const inputEvent = new Event('input', {
                bubbles: true,
                cancelable: true
            });
            this.textarea.dispatchEvent(inputEvent);

            // Focus textarea
            this.textarea.focus();
        }
    }

    // Export to global scope
    window.CursorTracker = CursorTracker;

})();

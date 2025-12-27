/**
 * Centralized Toast Notification Module
 *
 * Provides a unified toast notification system that supports multiple API signatures:
 * - Simple: showToast(message, type) where type is 'success'|'error'|'info'
 * - Rich: showToast(type, title, message, options) with options like {duration, linkUrl, linkText}
 *
 * Auto-detects which signature is being used based on argument types.
 */

(function() {
    'use strict';

    // Configuration
    var DEFAULT_DURATION_MS = 3000;
    var RICH_DEFAULT_DURATION_MS = 5000;

    // Track active toasts for cleanup
    var activeToasts = [];

    /**
     * Sanitize URL to prevent XSS via javascript:, data:, or other dangerous schemes.
     * Only allows http, https, and mailto schemes.
     * @param {string} url - URL to sanitize
     * @returns {string} Sanitized URL or '#' if dangerous
     */
    function sanitizeUrl(url) {
        if (!url || typeof url !== 'string') {
            return '#';
        }
        var trimmed = url.trim().toLowerCase();
        // Only allow http, https, and mailto schemes
        if (trimmed.indexOf('http://') === 0 || 
            trimmed.indexOf('https://') === 0 || 
            trimmed.indexOf('mailto:') === 0) {
            return url;
        }
        // Block javascript:, data:, vbscript:, and other dangerous schemes
        return '#';
    }

    /**
     * Get or create the toast container element.
     * @returns {HTMLElement|null} The toast container or null if not found
     */
    function getContainer() {
        return document.getElementById('toast-container');
    }

    /**
     * Detect which API signature is being used.
     *
     * Simple signature: showToast(message, type)
     *   - First arg is the message (string)
     *   - Second arg is type ('success'|'error'|'info')
     *
     * Rich signature: showToast(type, title, message, options)
     *   - First arg is type ('success'|'error'|'info')
     *   - Second arg is title (string)
     *   - Third arg is message (string)
     *   - Fourth arg is options object (optional)
     *
     * @param {Array} args - The arguments passed to showToast
     * @returns {string} 'simple' or 'rich'
     */
    function detectSignature(args) {
        // Rich signature: first arg is a known type AND there are 3+ args
        var knownTypes = ['success', 'error', 'info'];
        var firstArg = args[0];
        var secondArg = args[1];

        // If we have 3+ arguments and first is a known type, it's rich
        if (args.length >= 3 && knownTypes.indexOf(firstArg) !== -1) {
            return 'rich';
        }

        // If we have exactly 2 args and second is a known type, it's simple
        if (args.length === 2 && knownTypes.indexOf(secondArg) !== -1) {
            return 'simple';
        }

        // If first arg is a known type and second is a string (title), likely rich
        if (knownTypes.indexOf(firstArg) !== -1 && typeof secondArg === 'string' && args.length >= 2) {
            // Check if second arg looks like a title (short, no spaces at start/end)
            // vs a message (could be longer)
            // Rich format typically has: type, TITLE, message
            // If third arg exists, definitely rich
            if (args.length >= 3) {
                return 'rich';
            }
        }

        // Default to simple if second arg is a type
        if (knownTypes.indexOf(secondArg) !== -1) {
            return 'simple';
        }

        // Fallback: if first arg is a type, assume rich; otherwise simple
        if (knownTypes.indexOf(firstArg) !== -1) {
            return 'rich';
        }

        return 'simple';
    }

    /**
     * Create a toast element with the simple signature.
     * @param {string} message - The message to display
     * @param {string} type - Toast type ('success'|'error'|'info')
     * @returns {HTMLElement} The toast element
     */
    function createSimpleToast(message, type) {
        var toast = document.createElement('div');
        toast.className = 'toast toast-' + type;

        var closeBtn = document.createElement('button');
        closeBtn.className = 'toast-close';
        closeBtn.textContent = '\u2715';
        closeBtn.setAttribute('aria-label', 'Close');
        closeBtn.addEventListener('click', function() {
            removeToast(toast);
        });

        var messageEl = document.createElement('div');
        messageEl.className = 'toast-message';
        messageEl.textContent = message;

        toast.appendChild(closeBtn);
        toast.appendChild(messageEl);

        return toast;
    }

    /**
     * Create a toast element with the rich signature.
     * @param {string} type - Toast type ('success'|'error'|'info')
     * @param {string} title - Toast title
     * @param {string} message - Toast message
     * @param {Object} options - Options: {duration, linkUrl, linkText}
     * @returns {HTMLElement} The toast element
     */
    function createRichToast(type, title, message, options) {
        options = options || {};

        var toast = document.createElement('div');
        toast.className = 'toast toast-' + type;

        var closeBtn = document.createElement('button');
        closeBtn.className = 'toast-close';
        closeBtn.textContent = '\u2715';
        closeBtn.setAttribute('aria-label', 'Close');
        closeBtn.addEventListener('click', function() {
            removeToast(toast);
        });

        var titleEl = document.createElement('div');
        titleEl.className = 'toast-title';
        titleEl.textContent = '[ ' + title + ' ]';

        var messageEl = document.createElement('div');
        messageEl.className = 'toast-message';
        messageEl.textContent = message;

        // Add link if provided
        if (options.linkUrl && options.linkText) {
            var safeUrl = sanitizeUrl(options.linkUrl);
            if (safeUrl !== '#') {
                var linkEl = document.createElement('a');
                linkEl.className = 'toast-link';
                linkEl.href = safeUrl;
                linkEl.target = '_blank';
                linkEl.rel = 'noopener noreferrer';
                linkEl.textContent = options.linkText;
                messageEl.appendChild(document.createElement('br'));
                messageEl.appendChild(linkEl);
            }
        }

        toast.appendChild(closeBtn);
        toast.appendChild(titleEl);
        toast.appendChild(messageEl);

        // Add progress bar for auto-dismiss
        var duration = options.duration || RICH_DEFAULT_DURATION_MS;
        var progressBar = document.createElement('div');
        progressBar.className = 'toast-progress';
        progressBar.style.animationDuration = duration + 'ms';
        toast.appendChild(progressBar);

        return toast;
    }

    /**
     * Remove a toast from the DOM with animation.
     * @param {HTMLElement} toast - The toast element to remove
     */
    function removeToast(toast) {
        if (!toast || !toast.parentNode) {
            return;
        }

        // Remove from active toasts
        var index = activeToasts.indexOf(toast);
        if (index !== -1) {
            activeToasts.splice(index, 1);
        }

        // Animate out
        toast.style.animation = 'toast-slide-in 0.3s ease-out reverse';
        setTimeout(function() {
            if (toast.parentNode) {
                toast.parentNode.removeChild(toast);
            }
        }, 300);
    }

    /**
     * Show a toast notification.
     *
     * Supports two signatures:
     * - Simple: showToast(message, type)
     * - Rich: showToast(type, title, message, options)
     *
     * @returns {HTMLElement|null} The toast element or null if container not found
     */
    function showToast() {
        var container = getContainer();
        if (!container) {
            return null;
        }

        var args = Array.prototype.slice.call(arguments);
        var signature = detectSignature(args);

        var toast;
        var duration;

        if (signature === 'simple') {
            var message = args[0];
            var type = args[1] || 'info';
            toast = createSimpleToast(message, type);
            duration = DEFAULT_DURATION_MS;
        } else {
            var richType = args[0];
            var title = args[1];
            var richMessage = args[2] || '';
            var options = args[3] || {};
            toast = createRichToast(richType, title, richMessage, options);
            duration = options.duration || RICH_DEFAULT_DURATION_MS;
        }

        container.appendChild(toast);
        activeToasts.push(toast);

        // Auto-remove after duration
        setTimeout(function() {
            removeToast(toast);
        }, duration);

        return toast;
    }

    /**
     * Remove all active toasts and clean up.
     */
    function destroy() {
        // Remove all active toasts immediately (no animation)
        activeToasts.forEach(function(toast) {
            if (toast && toast.parentNode) {
                toast.parentNode.removeChild(toast);
            }
        });
        activeToasts = [];
    }

    // Set global function
    window.showToast = showToast;

    // Expose module API for advanced usage
    window.Toasts = {
        show: showToast,
        destroy: destroy
    };

})();

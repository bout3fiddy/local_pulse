/**
 * Timeline page functionality
 * 
 * Handles:
 * - Accordion toggle for event cards
 * - Poster lightbox zoom
 * - Marquee animation for overflowing text cells
 * 
 * Dependencies:
 * - GSAP (loaded from CDN)
 * 
 * Usage:
 * Include this script after GSAP. The module auto-initializes on DOMContentLoaded.
 * 
 * Data attributes expected on elements:
 * - [data-event-id] on .event-card elements
 * - [data-toggle-event] on clickable headers (value = event ID)
 * - [data-poster-url] on poster images for lightbox
 */
(function() {
    'use strict';

    // ==========================================================================
    // CONSTANTS
    // ==========================================================================
    
    var SELECTORS = {
        EVENT_CARD: '.event-card',
        EVENT_HEADER: '.event-header:not(.header-row)',
        MARQUEE_CELL: '.marquee-cell',
        MARQUEE_TRACK: '.marquee-track',
        LIGHTBOX: '#posterLightbox',
        LIGHTBOX_IMAGE: '#lightboxImage',
        POSTER_IMAGE: '.details-poster'
    };

    var CLASSES = {
        EXPANDED: 'expanded',
        ACTIVE: 'active',
        MARQUEE_ACTIVE: 'marquee-active',
        MARQUEE_ELIGIBLE: 'marquee-eligible'
    };

    var ANIMATION = {
        MARQUEE_PADDING: 32,
        MARQUEE_MIN_DURATION: 8,
        MARQUEE_SPEED: 25,
        MARQUEE_REPEAT_DELAY: 0.9,
        MARQUEE_OVERFLOW_THRESHOLD: 4,
        RESET_DURATION: 0.4
    };

    // ==========================================================================
    // ACCORDION TOGGLE
    // ==========================================================================

    /**
     * Toggle event card expansion.
     * Closes all other cards and toggles the target card.
     * 
     * @param {string|number} eventId - The event ID to toggle
     */
    function toggleEvent(eventId) {
        var card = document.querySelector('[data-event-id="' + eventId + '"]');
        if (!card) {
            return;
        }

        var wasExpanded = card.classList.contains(CLASSES.EXPANDED);

        // Close all cards
        var allCards = document.querySelectorAll(SELECTORS.EVENT_CARD);
        for (var i = 0; i < allCards.length; i++) {
            allCards[i].classList.remove(CLASSES.EXPANDED);
        }

        // Toggle this card (or leave closed if it was open)
        if (!wasExpanded) {
            card.classList.add(CLASSES.EXPANDED);
        }
    }

    // ==========================================================================
    // LIGHTBOX
    // ==========================================================================

    /**
     * Open the poster lightbox with the given image source.
     * 
     * @param {Event} event - The click event (to stop propagation)
     * @param {string} src - The image source URL
     */
    function openLightbox(event, src) {
        if (event) {
            event.stopPropagation();
        }

        var lightboxImage = document.getElementById('lightboxImage');
        var lightbox = document.getElementById('posterLightbox');

        if (lightboxImage && lightbox) {
            lightboxImage.src = src;
            lightbox.classList.add(CLASSES.ACTIVE);
        }
    }

    /**
     * Close the poster lightbox.
     */
    function closeLightbox() {
        var lightbox = document.getElementById('posterLightbox');
        if (lightbox) {
            lightbox.classList.remove(CLASSES.ACTIVE);
        }
    }

    // ==========================================================================
    // MARQUEE ANIMATION
    // ==========================================================================

    /**
     * Set up marquee animation for overflowing text in table cells.
     * Uses GSAP for smooth infinite scrolling animation.
     */
    function setupMarquee() {
        // Check if GSAP is available
        if (typeof gsap === 'undefined') {
            return;
        }

        var marqueeRows = document.querySelectorAll(SELECTORS.EVENT_HEADER);

        for (var i = 0; i < marqueeRows.length; i++) {
            setupMarqueeRow(marqueeRows[i]);
        }
    }

    /**
     * Set up marquee for a single row.
     * 
     * @param {HTMLElement} row - The row element
     */
    function setupMarqueeRow(row) {
        var cells = [];
        var cellElements = row.querySelectorAll(SELECTORS.MARQUEE_CELL);
        for (var i = 0; i < cellElements.length; i++) {
            cells.push(cellElements[i]);
        }

        if (!cells.length) {
            return;
        }

        var tracks = [];
        for (var j = 0; j < cells.length; j++) {
            var track = cells[j].querySelector(SELECTORS.MARQUEE_TRACK);
            if (track) {
                tracks.push(track);
            }
        }

        var animations = {};

        /**
         * Measure track dimensions.
         * @param {HTMLElement} track
         * @returns {{cellWidth: number, trackWidth: number}}
         */
        function measure(track) {
            var parent = track.parentElement;
            var cellWidth = parent ? parent.clientWidth : track.clientWidth;
            var trackWidth = track.scrollWidth;
            return { cellWidth: cellWidth, trackWidth: trackWidth };
        }

        /**
         * Check if track content overflows and needs animation.
         * @param {HTMLElement} track
         * @returns {boolean}
         */
        function shouldAnimate(track) {
            var dims = measure(track);
            return dims.trackWidth > dims.cellWidth + ANIMATION.MARQUEE_OVERFLOW_THRESHOLD;
        }

        /**
         * Start marquee animation for a track.
         * @param {HTMLElement} track
         */
        function startAnimation(track) {
            track.classList.add(CLASSES.MARQUEE_ACTIVE);
            var dims = measure(track);
            var distance = dims.trackWidth - dims.cellWidth + ANIMATION.MARQUEE_PADDING;
            var duration = Math.max(ANIMATION.MARQUEE_MIN_DURATION, distance / ANIMATION.MARQUEE_SPEED);

            var animation = gsap.fromTo(
                track,
                { x: 0 },
                {
                    x: -distance,
                    duration: duration,
                    repeat: -1,
                    repeatDelay: ANIMATION.MARQUEE_REPEAT_DELAY,
                    ease: 'none'
                }
            );

            // Use track as key via custom property
            track._marqueeAnimation = animation;
            animations[tracks.indexOf(track)] = animation;
        }

        /**
         * Stop marquee animation for a track.
         * @param {HTMLElement} track
         */
        function stopAnimation(track) {
            var animation = track._marqueeAnimation;
            if (animation) {
                animation.kill();
                delete track._marqueeAnimation;
                delete animations[tracks.indexOf(track)];
            }
            track.classList.remove(CLASSES.MARQUEE_ACTIVE);
            gsap.to(track, { x: 0, duration: ANIMATION.RESET_DURATION, ease: 'power2.out' });
        }

        /**
         * Update overflow state classes on all tracks.
         */
        function updateOverflowState() {
            for (var k = 0; k < tracks.length; k++) {
                var track = tracks[k];
                if (shouldAnimate(track)) {
                    track.classList.add(CLASSES.MARQUEE_ELIGIBLE);
                } else {
                    track.classList.remove(CLASSES.MARQUEE_ELIGIBLE);
                    track.classList.remove(CLASSES.MARQUEE_ACTIVE);
                }
            }
        }

        /**
         * Activate animations for eligible tracks.
         */
        function activate() {
            updateOverflowState();
            for (var k = 0; k < tracks.length; k++) {
                var track = tracks[k];
                if (shouldAnimate(track)) {
                    if (!track._marqueeAnimation) {
                        startAnimation(track);
                    }
                } else {
                    stopAnimation(track);
                }
            }
        }

        /**
         * Reset all animations.
         */
        function reset() {
            for (var k = 0; k < tracks.length; k++) {
                stopAnimation(tracks[k]);
            }
        }

        // Event listeners
        row.addEventListener('mouseenter', activate);
        row.addEventListener('mouseleave', reset);

        // Resize observer for responsive behavior
        if (typeof ResizeObserver !== 'undefined') {
            var observer = new ResizeObserver(function() {
                updateOverflowState();
                
                var hasActiveAnimations = false;
                for (var key in animations) {
                    if (Object.hasOwn(animations, key)) {
                        hasActiveAnimations = true;
                        break;
                    }
                }
                
                if (!hasActiveAnimations) {
                    return;
                }

                for (var k = 0; k < tracks.length; k++) {
                    var track = tracks[k];
                    if (!shouldAnimate(track)) {
                        stopAnimation(track);
                    }
                }
            });

            for (var m = 0; m < cells.length; m++) {
                observer.observe(cells[m]);
            }
        }
    }

    // ==========================================================================
    // AUTO-EXPAND FIRST EVENT
    // ==========================================================================

    /**
     * Automatically expand the first event card on page load.
     */
    function autoExpandFirst() {
        var firstCard = document.querySelector(SELECTORS.EVENT_CARD);
        if (firstCard) {
            firstCard.classList.add(CLASSES.EXPANDED);
        }
    }

    // ==========================================================================
    // EVENT DELEGATION SETUP
    // ==========================================================================

    /**
     * Set up event delegation for toggle and lightbox clicks.
     * This allows the functions to work with dynamically rendered content.
     */
    function setupEventDelegation() {
        // Lightbox close on click
        var lightbox = document.getElementById('posterLightbox');
        if (lightbox) {
            lightbox.addEventListener('click', closeLightbox);
        }

        // Poster image click for lightbox (delegation)
        document.addEventListener('click', function(event) {
            var target = event.target;
            
            // Handle poster image clicks via data attribute
            if (target.classList.contains('details-poster') && target.dataset.posterUrl) {
                openLightbox(event, target.dataset.posterUrl);
            }
        });
    }

    // ==========================================================================
    // INITIALIZATION
    // ==========================================================================

    /**
     * Initialize all timeline functionality.
     */
    function init() {
        setupMarquee();
        setupEventDelegation();
        autoExpandFirst();
    }

    // Initialize on DOMContentLoaded if document not ready, else immediately
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

    // Also reinitialize on full page load (for GSAP-dependent features)
    window.addEventListener('load', function() {
        setupMarquee();
    });

    // ==========================================================================
    // PUBLIC API (exposed for inline onclick handlers during transition)
    // ==========================================================================

    // Expose functions globally for backwards compatibility with inline handlers
    // These can be removed once template is updated to use data attributes
    window.toggleEvent = toggleEvent;
    window.openLightbox = openLightbox;
    window.closeLightbox = closeLightbox;

})();

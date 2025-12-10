/**
 * Event Card Click Handler
 * 
 * Handles clicks on poster cards and navigates to the event detail page.
 * Uses the data-event-url attribute set on each poster-card-wrapper.
 */
(function() {
    'use strict';

    function initEventExpander() {
        const posterCards = document.querySelectorAll('.poster-card-wrapper');
        
        posterCards.forEach(function(card) {
            const eventUrl = card.getAttribute('data-event-url');
            
            if (!eventUrl) {
                console.warn('Poster card missing data-event-url:', card);
                return;
            }
            
            // Handle click on the card
            card.addEventListener('click', function(e) {
                // Don't navigate if clicking on interactive elements
                if (e.target.closest('a, button:not(.poster-overlay-cta), input, select')) {
                    return;
                }
                window.location.href = eventUrl;
            });
            
            // Keyboard accessibility
            card.setAttribute('role', 'link');
            card.setAttribute('tabindex', '0');
            card.addEventListener('keydown', function(e) {
                if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    window.location.href = eventUrl;
                }
            });
        });
        
        console.log('✅ Event expander initialized for', posterCards.length, 'cards');
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initEventExpander);
    } else {
        initEventExpander();
    }
})();

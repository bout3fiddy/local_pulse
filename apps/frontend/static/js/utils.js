/**
 * @file utils.js
 * @description Utility functions for the frontend
 * 
 * Key Components:
 * - debounce: Rate-limits function calls for performance optimization
 * - getEventTypeColor: Deterministic color generation for event types
 * - applyEventTypeColors: Applies dynamic colors to event type tags
 * 
 * Navigation:
 * - Used by textSplitter.js for resize handling
 * - Used by landing page for dynamic event type colors
 * 
 * Design Choices:
 * - Pure functional implementation for reusability
 * - Works as both ES6 module and regular script
 */

/**
 * Defines a debounce function to limit the rate at which a function can fire.
 * 
 * @param {Function} func - The function to debounce
 * @param {number} delay - Delay in milliseconds
 * @return {Function} Debounced function
 */
function debounce(func, delay) {
  let timerId; // Holds a reference to the timeout between calls.
  return (...args) => {
    clearTimeout(timerId); // Clears the current timeout, if any, to reset the debounce timer.
    timerId = setTimeout(() => {
        func.apply(this, args); // Calls the passed function after the specified delay with the correct context and arguments.
    }, delay);
  };
}

// Export for ES6 modules (if used as module)
if (typeof module !== 'undefined' && module.exports) {
    module.exports = { debounce, getEventTypeColor };
}

// Make functions available globally for regular script usage
window.debounce = debounce;
window.getEventTypeColor = getEventTypeColor;

/**
 * Generate a deterministic color for an event type.
 * Uses the website's accent color palette.
 * Same event type will always get the same color.
 * 
 * @param {string} eventType - The event type string (e.g., "music", "art")
 * @return {string} - Hex color string from palette
 */
function getEventTypeColor(eventType) {
    if (!eventType) {
        return '#64748b'; // Default gray
    }
    
    // Website accent colors (from CSS variables)
    const palette = [
        '#8b5cf6', // purple (music)
        '#06b6d4', // cyan (art)
        '#10b981', // green (educational)
        '#f59e0b', // amber (recurring/market)
        '#f97316', // orange (community)
        '#ec4899', // pink
        '#3b82f6', // blue
        '#eab308', // yellow (activism)
    ];
    
    // Simple hash function (deterministic)
    let hash = 0;
    const normalizedType = eventType.toLowerCase().trim();
    for (let i = 0; i < normalizedType.length; i++) {
        hash = ((hash << 5) - hash) + normalizedType.charCodeAt(i);
        hash = hash & hash; // Convert to 32-bit integer
    }
    
    // Map to palette index (deterministic)
    const index = Math.abs(hash) % palette.length;
    return palette[index];
}

/**
 * Apply dynamic colors to all event type tags on page load.
 * Called automatically when DOM is ready.
 */
function applyEventTypeColors() {
    // Collect unique event types to generate CSS once
    const eventTypes = new Set();
    
    // Collect from poster card tags
    document.querySelectorAll('[class*="tag-type-"]').forEach(tag => {
        const classes = tag.className.split(' ');
        const typeClass = classes.find(c => c.startsWith('tag-type-'));
        if (typeClass) {
            const eventType = typeClass.replace('tag-type-', '');
            eventTypes.add(eventType);
        }
    });
    
    // Collect from filter tags
    document.querySelectorAll('.filter-tag-type').forEach(tag => {
        const eventType = tag.dataset.filterValue;
        if (eventType) {
            eventTypes.add(eventType);
        }
    });
    
    // Generate CSS for all unique event types at once
    if (eventTypes.size > 0) {
        let cssRules = '';
        eventTypes.forEach(eventType => {
            const color = getEventTypeColor(eventType);
            const safeSelector = eventType.replace(/[^a-z0-9-]/gi, '\\$&');
            
            // Poster card tag styles
            cssRules += `
                .tag-type-${safeSelector} {
                    background: ${color};
                    color: white;
                    border-color: ${color};
                }
            `;
            
            // Filter tag styles
            cssRules += `
                .filter-tag-type[data-filter-value="${eventType}"] {
                    border-color: ${color};
                    color: ${color};
                }
                .filter-tag-type[data-filter-value="${eventType}"]:hover {
                    background: ${color};
                    color: white;
                    box-shadow: 0 0 15px ${color}40;
                }
                .filter-tag-type[data-filter-value="${eventType}"].filter-tag-active {
                    background: ${color};
                    border-color: ${color};
                    color: white;
                    box-shadow: 0 0 15px ${color}50;
                }
            `;
        });
        
        // Inject CSS once
        const style = document.createElement('style');
        style.id = 'dynamic-event-type-colors';
        style.textContent = cssRules;
        document.head.appendChild(style);
    }
}

// Apply colors when DOM is ready
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', applyEventTypeColors);
} else {
    applyEventTypeColors();
}


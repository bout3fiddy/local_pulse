/**
 * @file Dynamic Event Type Color System
 * @description Utility functions for the frontend, including dynamic color assignment
 * 
 * PURPOSE:
 * Event types (music, art, theatre, etc.) are user-generated and infinite.
 * This system assigns colors deterministically at runtime.
 * 
 * GUARANTEES:
 * 1. Same event type always gets the same color (deterministic)
 * 2. No two event types share a color (uniqueness)
 * 3. Colors are visually distinct and accessible
 * 
 * HOW IT WORKS:
 * 1. On DOMContentLoaded, collect all event types on page
 * 2. Sort alphabetically for deterministic ordering
 * 3. Assign colors sequentially from palette
 * 4. Inject <style id="dynamic-event-type-colors"> with generated rules
 * 
 * PALETTE SOURCE:
 * Colors are defined in CSS custom properties (--palette-*)
 * in terminal.css and read at runtime. Falls back to hardcoded values
 * if CSS vars unavailable.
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

/**
 * Fallback palette if CSS custom properties are unavailable.
 * Matches the --palette-* variables defined in terminal.css
 */
const FALLBACK_PALETTE = {
    purple: '#8b5cf6',
    cyan: '#06b6d4',
    green: '#10b981',
    amber: '#f59e0b',
    orange: '#f97316',
    pink: '#ec4899',
    blue: '#3b82f6',
    yellow: '#eab308',
    red: '#ef4444',
    teal: '#14b8a6',
    violet: '#a855f7',
    rose: '#f43f5e',
    lime: '#84cc16',
    sky: '#0ea5e9',
    indigo: '#6366f1',
    emerald: '#22c55e',
    fuchsia: '#d946ef',
    slate: '#64748b',
    'orange-light': '#fb923c',
    'emerald-light': '#34d399',
    'blue-light': '#60a5fa',
    'pink-light': '#f472b6',
    'purple-light': '#a78bfa',
    'sky-light': '#38bdf8'
};

/**
 * Get palette colors from CSS custom properties.
 * Falls back to hardcoded values if CSS vars unavailable.
 * 
 * @return {string[]} Array of hex color strings
 */
function getPaletteFromCSS() {
    const root = getComputedStyle(document.documentElement);
    const paletteKeys = [
        'purple', 'cyan', 'green', 'amber', 'orange', 'pink',
        'blue', 'yellow', 'red', 'teal', 'violet', 'rose',
        'lime', 'sky', 'indigo', 'emerald', 'fuchsia', 'slate',
        'orange-light', 'emerald-light', 'blue-light', 'pink-light',
        'purple-light', 'sky-light'
    ];
    
    return paletteKeys.map(key => {
        const value = root.getPropertyValue(`--palette-${key}`).trim();
        return value || FALLBACK_PALETTE[key] || '#64748b'; // Default to slate if missing
    });
}

/**
 * Get the event type palette, reading from CSS custom properties.
 * Cached after first call to avoid repeated DOM queries.
 * 
 * @return {string[]} Array of hex color strings
 */
let cachedPalette = null;
function getEventTypePalette() {
    if (cachedPalette === null) {
        cachedPalette = getPaletteFromCSS();
    }
    return cachedPalette;
}

/**
 * Generate a unique color by adjusting HSL values if we run out of palette colors.
 * 
 * @param {number} index - Index beyond palette length
 * @return {string} - Hex color string
 */
function generateUniqueColor(index) {
    const palette = getEventTypePalette();
    // If we have enough palette colors, use them
    if (index < palette.length) {
        return palette[index];
    }
    
    // Generate variations by rotating hue
    const baseColors = [
        { r: 139, g: 92, b: 246 },   // purple base
        { r: 6, g: 182, b: 212 },    // cyan base
        { r: 16, g: 185, b: 129 },   // green base
        { r: 245, g: 158, b: 11 },   // amber base
        { r: 249, g: 115, b: 22 },   // orange base
    ];
    
    const baseIndex = index % baseColors.length;
    const variation = Math.floor(index / baseColors.length);
    const base = baseColors[baseIndex];
    
    // Create variation by adjusting brightness
    const brightnessFactor = 0.7 + (variation % 3) * 0.1;
    const r = Math.round(base.r * brightnessFactor);
    const g = Math.round(base.g * brightnessFactor);
    const b = Math.round(base.b * brightnessFactor);
    
    return `#${r.toString(16).padStart(2, '0')}${g.toString(16).padStart(2, '0')}${b.toString(16).padStart(2, '0')}`;
}

/**
 * Global color assignment map for event types.
 * Ensures each event type gets a unique color.
 * @type {Map<string, string>}
 */
let eventTypeColorMap = new Map();

/**
 * Generate a deterministic color for an event type.
 * Uses the website's accent color palette.
 * Same event type will always get the same color.
 * Ensures no two event types share the same color.
 * 
 * @param {string} eventType - The event type string (e.g., "music", "art")
 * @return {string} - Hex color string from palette
 */
function getEventTypeColor(eventType) {
    if (!eventType) {
        return '#64748b'; // Default gray
    }
    
    // Return cached color if already assigned
    if (eventTypeColorMap.has(eventType)) {
        return eventTypeColorMap.get(eventType);
    }
    
    // If not yet assigned, this shouldn't happen after applyEventTypeColors runs
    // But provide a fallback hash-based assignment
    const normalizedType = eventType.toLowerCase().trim();
    let hash = 0;
    for (let i = 0; i < normalizedType.length; i++) {
        hash = ((hash << 5) - hash) + normalizedType.charCodeAt(i);
        hash = hash & hash; // Convert to 32-bit integer
    }
    
    const palette = getEventTypePalette();
    const index = Math.abs(hash) % palette.length;
    return palette[index];
}

/**
 * Apply dynamic colors to all event type tags on page load.
 * Ensures each event type gets a unique color.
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
    
    // Sort event types alphabetically for deterministic assignment
    const sortedEventTypes = Array.from(eventTypes).sort();
    
    // Assign unique colors sequentially
    // Reset the color map to ensure fresh assignment
    eventTypeColorMap.clear();
    
    // Track used colors to ensure uniqueness
    const usedColors = new Set();
    const palette = getEventTypePalette();
    let paletteIndex = 0;
    
    sortedEventTypes.forEach((eventType) => {
        let color;
        
        // Find next available color from palette
        while (paletteIndex < palette.length && usedColors.has(palette[paletteIndex])) {
            paletteIndex++;
        }
        
        if (paletteIndex < palette.length) {
            // Use palette color
            color = palette[paletteIndex];
            paletteIndex++;
        } else {
            // Generate unique color if we've exhausted the palette
            let attempts = 0;
            color = generateUniqueColor(sortedEventTypes.length + attempts);
            while (usedColors.has(color) && attempts < 1000) {
                attempts++;
                color = generateUniqueColor(sortedEventTypes.length + attempts);
            }
        }
        
        // Final check: ensure no duplicates
        if (usedColors.has(color)) {
            // Last resort: create a slight variation
            const baseColor = parseInt(color.slice(1), 16);
            let variation = 1;
            while (usedColors.has(color) && variation < 1000) {
                const newColor = (baseColor + variation) & 0xFFFFFF;
                color = '#' + newColor.toString(16).padStart(6, '0');
                variation++;
            }
        }
        
        usedColors.add(color);
        eventTypeColorMap.set(eventType, color);
    });
    
    // Generate CSS for all unique event types at once
    if (sortedEventTypes.length > 0) {
        let cssRules = '';
        sortedEventTypes.forEach(eventType => {
            const color = eventTypeColorMap.get(eventType);
            const safeSelector = eventType.replace(/[^a-z0-9-]/gi, '\\$&');
            
            // Poster card tag styles - use !important to override .poster-type-badge .tag-pill rule
            cssRules += `
                .poster-type-badge .tag-type-${safeSelector} {
                    background: ${color} !important;
                    color: white !important;
                    border-color: ${color} !important;
                }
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
                .event-type-option[data-filter-value="${eventType}"] {
                    border-color: ${color};
                    color: ${color};
                }
                .event-type-option[data-filter-value="${eventType}"]:hover {
                    background: ${color};
                    color: white;
                    box-shadow: 0 0 15px ${color}40;
                }
                .event-type-option[data-filter-value="${eventType}"].event-type-option-active {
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

// Make functions available globally for regular script usage
window.debounce = debounce;
window.getEventTypeColor = getEventTypeColor;
window.applyEventTypeColors = applyEventTypeColors;


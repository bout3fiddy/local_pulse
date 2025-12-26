/**
 * PulseRenderer
 * 
 * Orchestrates the rendering of Markdown documents into the Pulse aesthetic.
 * Uses PulseInterpreter to enhance standard Markdown with rich components.
 * 
 * This is the main entry point for rendering event documents.
 * 
 * @module PulseRenderer
 */

/* global PulseInterpreter */

const PulseRenderer = {
    /**
     * Render a Markdown document to HTML.
     * Handles both simple Markdown and documents with entity sections.
     * 
     * @param {string} markdown - Raw Markdown text
     * @returns {string} HTML string matching Pulse production layout
     */
    render(markdown) {
        if (!markdown) {
            return '<div class="expanded-event-description">No content</div>';
        }

        // Use the interpreter to render the full document
        // Note: Returns raw content without wrapper - caller should wrap in 
        // expanded-content-inner with pulse-script-rendered class
        return PulseInterpreter.renderDocument(markdown);
    },

    /**
     * Render just the main content without entity cards.
     * Useful for previews or compact views.
     * 
     * @param {string} markdown - Raw Markdown text
     * @returns {string} HTML string
     */
    renderMain(markdown) {
        if (!markdown) {
            return '<div class="expanded-event-description">No content</div>';
        }

        const { main } = PulseInterpreter.parseDocument(markdown);
        return `<div class="expanded-content-inner">${PulseInterpreter.render(main)}</div>`;
    },

    /**
     * Mount the renderer to a DOM element.
     * Renders the Markdown and inserts into the target container.
     * Includes the wrapper div for standalone use.
     * 
     * @param {string} markdown - Raw Markdown text
     * @param {string|Element} container - Container element or CSS selector
     */
    mount(markdown, container) {
        const el = typeof container === 'string' 
            ? document.querySelector(container) 
            : container;
        
        if (!el) {
            return;
        }
        
        // When mounting directly, wrap in the proper container with pulse-script-rendered class
        const content = this.render(markdown);
        el.innerHTML = `<div class="expanded-content-inner pulse-script-rendered">${content}</div>`;
        
        // Set up entity chip click handlers
        this.setupEntityHandlers(el);
    },

    /**
     * Set up click handlers for entity chips.
     * When clicked, entities could open a modal or navigate.
     * 
     * @param {Element} container - Container element with entity chips
     */
    setupEntityHandlers(container) {
        const chips = container.querySelectorAll('.entity-ref, .expanded-venue-inline');
        
        chips.forEach(chip => {
            chip.style.cursor = 'pointer';
            chip.addEventListener('click', (e) => {
                e.preventDefault();
                
                const entityType = chip.dataset.entityType;
                const entityName = chip.dataset.entityName;
                
                // Try to scroll to entity card via anchor link first
                const href = chip.getAttribute('href');
                if (href && href.startsWith('#')) {
                    const targetId = href.substring(1);
                    const targetCard = document.getElementById(targetId);
                    if (targetCard) {
                        targetCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
                        targetCard.style.boxShadow = '0 0 20px var(--accent-cyan)';
                        setTimeout(() => {
                            targetCard.style.boxShadow = '';
                        }, 2000);
                        return;
                    }
                }
                
                // Fallback: search for entity card by title text
                const entityCards = container.querySelectorAll('.expanded-entity-card');
                for (const card of entityCards) {
                    const title = card.querySelector('.expanded-event-title');
                    if (title && title.textContent.trim().toUpperCase().includes(entityName.toUpperCase())) {
                        card.scrollIntoView({ behavior: 'smooth', block: 'start' });
                        card.style.boxShadow = '0 0 20px var(--accent-cyan)';
                        setTimeout(() => {
                            card.style.boxShadow = '';
                        }, 2000);
                        return;
                    }
                }
                
                // Dispatch custom event for external handling
                const event = new CustomEvent('pulse:entity-click', {
                    detail: { type: entityType, name: entityName },
                    bubbles: true
                });
                chip.dispatchEvent(event);
            });
        });
    }
};

// Export for module systems
if (typeof module !== 'undefined' && module.exports) {
    module.exports = PulseRenderer;
}
window.PulseRenderer = PulseRenderer;


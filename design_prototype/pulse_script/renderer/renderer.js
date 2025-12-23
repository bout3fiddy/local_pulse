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
            return '<div class="expanded-content-inner"><div class="expanded-event-description">No content</div></div>';
        }

        // Use the interpreter to render the full document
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
        
        el.innerHTML = this.render(markdown);
        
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
        const chips = container.querySelectorAll('.entity-chip, .expanded-venue-inline');
        
        chips.forEach(chip => {
            chip.style.cursor = 'pointer';
            chip.addEventListener('click', (e) => {
                const entityType = chip.dataset.entityType;
                const entityName = chip.dataset.entityName;
                
                // Scroll to entity card if it exists
                const entityCards = container.querySelectorAll('.expanded-entity-card');
                for (const card of entityCards) {
                    const title = card.querySelector('.expanded-event-title');
                    if (title && title.textContent.trim().toUpperCase() === entityName.toUpperCase()) {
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

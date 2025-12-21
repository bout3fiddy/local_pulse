/**
 * Pulse Script Renderer - Card Edition
 */

const PulseRenderer = {
    render(script) {
        const parsed = PulseParser.parse(script);
        PulsePrimitives.setEntityDocs(parsed.entities);
        
        let html = '<div class="pulse-card">';
        
        // Single Column Content Stream
        html += this.renderDocument(parsed.event);
        
        html += '</div>'; // end card
        
        return html;
    },

    renderDocument(blocks) {
        let html = '';
        let i = 0;

        while (i < blocks.length) {
            const block = blocks[i];

            // Grouping: Title followed by Subtitle and ALL Tags
            if (block.type === 'text' && block.modifier === 'title') {
                let groupHtml = '<div class="pulse-header-group">';
                groupHtml += this.renderBlock(block);
                
                let j = i + 1;
                let tagsFound = false;
                
                // Collect subsequent Subtitle and all Tags into this same div
                while (j < blocks.length) {
                    const next = blocks[j];
                    if (next.type === 'text' && next.modifier === 'subtitle') {
                        groupHtml += this.renderBlock(next);
                        j++;
                    } else if (next.type === 'tag') {
                        // Group multiple tags if they appear together
                        if (!tagsFound) {
                            groupHtml += '<div class="pulse-tags">';
                            tagsFound = true;
                        }
                        const category = next.category || 'generic';
                        next.values.forEach(v => {
                            groupHtml += `<span class="pulse-tag pulse-tag--${category}">${PulsePrimitives.escapeHtml(v)}</span>`;
                        });
                        j++;
                    } else {
                        break;
                    }
                }
                
                if (tagsFound) {
                    groupHtml += '</div>';
                }
                
                groupHtml += '</div>';
                html += groupHtml;
                i = j;
                continue;
            }

            // Fallback for Subtitle grouping if no title preceded it
            if (block.type === 'text' && block.modifier === 'subtitle') {
                let groupHtml = '<div class="pulse-header-group">';
                groupHtml += this.renderBlock(block);
                
                let j = i + 1;
                let tagsFound = false;
                while (j < blocks.length && blocks[j].type === 'tag') {
                    if (!tagsFound) {
                        groupHtml += '<div class="pulse-tags">';
                        tagsFound = true;
                    }
                    const tb = blocks[j];
                    const category = tb.category || 'generic';
                    tb.values.forEach(v => {
                        groupHtml += `<span class="pulse-tag pulse-tag--${category}">${PulsePrimitives.escapeHtml(v)}</span>`;
                    });
                    j++;
                }
                if (tagsFound) groupHtml += '</div>';
                groupHtml += '</div>';
                html += groupHtml;
                i = j;
                continue;
            }

            html += this.renderBlock(block);
            i++;
        }
        return html;
    },

    renderBlock(block) {
        if (!block) return '';
        switch (block.type) {
            case 'text': return PulsePrimitives.text(block);
            case 'tag': return PulsePrimitives.tag(block);
            case 'value': return PulsePrimitives.value(block);
            case 'time': return PulsePrimitives.time(block);
            case 'link': return PulsePrimitives.link(block);
            case 'media': return PulsePrimitives.media(block);
            case 'entity': return PulsePrimitives.entity(block);
            case 'venue': return PulsePrimitives.venue(block);
            case 'block': return PulsePrimitives.block(block, (child) => this.renderBlock(child));
            default: return '';
        }
    },

    renderEntityDocument(entity) {
        let html = '<div class="pulse-entity-doc">';
        html += this.renderDocument(entity.doc);
        html += '</div>';
        return html;
    },

    mount(script, container) {
        const el = typeof container === 'string' ? document.querySelector(container) : container;
        if (!el) return;
        el.innerHTML = this.render(script);
        this.attachEventHandlers(el);
    },

    attachEventHandlers(container) {
        container.querySelectorAll('.pulse-entity').forEach(chip => {
            chip.addEventListener('click', (e) => {
                const name = chip.textContent.trim();
                this.showEntityCard(name);
            });
        });
    },

    showEntityCard(name) {
        const entityData = PulsePrimitives.entityDocs[name.toLowerCase()];
        if (!entityData) return;

        // Create card if not exists
        let card = document.querySelector('.pulse-entity-card');
        if (!card) {
            card = document.createElement('div');
            card.className = 'pulse-entity-card';
            document.body.appendChild(card);
        }

        // Special rendering for Entity Card: Group Title, Tags, and Links
        const doc = entityData.doc;
        const title = doc.find(b => b.type === 'text' && b.modifier === 'title');
        const tags = doc.filter(b => b.type === 'tag');
        const links = doc.find(b => b.type === 'block' && b.blockType === 'links');
        const bio = doc.find(b => b.type === 'text' && b.modifier === 'bio');
        const media = doc.find(b => b.type === 'media');
        
        // Everything else
        const others = doc.filter(b => 
            b !== title && 
            !tags.includes(b) && 
            b !== links && 
            b !== bio && 
            b !== media &&
            b.blockType !== 'highlights' // Filter out highlights/slop
        );

        let groupHtml = '<div class="pulse-header-group">';
        if (title) groupHtml += PulsePrimitives.text(title);
        
        groupHtml += '<div class="meta-row">';
        if (tags.length > 0) {
            groupHtml += '<div class="pulse-tags">';
            tags.forEach(t => {
                const cat = t.category || 'generic';
                t.values.forEach(v => {
                    groupHtml += `<span class="pulse-tag pulse-tag--${cat}">${PulsePrimitives.escapeHtml(v)}</span>`;
                });
            });
            groupHtml += '</div>';
        }
        
        if (links && links.children.length > 0) {
            groupHtml += '<div class="pulse-block pulse-block--links">';
            links.children.forEach(link => {
                groupHtml += PulsePrimitives.link(link, true); // True for compact mode
            });
            groupHtml += '</div>';
        }
        groupHtml += '</div>'; // end meta-row
        groupHtml += '</div>'; // end header-group

        card.innerHTML = `
            <button class="pulse-entity-card-close" onclick="this.parentElement.classList.remove('is-active')">CLOSE [ESC]</button>
            ${groupHtml}
            ${bio ? PulsePrimitives.text(bio) : ''}
            ${media ? PulsePrimitives.media(media) : ''}
            ${this.renderDocument(others)}
        `;
        card.classList.add('is-active');

        // Close on ESC
        const escHandler = (e) => {
            if (e.key === 'Escape') {
                card.classList.remove('is-active');
                document.removeEventListener('keydown', escHandler);
            }
        };
        document.addEventListener('keydown', escHandler);
    }
};

if (typeof module !== 'undefined' && module.exports) { module.exports = PulseRenderer; }

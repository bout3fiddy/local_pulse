/**
 * Pulse Interpreter
 * 
 * Enhances standard Markdown with Pulse-specific rendering.
 * Uses marked.js to parse Markdown, then applies pattern detection
 * to transform standard elements into the rich Pulse aesthetic.
 * 
 * Pattern Detection:
 * - Sections: H2 headers become boxed section blocks
 * - Smart Lists: **Key:** Value becomes info-row grid
 * - Entity Chips: [Name](@type) becomes interactive chips
 * - Embeds: Spotify/YouTube URLs become iframe embeds
 * - Tags: Comma-separated values become pill badges
 * - CTAs: Links with "ticket/buy" keywords become primary buttons
 * 
 * @module PulseInterpreter
 */

/* global marked */

const PulseInterpreter = {
    /**
     * Entity pattern: [Name](@type)
     * Matches markdown links where href starts with @
     */
    ENTITY_PATTERN: /\[([^\]]+)\]\(@(\w+)\)/g,

    /**
     * Key-Value pattern: **Key:** Value
     * Matches bold text followed by colon and value
     */
    KEY_VALUE_PATTERN: /^\*\*([^*:]+):\*\*\s*(.+)$/,

    /**
     * Embed URL patterns for auto-detection
     */
    EMBED_PATTERNS: {
        spotify: /(?:https?:\/\/)?(?:open\.)?spotify\.com\/(artist|track|album|playlist)\/([a-zA-Z0-9]+)/,
        youtube: /(?:https?:\/\/)?(?:www\.)?(?:youtube\.com\/watch\?v=|youtu\.be\/)([a-zA-Z0-9_-]+)/,
        soundcloud: /(?:https?:\/\/)?soundcloud\.com\/([a-zA-Z0-9_-]+\/[a-zA-Z0-9_-]+)/,
        bandcamp: /(?:https?:\/\/)?([a-zA-Z0-9_-]+)\.bandcamp\.com/
    },

    /**
     * CTA keywords that trigger primary button styling
     */
    CTA_KEYWORDS: ['ticket', 'buy', 'rsvp', 'register', 'book', 'get tickets', 'koop'],

    /**
     * Tag keys that should render values as pill badges
     */
    TAG_KEYS: ['genre', 'vibe', 'style', 'type', 'category', 'tags', 'mood'],

    /**
     * Escape HTML special characters to prevent XSS.
     * @param {string} text - Raw text to escape
     * @returns {string} HTML-safe text
     */
    escapeHtml(text) {
        if (!text) return '';
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    },

    /**
     * Highlight numbers in text (times, prices, etc.)
     * Wraps numbers, currency symbols, and time patterns in accent spans
     * @param {string} text - Text containing numbers to highlight
     * @returns {string} HTML with highlighted numbers
     */
    highlightNumbers(text) {
        if (!text) return '';
        
        // Escape HTML first
        let result = this.escapeHtml(text);
        
        // Pattern matches: €5, €33.75, 19:00, 19:30, 22:15, €5 - €33.75, etc.
        // Currency with numbers: €, $, £ followed by numbers
        // Times: HH:MM format
        // Plain numbers with optional decimals
        const numberPattern = /([€$£]?\d+(?:[.:,]\d+)?(?:\s*-\s*[€$£]?\d+(?:[.:,]\d+)?)?)/g;
        
        result = result.replace(numberPattern, '<span class="expanded-number-highlight">$1</span>');
        
        return result;
    },

    /**
     * Markdown link pattern: [text](url)
     * For processing unprocessed markdown links
     */
    LINK_PATTERN: /\[([^\]]+)\]\(([^)]+)\)/g,

    /**
     * Process inline entity references [Name](@type) and unprocessed links
     * @param {string} text - Text containing entity references or links
     * @param {Object} options - Processing options
     * @param {boolean} options.entityAsLink - Render entities as yellow bold links instead of chips
     * @returns {string} Text with entity links and links rendered
     */
    processEntities(text, options = {}) {
        const { entityAsLink: _entityAsLink = false } = options;
        
        // First process entity references - ALL entities become simple anchor links
        let result = text.replace(this.ENTITY_PATTERN, (match, name, type) => {
            const escapedName = this.escapeHtml(name);
            const escapedType = this.escapeHtml(type);
            
            // Create anchor ID from entity name (lowercase, hyphenated)
            const anchorId = name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
            
            // All entities render as simple inline anchor links (cyan, bold)
            return `<a href="#entity-${anchorId}" class="entity-ref" data-entity-type="${escapedType}" data-entity-name="${escapedName}">${escapedName}</a>`;
        });
        
        // Then process any remaining markdown links that weren't converted
        result = result.replace(this.LINK_PATTERN, (match, linkText, url) => {
            // Skip if already processed as entity
            if (url.startsWith('@')) return match;
            
            const escapedText = this.escapeHtml(linkText);
            const escapedUrl = this.escapeHtml(url);
            
            // Check if it's a CTA
            if (this.isCTA(linkText)) {
                return `<a href="${escapedUrl}" target="_blank" class="expanded-btn expanded-btn--primary">🎟 ${escapedText}</a>`;
            }
            
            // Check for social platforms
            const socialPatterns = {
                instagram: /instagram\.com/,
                facebook: /facebook\.com/,
                twitter: /twitter\.com|x\.com/,
                spotify: /spotify\.com/,
                youtube: /youtube\.com|youtu\.be/,
                soundcloud: /soundcloud\.com/,
                bandcamp: /bandcamp\.com/
            };
            const socialEmojis = { 
                instagram: '📷', facebook: '📘', twitter: '🐦',
                spotify: '🎵', youtube: '📺', soundcloud: '☁️', bandcamp: '🎶'
            };
            
            for (const [platform, pattern] of Object.entries(socialPatterns)) {
                if (pattern.test(url)) {
                    return `<a href="${escapedUrl}" target="_blank" class="expanded-social-icon-link" title="${platform}"><span class="social-icon">${socialEmojis[platform]}</span></a>`;
                }
            }
            
            // Regular link as button
            return `<a href="${escapedUrl}" target="_blank" class="expanded-btn">${escapedText}</a>`;
        });
        
        return result;
    },

    /**
     * Detect if a URL should become an embed
     * @param {string} url - URL to check
     * @returns {Object|null} Embed info {type, id, url} or null
     */
    detectEmbed(url) {
        for (const [type, pattern] of Object.entries(this.EMBED_PATTERNS)) {
            const match = url.match(pattern);
            if (match) {
                return { type, match, url };
            }
        }
        return null;
    },

    /**
     * Render a Spotify embed iframe
     * @param {string} url - Spotify URL
     * @returns {string} HTML iframe embed
     */
    renderSpotifyEmbed(url) {
        const match = url.match(this.EMBED_PATTERNS.spotify);
        if (!match) return '';

        const [, type, id] = match;
        // Remove theme=0 to allow Spotify's native colorful mode (extracts colors from album art)
        const embedUrl = `https://open.spotify.com/embed/${type}/${id}?utm_source=generator`;

        return `
            <div class="expanded-spotify-embed">
                <iframe 
                    src="${this.escapeHtml(embedUrl)}" 
                    width="100%" 
                    height="352" 
                    frameborder="0" 
                    allowfullscreen="" 
                    allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture" 
                    loading="lazy"
                ></iframe>
            </div>
        `.trim();
    },

    /**
     * Render a YouTube embed iframe
     * @param {string} url - YouTube URL
     * @returns {string} HTML iframe embed
     */
    renderYouTubeEmbed(url) {
        const match = url.match(this.EMBED_PATTERNS.youtube);
        if (!match) return '';

        const videoId = match[1];
        return `
            <div class="expanded-media-embed">
                <iframe 
                    src="https://www.youtube.com/embed/${this.escapeHtml(videoId)}" 
                    frameborder="0" 
                    allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" 
                    allowfullscreen
                    loading="lazy"
                ></iframe>
            </div>
        `.trim();
    },

    /**
     * Render tags as pill badges
     * @param {string} valuesText - Comma-separated values
     * @param {string} key - The key name (for category styling)
     * @returns {string} HTML for tag badges
     */
    renderTags(valuesText, key) {
        const values = valuesText.split(',').map(v => v.trim()).filter(Boolean);
        if (values.length === 0) return this.escapeHtml(valuesText);

        const categoryClass = `expanded-tag--${key.toLowerCase()}`;
        const badges = values.map(v => 
            `<span class="expanded-tag ${categoryClass}">${this.escapeHtml(v.toUpperCase())}</span>`
        ).join('');

        return `<div class="expanded-tag-group">${badges}</div>`;
    },

    /**
     * Check if a link should be styled as a CTA button
     * @param {string} text - Link text
     * @returns {boolean}
     */
    isCTA(text) {
        const lower = text.toLowerCase();
        return this.CTA_KEYWORDS.some(keyword => lower.includes(keyword));
    },

    /**
     * Create a custom marked renderer with Pulse enhancements
     * @returns {Object} marked renderer object
     */
    createRenderer() {
        const self = this;
        const renderer = new marked.Renderer();

        // Track current section for grouping (reserved for future use)
        let _currentSection = null;
        let _sectionContent = [];

        /**
         * Heading renderer
         * H1 = Title, H2 = Section header, H3+ = Subsection
         */
        renderer.heading = function({ tokens: _tokens, depth, text }) {
            const content = self.processEntities(text);

            if (depth === 1) {
                return `<h2 class="expanded-event-title">${content}</h2>`;
            }
            
            if (depth === 2) {
                return `<span class="expanded-section-header">[ ${content.toUpperCase()} ]</span>`;
            }
            
            if (depth === 3) {
                return `<div class="expanded-event-subtitle">${content}</div>`;
            }

            return `<h${depth}>${content}</h${depth}>`;
        };

        /**
         * Paragraph renderer
         * Detect standalone URLs for embeds, otherwise render as text block
         */
        renderer.paragraph = function({ tokens, text }) {
            const trimmed = text.trim();
            
            // Only render embeds/marquee when paragraph is ONLY a bare URL (no other content)
            // Mixed content like "[Bandcamp](url) https://spotify.com" must fall through
            // to normal parsing where each link is handled separately by renderer.link
            const bareUrlPattern = /^https?:\/\/[^\s]+$/;
            if (bareUrlPattern.test(trimmed)) {
                const embed = self.detectEmbed(trimmed);
                if (embed) {
                    if (embed.type === 'spotify') {
                        return self.renderSpotifyEmbed(trimmed);
                    }
                    if (embed.type === 'youtube') {
                        return self.renderYouTubeEmbed(trimmed);
                    }
                }
                return `<div class="url-marquee"><a href="${self.escapeHtml(trimmed)}" target="_blank">${self.escapeHtml(trimmed)}</a></div>`;
            }

            // Parse inline tokens (emphasis, strong, links, etc.) then process entities
            // This ensures *text* becomes <em>text</em> before entity processing
            const parsedInline = this.parser.parseInline(tokens);
            const processed = self.processEntities(parsedInline);
            
            // Add --long class for paragraphs over 200 chars
            const longClass = text.length > 200 ? ' expanded-event-description--long' : '';
            return `<div class="expanded-event-description${longClass}">${processed}</div>`;
        };

        /**
         * List renderer
         * Detect smart lists with **Key:** Value pattern
         */
        renderer.list = function({ ordered, body, items }) {
            // Check if this is a "smart list" (key-value pairs)
            const hasKeyValue = items.some(item => {
                const text = item.text || '';
                return self.KEY_VALUE_PATTERN.test(text.trim());
            });

            if (hasKeyValue) {
                // Extract all keys to determine if this is entity metadata
                const keys = items.map(item => {
                    const m = (item.text || '').match(self.KEY_VALUE_PATTERN);
                    return m ? m[1].toLowerCase().trim() : '';
                }).filter(Boolean);
                
                // Entity metadata: Type, Genre, Origin → extract origin only for title line
                const isEntityMeta = keys.includes('type') || 
                                     (keys.includes('origin') && keys.includes('genre'));
                
                if (isEntityMeta) {
                    // Find origin value - will be injected into title by renderDocument
                    let origin = '';
                    items.forEach(item => {
                        const text = (item.text || '').trim();
                        const match = text.match(self.KEY_VALUE_PATTERN);
                        if (match) {
                            const [, key, value] = match;
                            if (key.toLowerCase().trim() === 'origin') {
                                origin = value;
                            }
                        }
                    });
                    
                    // Return empty - origin will be handled in entity card rendering
                    // Store origin in a data attribute for later use
                    if (origin) {
                        return `<div class="expanded-entity-origin-data" data-origin="${self.escapeHtml(origin)}" style="display:none;"></div>`;
                    }
                    return '';
                }
                
                // Check if list is just tag keys (Genre, Vibe) - render as tag headers
                const isTagOnlyList = keys.every(k => self.TAG_KEYS.includes(k));
                
                if (isTagOnlyList) {
                    let html = '';
                    items.forEach(item => {
                        const text = (item.text || '').trim();
                        const match = text.match(self.KEY_VALUE_PATTERN);
                        if (match) {
                            const [, key, value] = match;
                            const keyLower = key.toLowerCase().trim();
                            html += `<div class="expanded-tag-header">`;
                            html += `<span class="expanded-tag-header-label">${self.escapeHtml(key.toUpperCase())}</span>`;
                            // Render tags inline
                            const values = value.split(',').map(v => v.trim()).filter(Boolean);
                            values.forEach(v => {
                                const categoryClass = `expanded-tag--${keyLower}`;
                                html += `<span class="expanded-tag ${categoryClass}">${self.escapeHtml(v.toUpperCase())}</span>`;
                            });
                            html += `</div>`;
                        }
                    });
                    return html;
                }
                
                // Regular info-table for non-entity, non-tag-only lists
                let html = '<div class="expanded-info-table">';
                items.forEach(item => {
                    const text = (item.text || '').trim();
                    const match = text.match(self.KEY_VALUE_PATTERN);
                    
                    if (match) {
                        const [, key, value] = match;
                        const keyLower = key.toLowerCase().trim();
                        
                        // Check if this is a tag key - render as tag header
                        if (self.TAG_KEYS.includes(keyLower)) {
                            html += `
                                <div class="expanded-info-row" data-field="${self.escapeHtml(keyLower)}">
                                    <span class="expanded-info-label">${self.escapeHtml(key.toUpperCase())}</span>
                                    <span class="expanded-info-value">${self.renderTags(value, keyLower)}</span>
                                </div>
                            `.trim();
                        } else if (keyLower === 'ticketing' || keyLower === 'tickets') {
                            // Ticketing: render URL as cyan link
                            const urlValue = value.trim();
                            html += `
                                <div class="expanded-info-row" data-field="${self.escapeHtml(keyLower)}">
                                    <span class="expanded-info-label">${self.escapeHtml(key.toUpperCase())}</span>
                                    <span class="expanded-info-value">
                                        <a href="${self.escapeHtml(urlValue)}" target="_blank" class="expanded-info-link">${self.escapeHtml(urlValue)}</a>
                                    </span>
                                </div>
                            `.trim();
                        } else if (keyLower === 'venue') {
                            // Venue: render as production-style venue card
                            // Parse: [VenueName](@venue), Address
                            const venueMatch = value.match(/\[([^\]]+)\]\(@venue\)(?:,\s*(.+))?/);
                            if (venueMatch) {
                                const venueName = venueMatch[1];
                                const address = venueMatch[2] ? venueMatch[2].trim() : null;
                                html += self.renderInlineVenueCard(venueName, address);
                            } else {
                                // Fallback to plain text
                                html += `
                                    <div class="expanded-info-row" data-field="venue">
                                        <span class="expanded-info-label">VENUE</span>
                                        <span class="expanded-info-value">${self.processEntities(value)}</span>
                                    </div>
                                `.trim();
                            }
                        } else {
                            // Regular key-value with entity processing
                            // Highlight numbers for time/price fields
                            const shouldHighlightNumbers = ['time', 'price', 'date'].includes(keyLower);
                            const processedValue = shouldHighlightNumbers 
                                ? self.highlightNumbers(value)
                                : self.processEntities(value);
                            html += `
                                <div class="expanded-info-row" data-field="${self.escapeHtml(keyLower)}">
                                    <span class="expanded-info-label">${self.escapeHtml(key.toUpperCase())}</span>
                                    <span class="expanded-info-value">${processedValue}</span>
                                </div>
                            `.trim();
                        }
                    } else {
                        // Plain list item in smart list context
                        const processed = self.processEntities(text);
                        html += `<div class="expanded-info-value">${processed}</div>`;
                    }
                });
                html += '</div>';
                return html;
            }

            // Check if this looks like a lineup (ordered list of names/entities)
            const isLineup = ordered && items.every(item => {
                const text = (item.text || '').trim();
                // Simple heuristic: short items, possibly with entities
                return text.length < 100 && !self.KEY_VALUE_PATTERN.test(text);
            });

            if (isLineup) {
                // Render lineup as paragraph with entity links joined by commas
                const lineupNames = items.map(item => {
                    const text = (item.text || '').trim();
                    return self.processEntities(text, { entityAsLink: true });
                });
                const lineupText = lineupNames.join(', ');
                return `<div class="expanded-event-description expanded-lineup-paragraph">${lineupText}</div>`;
            }

            // Default list rendering
            const tag = ordered ? 'ol' : 'ul';
            return `<${tag}>${body}</${tag}>`;
        };

        /**
         * List item renderer
         */
        renderer.listitem = function({ text, task, checked }) {
            const processed = self.processEntities(text);
            
            if (task) {
                const checkbox = checked ? '☑' : '☐';
                return `<li>${checkbox} ${processed}</li>`;
            }
            
            return `<li>${processed}</li>`;
        };

        /**
         * Link renderer
         * Detect CTAs and entity references
         */
        renderer.link = function({ href, title, text }) {
            // Check for entity reference - render as simple anchor link
            if (href.startsWith('@')) {
                const entityType = href.substring(1);
                const anchorId = text.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
                return `<a href="#entity-${self.escapeHtml(anchorId)}" class="entity-ref" data-entity-type="${self.escapeHtml(entityType)}" data-entity-name="${self.escapeHtml(text)}">${self.escapeHtml(text)}</a>`;
            }

            // Check for Spotify link - render as embed instead of icon
            const spotifyMatch = href.match(self.EMBED_PATTERNS.spotify);
            if (spotifyMatch && text.toLowerCase() === 'spotify') {
                return self.renderSpotifyEmbed(href);
            }

            // Check for embed URL as link (YouTube, etc.)
            const embed = self.detectEmbed(href);
            if (embed) {
                // Social icon links for non-Spotify embeds
                const platformEmojis = {
                    youtube: '📺',
                    soundcloud: '☁️',
                    bandcamp: '🎶'
                };
                if (platformEmojis[embed.type]) {
                    return `<a href="${self.escapeHtml(href)}" target="_blank" class="expanded-social-icon-link" title="${self.escapeHtml(embed.type)}"><span class="social-icon">${platformEmojis[embed.type]}</span></a>`;
                }
            }

            // Check for social links by domain
            const socialPatterns = {
                instagram: /instagram\.com/,
                facebook: /facebook\.com/,
                twitter: /twitter\.com|x\.com/
            };
            const socialEmojis = { instagram: '📷', facebook: '📘', twitter: '🐦' };
            
            for (const [platform, pattern] of Object.entries(socialPatterns)) {
                if (pattern.test(href)) {
                    return `<a href="${self.escapeHtml(href)}" target="_blank" class="expanded-social-icon-link" title="${self.escapeHtml(platform)}"><span class="social-icon">${socialEmojis[platform]}</span></a>`;
                }
            }

            // Check for CTA
            if (self.isCTA(text)) {
                return `<a href="${self.escapeHtml(href)}" target="_blank" class="expanded-btn expanded-btn--primary">🎟 ${self.escapeHtml(text)}</a>`;
            }

            // Regular link
            const titleAttr = title ? ` title="${self.escapeHtml(title)}"` : '';
            return `<a href="${self.escapeHtml(href)}" target="_blank" class="expanded-btn"${titleAttr}>${self.escapeHtml(text)}</a>`;
        };

        /**
         * Blockquote renderer
         * Render as highlighted quote
         */
        renderer.blockquote = function({ text }) {
            return `<blockquote class="expanded-event-description expanded-event-description--quote">${text}</blockquote>`;
        };

        /**
         * Strong/Bold renderer
         */
        renderer.strong = function({ text }) {
            return `<strong>${self.processEntities(text)}</strong>`;
        };

        /**
         * Emphasis/Italic renderer
         */
        renderer.em = function({ text }) {
            return `<em>${self.processEntities(text)}</em>`;
        };

        /**
         * Code block renderer
         */
        renderer.code = function({ text, lang: _lang }) {
            return `<pre class="expanded-code-block"><code>${self.escapeHtml(text)}</code></pre>`;
        };

        /**
         * Horizontal rule renderer
         */
        renderer.hr = function() {
            return '<hr class="expanded-divider">';
        };

        /**
         * Image renderer
         */
        renderer.image = function({ href, title, text }) {
            const titleAttr = title ? ` title="${self.escapeHtml(title)}"` : '';
            return `<img src="${self.escapeHtml(href)}" alt="${self.escapeHtml(text)}"${titleAttr} class="expanded-image" loading="lazy">`;
        };

        return renderer;
    },

    /**
     * Parse and render Markdown to Pulse HTML
     * @param {string} markdown - Raw markdown text
     * @returns {string} Enhanced HTML
     */
    render(markdown) {
        if (!markdown) return '';

        const renderer = this.createRenderer();
        
        marked.setOptions({
            renderer: renderer,
            gfm: true,
            breaks: false,
            pedantic: false
        });

        return marked.parse(markdown);
    },

    /**
     * Parse Markdown into a structured document with optional entity sections
     * Supports entity separator syntax: === ENTITY: Name ===
     * @param {string} markdown - Full markdown including entity sections
     * @returns {Object} { main: string, entities: Array<{name, content}> }
     */
    parseDocument(markdown) {
        const entityMarker = /^=== ENTITY: (.+?) ===/gm;
        const parts = markdown.split(entityMarker);

        const main = parts[0].trim();
        const entities = [];

        for (let i = 1; i < parts.length; i += 2) {
            const name = parts[i]?.trim();
            const content = (parts[i + 1] || '').trim();
            if (name && content) {
                entities.push({ name, content });
            }
        }

        return { main, entities };
    },

    /**
     * Check if entity is a venue type
     * @param {string} content - Entity content markdown
     * @returns {boolean}
     */
    isVenueEntity(content) {
        const typeMatch = content.match(/\*\*Type:\*\*\s*(\w+)/i);
        return typeMatch && typeMatch[1].toLowerCase() === 'venue';
    },

    /**
     * Extract origin/location from entity content
     * @param {string} content - Entity content markdown
     * @returns {string|null} Origin value or null
     */
    extractOrigin(content) {
        const originMatch = content.match(/\*\*Origin:\*\*\s*([^\n]+)/i);
        return originMatch ? originMatch[1].trim() : null;
    },

    /**
     * Extract venue data from entity content
     * @param {string} content - Entity content markdown
     * @returns {Object} Venue data { name, address, url }
     */
    extractVenueData(content) {
        const nameMatch = content.match(/^#\s*(.+)$/m);
        // Try Address first, then Origin as fallback
        let addressMatch = content.match(/\*\*(?:Address|Location):\*\*\s*(.+)/i);
        if (!addressMatch) {
            addressMatch = content.match(/\*\*Origin:\*\*\s*(.+)/i);
        }
        const urlMatch = content.match(/\[(?:Website|Official Site)\]\(([^)]+)\)/i);
        
        // Also look for bare URLs in content
        const bareUrlMatch = !urlMatch && content.match(/https?:\/\/[^\s)]+/);
        
        return {
            name: nameMatch ? nameMatch[1].trim() : 'Venue',
            address: addressMatch ? addressMatch[1].trim() : null,
            url: urlMatch ? urlMatch[1] : (bareUrlMatch ? bareUrlMatch[0] : null)
        };
    },

    /**
     * Render inline venue card (production style) for Event Details
     * @param {string} name - Venue name
     * @param {string|null} address - Venue address
     * @returns {string} HTML for inline venue card
     */
    renderInlineVenueCard(name, addressPart) {
        // Parse sub-venue from address (format: "Sub-venue, Street Address" or just "Street Address")
        let subVenue = null;
        let address = addressPart;
        
        if (addressPart) {
            // Check if first part is a sub-venue (no numbers, short name)
            const parts = addressPart.split(',').map(p => p.trim());
            if (parts.length > 1 && !/\d/.test(parts[0]) && parts[0].length < 30) {
                subVenue = parts[0];
                address = parts.slice(1).join(', ');
            }
        }
        
        // Render as info-row with venue card as the value
        let html = `
            <div class="expanded-info-row expanded-info-row--venue" data-field="venue">
                <span class="expanded-info-label">VENUE</span>
                <span class="expanded-info-value">
                    <div class="expanded-venue-inline">
                        <span class="expanded-venue-name-inline">🏛 ${this.escapeHtml(name.toUpperCase())}${subVenue ? ' · ' + this.escapeHtml(subVenue) : ''}</span>`;
        
        if (address) {
            const mapsUrl = `https://maps.google.com/?q=${encodeURIComponent(address)}`;
            html += `<a class="expanded-venue-address-link" href="${this.escapeHtml(mapsUrl)}" target="_blank">${this.escapeHtml(address)}</a>`;
        }
        
        html += `</div></span></div>`;
        return html;
    },

    /**
     * Render venue section in production style
     * @param {Object} data - Venue data { name, address, url }
     * @returns {string} HTML for venue section
     */
    renderVenueSection(data) {
        let html = '<div class="expanded-venue-section">';
        html += '<span class="expanded-section-header">[ VENUE ]</span>';
        html += `<div class="expanded-venue-name">🏛 ${this.escapeHtml(data.name.toUpperCase())}</div>`;
        
        html += '<div class="expanded-venue-info">';
        
        if (data.address) {
            const mapsUrl = `https://maps.google.com/?q=${encodeURIComponent(data.address)}`;
            html += `<div class="expanded-venue-info-item">
                <a class="expanded-venue-address-link" href="${this.escapeHtml(mapsUrl)}" target="_blank">${this.escapeHtml(data.address)}</a>
            </div>`;
        }
        
        if (data.url) {
            html += `<div class="expanded-venue-info-item expanded-venue-url-container">
                <a class="expanded-venue-url-link" href="${this.escapeHtml(data.url)}" target="_blank">${this.escapeHtml(data.url)}</a>
            </div>`;
        }
        
        html += '</div></div>';
        return html;
    },

    /**
     * Add inline genre tags to description text
     * @param {string} content - Entity content markdown
     * @returns {string} Modified content with inline genre tags
     */
    injectInlineGenreTags(content) {
        // Extract genre from content
        const genreMatch = content.match(/\*\*Genre:\*\*\s*([^\n]+)/i);
        if (!genreMatch) return content;
        
        const genres = genreMatch[1].split(',').map(g => g.trim()).filter(Boolean);
        if (genres.length === 0) return content;
        
        // Build inline genre tags HTML
        const genreTags = genres.map(g => 
            `<span class="expanded-genre-tag expanded-genre-inline">${this.escapeHtml(g.toLowerCase())}</span>`
        ).join('');
        
        // Find the first paragraph (description) and prepend genres
        const descMatch = content.match(/^(?!-|\*\*|#|===|\[)([A-Z][^#\n]+)/m);
        if (descMatch) {
            content = content.replace(descMatch[0], genreTags + ' ' + descMatch[0]);
        }
        
        return content;
    },

    /**
     * Render a complete Pulse document with entity cards
     * @param {string} markdown - Full markdown with entity sections
     * @returns {string} Complete HTML with main content and entity cards
     */
    renderDocument(markdown) {
        const { main, entities } = this.parseDocument(markdown);

        // Note: Close button and share container are NOT included here.
        // The containing code (event-expander.js) should add UI controls
        // with proper data attributes for functionality.
        let html = this.render(main);

        // Render entity cards - skip venues (already in Event Details)
        entities.forEach(entity => {
            if (this.isVenueEntity(entity.content)) {
                // Skip venue entities - venue info is displayed in Event Details row
                return;
            } else {
                // Regular entity card - extract origin and show with title
                const enhancedContent = this.injectInlineGenreTags(entity.content);
                const origin = this.extractOrigin(entity.content);
                
                // Render title with origin inline
                const nameMatch = entity.content.match(/^#\s*(.+)$/m);
                const entityName = nameMatch ? nameMatch[1].trim() : entity.name;
                
                // Create anchor ID for linking
                const anchorId = entityName.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
                
                html += `<div class="expanded-entity-card" id="entity-${this.escapeHtml(anchorId)}">`;
                
                html += `<div class="expanded-entity-title-row">`;
                html += `<h2 class="expanded-event-title">◆ ${this.escapeHtml(entityName.toUpperCase())}</h2>`;
                if (origin) {
                    html += `<span class="expanded-entity-location">• ${this.escapeHtml(origin)}</span>`;
                }
                html += `</div>`;
                
                // Render rest of content, skipping the title
                const contentWithoutTitle = enhancedContent.replace(/^#\s*.+$/m, '');
                html += this.render(contentWithoutTitle);
                html += '</div>';
            }
        });

        return html;
    },

    /**
     * Slugify a string for use as an anchor ID
     * @param {string} text - Text to slugify
     * @returns {string} Slugified text
     */
    slugify(text) {
        return text.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
    }
};

// Export for module systems and global use
if (typeof module !== 'undefined' && module.exports) {
    module.exports = PulseInterpreter;
}
window.PulseInterpreter = PulseInterpreter;


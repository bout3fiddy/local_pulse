/**
 * Pulse Primitives - Utility Functions
 * 
 * Provides shared utility functions for the Pulse rendering system.
 * These functions are used by the interpreter for common operations.
 * 
 * @module PulsePrimitives
 */

const PulsePrimitives = {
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
     * Get accent color CSS variable for a tag category.
     * Used for dynamic tag styling.
     * 
 * @param {string} category - Tag category (genre, vibe, event-type, etc.)
 * @returns {string} CSS color variable or hex color
 */
    getTagColor(category) {
    const colors = {
        'genre': 'var(--accent-cyan)',
        'vibe': 'var(--accent-purple)',
        'event-type': 'var(--accent-yellow)',
            'style': 'var(--accent-blue)',
            'type': 'var(--accent-green)',
            'mood': 'var(--accent-purple)',
        'default': 'var(--fg-secondary)'
    };
        return colors[category?.toLowerCase()] || colors['default'];
    },

    /**
     * Get emoji icon for a social platform.
     * @param {string} platform - Platform name
     * @returns {string} Emoji icon
     */
    getPlatformEmoji(platform) {
        const emojis = {
            'instagram': '📷',
            'facebook': '📘',
            'twitter': '🐦',
            'spotify': '🎵',
            'youtube': '📺',
            'website': '🌐',
            'bandcamp': '🎶',
            'soundcloud': '☁️',
            'tiktok': '🎵',
            'default': '🔗'
        };
        return emojis[platform?.toLowerCase()] || emojis['default'];
    },

    /**
     * Render a Spotify embed iframe.
     * @param {string} url - Spotify URL
     * @returns {string} HTML iframe embed
     */
    renderSpotifyEmbed(url) {
    if (!url) return '';
    
        let embedUrl = url;
        
        // Convert regular Spotify URLs to embed URLs
        if (url.includes('open.spotify.com/artist/')) {
            const artistId = url.match(/artist\/([a-zA-Z0-9]+)/)?.[1];
            if (artistId) {
                embedUrl = `https://open.spotify.com/embed/artist/${artistId}?utm_source=generator&theme=0`;
            }
        } else if (url.includes('open.spotify.com/track/')) {
            const trackId = url.match(/track\/([a-zA-Z0-9]+)/)?.[1];
            if (trackId) {
                embedUrl = `https://open.spotify.com/embed/track/${trackId}?utm_source=generator&theme=0`;
            }
        } else if (url.includes('open.spotify.com/album/')) {
            const albumId = url.match(/album\/([a-zA-Z0-9]+)/)?.[1];
            if (albumId) {
                embedUrl = `https://open.spotify.com/embed/album/${albumId}?utm_source=generator&theme=0`;
            }
        } else if (url.includes('open.spotify.com/playlist/')) {
            const playlistId = url.match(/playlist\/([a-zA-Z0-9]+)/)?.[1];
            if (playlistId) {
                embedUrl = `https://open.spotify.com/embed/playlist/${playlistId}?utm_source=generator&theme=0`;
            }
        }
        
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
     * Render a YouTube embed iframe.
     * @param {string} url - YouTube URL
     * @returns {string} HTML iframe embed
     */
    renderYouTubeEmbed(url) {
        if (!url) return '';

        let videoId = '';
        if (url.includes('youtu.be/')) {
            videoId = url.split('youtu.be/')[1]?.split(/[?&]/)[0];
        } else if (url.includes('v=')) {
            videoId = url.split('v=')[1]?.split(/[?&]/)[0];
        }
        
        if (!videoId) return '';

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
     * Render an entity chip (artist, venue reference).
     * @param {string} name - Entity name
     * @param {string} type - Entity type (artist, venue, etc.)
     * @returns {string} HTML chip element
     */
    renderEntityChip(name, type) {
        const escapedName = this.escapeHtml(name);
        const escapedType = this.escapeHtml(type || 'entity');

        if (type === 'venue') {
            return `<span class="expanded-venue-inline" data-entity-type="${escapedType}" data-entity-name="${escapedName}">🏛 ${escapedName.toUpperCase()}</span>`;
        }

        return `<span class="entity-ref" data-entity-type="${escapedType}" data-entity-name="${escapedName}">${escapedName}</span>`;
    },

    /**
     * Render an info row (key-value pair).
     * @param {string} key - Label
     * @param {string} value - Value content (can contain HTML)
     * @returns {string} HTML info row
     */
    renderInfoRow(key, value) {
        const escapedKey = this.escapeHtml(key);
        
        return `
            <div class="expanded-info-row" data-field="${this.escapeHtml(key.toLowerCase())}">
                <span class="expanded-info-label">${escapedKey.toUpperCase()}</span>
                <span class="expanded-info-value">${value}</span>
            </div>
        `.trim();
    },

    /**
     * Render a group of tags as pill badges.
     * @param {string[]} values - Array of tag values
     * @param {string} category - Category for color styling
     * @returns {string} HTML tag group
     */
    renderTagGroup(values, category) {
        if (!values || values.length === 0) return '';

        const categoryClass = `expanded-tag--${(category || 'default').toLowerCase()}`;
        const badges = values.map(v => 
            `<span class="expanded-tag ${categoryClass}">${this.escapeHtml(v.toUpperCase())}</span>`
        ).join('');

        return `<div class="expanded-tag-group">${badges}</div>`;
    },

    /**
     * Render a CTA button.
     * @param {string} text - Button text
     * @param {string} url - Button URL
     * @param {boolean} primary - Use primary styling
     * @returns {string} HTML button/link
     */
    renderCTA(text, url, primary = true) {
        const escapedText = this.escapeHtml(text);
        const escapedUrl = this.escapeHtml(url || '#');
        const className = primary ? 'expanded-btn expanded-btn--primary' : 'expanded-btn';

        return `<a href="${escapedUrl}" target="_blank" class="${className}">🎟 ${escapedText}</a>`;
    },

    /**
     * Render a social link icon.
     * @param {string} platform - Platform name
     * @param {string} url - Profile URL
     * @returns {string} HTML social icon link
     */
    renderSocialIcon(platform, url) {
        const emoji = this.getPlatformEmoji(platform);
        const escapedUrl = this.escapeHtml(url || '#');
        const escapedPlatform = this.escapeHtml(platform);
    
    return `
            <a href="${escapedUrl}" target="_blank" class="expanded-social-icon-link" title="${escapedPlatform}">
            <span class="social-icon">${emoji}</span>
        </a>
    `.trim();
}
};

// Export for module systems and global use
if (typeof module !== 'undefined' && module.exports) {
    module.exports = PulsePrimitives;
}
window.PulsePrimitives = PulsePrimitives;


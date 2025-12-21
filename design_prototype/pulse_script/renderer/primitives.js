/**
 * Pulse Script Primitive Renderers - Poster Card Edition
 */

const PulsePrimitives = {
    entityDocs: {},

    setEntityDocs(entities) {
        this.entityDocs = {};
        entities.forEach(e => {
            this.entityDocs[e.name.toLowerCase()] = e;
        });
    },

    text(block) {
        const modifier = block.modifier ? `pulse-text--${block.modifier}` : '';
        let content = this.escapeHtml(block.content);
        
        if (block.entities && block.entities.length > 0) {
            block.entities.forEach(ref => {
                const chip = ref.type === 'entity' 
                    ? `<span class="pulse-entity">${this.escapeHtml(ref.name)}</span>`
                    : `<span class="pulse-venue">${this.escapeHtml(ref.name)}</span>`;
                content = content.replace(ref.placeholder, chip);
            });
        }
        
        // Handle markdown-style bold/italic if any leaked in, but keeping it simple for now
        const tag = block.modifier === 'title' ? 'h1' : (block.modifier === 'subtitle' ? 'h2' : 'p');
        return `<${tag} class="pulse-text ${modifier}">${content}</${tag}>`;
    },

    tag(block) {
        const category = block.category || 'generic';
        const tags = block.values.map(v => 
            `<span class="pulse-tag pulse-tag--${category}">${this.escapeHtml(v)}</span>`
        ).join('');
        return `<div class="pulse-tags">${tags}</div>`;
    },

    value(block) {
        const label = block.category.toUpperCase();
        return `<div class="pulse-value pulse-value--${block.category}">
            <span class="pulse-value__label">${label}</span>
            <span class="pulse-value__content">${this.escapeHtml(block.value)}</span>
        </div>`;
    },

    time(block) {
        let content = this.escapeHtml(this.formatTime(block.value));
        
        // Handle "Time - Act" format for lineup blocks
        if (content.includes(' - ')) {
            const parts = content.split(' - ');
            return `<div class="pulse-lineup-item">
                <span class="pulse-lineup-time">${parts[0]}</span>
                <span class="pulse-lineup-act">${parts.slice(1).join(' - ')}</span>
            </div>`;
        }
        
        return `<div class="pulse-time">${content}</div>`;
    },

    formatTime(value) {
        if (value.includes('T')) {
            try {
                const date = new Date(value);
                const day = String(date.getDate()).padStart(2, '0');
                const months = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'];
                const month = months[date.getMonth()];
                const year = date.getFullYear();
                const hours = String(date.getHours()).padStart(2, '0');
                const minutes = String(date.getMinutes()).padStart(2, '0');
                return `${day} ${month} ${year} — ${hours}:${minutes}`;
            } catch (e) { return value; }
        }
        return value;
    },

    link(block, compact = false) {
        const typeClass = `pulse-link--${block.linkType}`;
        let label = this.escapeHtml(block.label).toUpperCase();
        
        if (compact) {
            const icons = {
                spotify: '<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><path d="M12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S18.627 0 12 0zm5.508 17.302c-.223.367-.697.483-1.064.26-2.99-1.828-6.753-2.243-11.187-1.233-.42.097-.84-.167-.937-.587-.097-.42.167-.84.587-.937 4.863-1.11 9.01-.63 12.33 1.402.367.223.483.697.26 1.064zm1.47-3.253c-.28.457-.877.603-1.334.323-3.42-2.102-8.633-2.713-12.677-1.483-.513.157-1.05-.14-1.207-.653-.157-.513.14-1.05.653-1.207 4.623-1.403 10.37-.71 14.243 1.673.457.28.603.877.323 1.334zm.143-3.42c-4.1-.643-10.857-.873-14.743 1.22-.63.34-1.43.117-1.77-.513-.34-.63-.117-1.43.513-1.77 4.517-2.43 12-2.167 16.743.65.63.353.84 1.153.487 1.783-.353.63-1.153.84-1.783.487z"/></svg>',
                instagram: '<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><path d="M12 2.163c3.204 0 3.584.012 4.85.07 3.252.148 4.771 1.691 4.919 4.919.058 1.265.069 1.645.069 4.849 0 3.205-.012 3.584-.069 4.849-.149 3.225-1.664 4.771-4.919 4.919-1.266.058-1.644.07-4.85.07-3.204 0-3.584-.012-4.849-.07-3.26-.149-4.771-1.699-4.919-4.92-.058-1.265-.07-1.644-.07-4.849 0-3.204.013-3.583.07-4.849.149-3.227 1.664-4.771 4.919-4.919 1.266-.057 1.645-.069 4.849-.069zm0-2.163c-3.259 0-3.66.014-4.947.072-4.358.2-6.78 2.618-6.98 6.98-.059 1.281-.073 1.689-.073 4.948 0 3.259.014 3.66.072 4.947.2 4.358 2.618 6.78 6.98 6.98 1.281.058 1.689.072 4.948.072 3.259 0 3.66-.014 4.947-.072 4.354-.2 6.782-2.618 6.979-6.98.059-1.281.073-1.689.073-4.948 0-3.259-.014-3.66-.072-4.947-.196-4.354-2.617-6.78-6.979-6.98-1.281-.059-1.69-.073-4.949-.073zm0 5.838c-3.403 0-5.838 2.435-5.838 5.838s2.435 5.838 5.838 5.838 5.838-2.435 5.838-5.838-2.435-5.838-5.838-5.838zm0 9.512c-2.029 0-3.673-1.644-3.673-3.674 0-2.029 1.644-3.673 3.673-3.673 2.03 0 3.674 1.644 3.674 3.673 0 2.03-1.644 3.674-3.674 3.674zm6.065-10.903c0 .73-.593 1.322-1.322 1.322-.73 0-1.322-.592-1.322-1.322 0-.73.592-1.322 1.322-1.322.73 0 1.322.592 1.322 1.322z"/></svg>',
                facebook: '<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><path d="M22.675 0h-21.35c-.732 0-1.325.593-1.325 1.325v21.351c0 .731.593 1.324 1.325 1.324h11.495v-9.294h-3.128v-3.622h3.128v-2.671c0-3.1 1.893-4.788 4.659-4.788 1.325 0 2.463.099 2.795.143v3.24l-1.918.001c-1.504 0-1.795.715-1.795 1.763v2.313h3.587l-.467 3.622h-3.12v9.293h6.116c.73 0 1.323-.593 1.323-1.325v-21.35c0-.732-.593-1.325-1.325-1.325z"/></svg>',
                website: '<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><path d="M12 0c-6.627 0-12 5.373-12 12s5.373 12 12 12 12-5.373 12-12-5.373-12-12-12zm9.102 7h-3.142c-.228-1.802-.633-3.411-1.178-4.72 1.812.98 3.333 2.614 4.32 4.72zm-6.03 0h-6.144c-.232-1.887-.563-3.58-.973-4.888 1.29-.53 2.684-.812 4.045-.812 1.362 0 2.755.282 4.045.812-.41 1.308-.741 3.001-.973 4.888zm-10.214 0c.987-2.106 2.508-3.74 4.32-4.72-.545 1.309-.95 2.918-1.178 4.72h-3.142zm-1.058 2h3.345c-.083.966-.145 1.97-.145 3s.062 2.034.145 3h-3.345c-.13-.966-.2-1.97-.2-3s.07-2.034.2-3zm1.802 8h3.142c.228 1.802.633 3.411 1.178 4.72-1.812-.98-3.333-2.614-4.32-4.72zm6.03 0h6.144c.232 1.887.563 3.58.973 4.888-1.29.53-2.684.812-4.045.812-1.362 0-2.755-.282-4.045-.812.41-1.308.741-3.001-.973-4.888zm10.214 0c-.987 2.106-2.508 3.74-4.32 4.72.545-1.309.95-2.918 1.178-4.72h3.142zm1.058-2h-3.345c.083-.966.145-1.97.145-3s-.062-2.034-.145-3h3.345c.13.966.2 1.97.2 3s-.07 2.034-.2 3z"/></svg>',
                link: '<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><path d="M14.851 11.923c-.179-.641-.521-1.246-1.025-1.749l-1.5-1.5c-1.486-1.486-3.892-1.486-5.379 0l-1.5 1.5c-1.486 1.486-1.486 3.892 0 5.379l1.5 1.5c1.486 1.486 3.892 1.486 5.379 0l.147-.147c.306.022.615.033.927.033.737 0 1.464-.065 2.162-.19l-1.38 1.38c-2.523 2.523-6.641 2.523-9.164 0l-1.5-1.5c-2.523-2.523-2.523-6.641 0-9.164l1.5-1.5c2.523-2.523 6.641-2.523 9.164 0l1.5 1.5c1.261 1.261 1.891 2.912 1.891 4.562 0 .19-.007.381-.022.57zm-1.643-4.302l-1.38 1.38c.737 0 1.464-.065 2.162-.19l-.147-.147c-1.486-1.486-3.892-1.486-5.379 0l-1.5 1.5c-1.486 1.486-1.486 3.892 0 5.379l1.5 1.5c1.486 1.486 3.892 1.486 5.379 0l1.5-1.5c.504-.503.846-1.108 1.025-1.749.015-.189.022-.38.022-.57 0-1.65-.63-3.301-1.891-4.562l-1.291-1.541z"/></svg>',
                tickets: '🎟️'
            };
            label = icons[block.linkType] || '🔗';
        }

        const arrow = (!compact && block.linkType !== 'tickets') ? ' ↗' : '';
        return `<a href="${block.url}" target="_blank" class="pulse-link ${typeClass}">${label}${arrow}</a>`;
    },

    media(block) {
        const typeClass = `pulse-media--${block.mediaType}`;
        let embed = '';
        if (block.mediaType === 'spotify') {
            let embedUrl = block.url.replace('open.spotify.com/', 'open.spotify.com/embed/');
            if (!embedUrl.includes('?')) embedUrl += '?utm_source=generator&theme=0';
            embed = `<iframe src="${embedUrl}" width="100%" height="352" frameBorder="0" allowfullscreen="" allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture" loading="lazy"></iframe>`;
        } else if (block.mediaType === 'youtube') {
            let videoId = '';
            if (block.url.includes('youtu.be/')) videoId = block.url.split('youtu.be/')[1].split('?')[0];
            else if (block.url.includes('watch?v=')) videoId = block.url.split('watch?v=')[1].split('&')[0];
            embed = `<iframe src="https://www.youtube.com/embed/${videoId}" width="100%" style="aspect-ratio:16/9" frameborder="0" allowfullscreen loading="lazy"></iframe>`;
        } else {
            embed = `<img src="${block.url}" style="width:100%" />`;
        }
        return `<div class="pulse-media ${typeClass}">${embed}</div>`;
    },

    block(block, renderFn) {
        const typeClass = `pulse-block--${block.blockType}`;
        const content = block.children.map(c => renderFn(c)).join('');
        return `<div class="pulse-block ${typeClass}">${content}</div>`;
    },

    venue(block) {
        return `<div class="pulse-venue-block">
            <span class="venue-label">LOCATION</span>
            <span class="venue-name">${this.escapeHtml(block.name)}</span>
        </div>`;
    },

    entity(block) {
        return `<div class="pulse-entity-block">${this.escapeHtml(block.name)}</div>`;
    },

    escapeHtml(str) {
        if (!str) return '';
        const div = document.createElement('div');
        div.textContent = str;
        return div.innerHTML;
    }
};

if (typeof module !== 'undefined' && module.exports) { module.exports = PulsePrimitives; }

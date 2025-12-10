/**
 * Event Expander - Handles in-place poster card expansion
 * 
 * @summary: Manages click handlers, async data fetching, DOM manipulation,
 *           animations, and URL hash management for expandable poster cards.
 */

(function() {
    'use strict';
    
    let currentlyExpandedId = null;
    let expansionDataCache = new Map(); // Cache fetched event data
    
    /**
     * Initialize event expander on DOM ready.
     */
    function init() {
        const posterWrappers = document.querySelectorAll('.poster-card-wrapper');
        
        posterWrappers.forEach(wrapper => {
            const card = wrapper.querySelector('.poster-card');
            if (!card) return;
            
            // Bind click handler to the wrapper (bubbles from card)
            // Use wrapper so we can detect clicks on the card and its children
            wrapper.addEventListener('click', handleCardClick);
            wrapper.style.cursor = 'pointer';
        });
        
        console.log(`✅ Event expander initialized: ${posterWrappers.length} cards`);
        
        // Handle URL hash on page load
        handleUrlHash();
        
        // Listen for hash changes (browser back/forward)
        window.addEventListener('hashchange', handleUrlHash);
        
        // Handle Escape key to close expanded card
        document.addEventListener('keydown', function(e) {
            if (e.key === 'Escape' && currentlyExpandedId) {
                collapseCard(currentlyExpandedId);
            }
        });
        
        // Handle click outside expanded card (on backdrop)
        document.addEventListener('click', function(e) {
            if (!currentlyExpandedId) return;
            
            const wrapper = document.querySelector(`[data-poster-id="${currentlyExpandedId}"]`);
            if (!wrapper) return;
            
            // Check if click is outside the expanded card content
            const expandedContent = wrapper.querySelector('.poster-expansion-content');
            const card = wrapper.querySelector('.poster-card');
            
            // If click is on the backdrop (wrapper but not card or expansion content)
            if (wrapper.contains(e.target) && 
                !card.contains(e.target) && 
                !expandedContent.contains(e.target)) {
                collapseCard(currentlyExpandedId);
            }
        });
    }
    
    /**
     * Handle card click event.
     * 
     * @type e: Event
     * @param e: Click event
     */
    function handleCardClick(e) {
        // Don't process any clicks inside the expansion container (except handled below)
        // This prevents double-handling when close/share buttons have their own handlers
        if (e.target.closest('.poster-expansion-content') ||
            e.target.closest('.poster-expansion-container')) {
            // Only allow if it's NOT an interactive element (close, share, links)
            // This lets clicking empty space in expansion area collapse the card
            const isInteractive = e.target.closest('.expanded-close-btn') ||
                                 e.target.closest('.expanded-share-btn') ||
                                 e.target.closest('a') ||
                                 e.target.closest('button');
            if (isInteractive) {
                return; // Let the element's own handler deal with it
            }
            // Otherwise, clicking empty space - treat as toggle (handled below)
        }
        
        const wrapper = e.currentTarget.closest('.poster-card-wrapper') || e.currentTarget;
        if (!wrapper || !wrapper.classList.contains('poster-card-wrapper')) {
            console.error('Could not find poster-card-wrapper');
            return;
        }
        
        const posterId = wrapper.dataset.posterId;
        if (!posterId) {
            console.error('No poster-id found on wrapper');
            return;
        }
        
        // Prevent default navigation
        e.preventDefault();
        e.stopPropagation();
        
        console.log(`Card clicked: ${posterId}, currently expanded: ${currentlyExpandedId}`);
        
        // If clicking the same card, collapse it
        if (currentlyExpandedId === posterId) {
            collapseCard(posterId);
            return;
        }
        
        // Collapse any currently expanded card
        if (currentlyExpandedId) {
            collapseCard(currentlyExpandedId);
            // Wait for collapse animation before expanding new one
            setTimeout(() => expandCard(posterId), 300);
        } else {
            expandCard(posterId);
        }
    }
    
    /**
     * Animate grid reflow using FLIP technique (First, Last, Invert, Play).
     * Moves expanded card to top-left and animates all cards smoothly.
     * 
     * @type expandingWrapper: HTMLElement
     * @param expandingWrapper: The wrapper element being expanded
     */
    function animateGridReflow(expandingWrapper) {
        // 1. FIRST - Record initial positions of all cards
        const allCards = Array.from(document.querySelectorAll('.poster-card-wrapper'));
        const firstPositions = new Map();
        allCards.forEach(card => {
            const rect = card.getBoundingClientRect();
            firstPositions.set(card, { x: rect.left, y: rect.top });
        });
        
        // 2. Apply class (triggers CSS order change and expansion)
        expandingWrapper.classList.add('is-expanded');
        
        // 3. LAST - Record new positions after layout change
        requestAnimationFrame(() => {
            allCards.forEach(card => {
                const first = firstPositions.get(card);
                const last = card.getBoundingClientRect();
                
                // 4. INVERT - Calculate delta and apply inverse transform
                const deltaX = first.x - last.left;
                const deltaY = first.y - last.top;
                
                if (Math.abs(deltaX) > 0.5 || Math.abs(deltaY) > 0.5) {
                    card.style.transform = `translate(${deltaX}px, ${deltaY}px)`;
                    card.style.transition = 'none';
                    
                    // 5. PLAY - Animate to final position
                    requestAnimationFrame(() => {
                        card.style.transition = 'transform 0.4s cubic-bezier(0.4, 0, 0.2, 1)';
                        card.style.transform = '';
                        
                        // Clean up transition after animation completes
                        setTimeout(() => {
                            card.style.transition = '';
                        }, 400);
                    });
                }
            });
        });
    }
    
    /**
     * Expand a poster card.
     * 
     * @type posterId: string
     * @param posterId: Poster ID to expand
     */
    async function expandCard(posterId) {
        const wrapper = document.querySelector(`[data-poster-id="${posterId}"]`);
        if (!wrapper) return;
        
        currentlyExpandedId = posterId;
        
        // Get or create expansion content container
        // Check both possible class names for compatibility
        let expansionContent = wrapper.querySelector('.poster-expansion-content') || 
                              wrapper.querySelector('.poster-expansion-container');
        if (!expansionContent) {
            expansionContent = createExpansionContainer();
            // Insert after the poster-card, not at the end
            const card = wrapper.querySelector('.poster-card');
            if (card && card.nextSibling) {
                wrapper.insertBefore(expansionContent, card.nextSibling);
            } else {
                wrapper.appendChild(expansionContent);
            }
        }
        
        // Show loading state
        showLoadingState(expansionContent);
        
        // Fetch event data (use cache if available)
        let eventData;
        if (expansionDataCache.has(posterId)) {
            eventData = expansionDataCache.get(posterId);
            populateExpansionContent(expansionContent, eventData);
        } else {
            try {
                eventData = await fetchEventData(posterId);
                if (eventData) {
                    expansionDataCache.set(posterId, eventData);
                    populateExpansionContent(expansionContent, eventData);
                } else {
                    showErrorState(expansionContent, posterId);
                    return;
                }
            } catch (error) {
                console.error('Failed to fetch event data:', error);
                showErrorState(expansionContent, posterId);
                return;
            }
        }
        
        // Complete expansion animation with FLIP
        requestAnimationFrame(() => {
            // Ensure expansion content is visible (clear any inline display:none from previous collapse)
            if (expansionContent) {
                expansionContent.style.removeProperty('display'); // Let CSS handle it
            }
            
            // Animate grid reflow (moves card to top-left and animates all cards)
            animateGridReflow(wrapper);
            
            // Scroll card into view after expansion
            setTimeout(() => {
                wrapper.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
            }, 100);
        });
        
        // Update URL hash
        updateUrlHash(posterId);
    }
    
    /**
     * Collapse a poster card.
     * 
     * @type posterId: string
     * @param posterId: Poster ID to collapse
     */
    function collapseCard(posterId) {
        const wrapper = document.querySelector(`[data-poster-id="${posterId}"]`);
        if (!wrapper) return;
        
        // Animate grid reflow on collapse (cards return to original positions)
        const allCards = Array.from(document.querySelectorAll('.poster-card-wrapper'));
        const firstPositions = new Map();
        allCards.forEach(card => {
            const rect = card.getBoundingClientRect();
            firstPositions.set(card, { x: rect.left, y: rect.top });
        });
        
        // Remove expanded class (triggers layout change)
        wrapper.classList.remove('is-expanded');
        
        // Hide the expansion content container
        const expansionContent = wrapper.querySelector('.poster-expansion-content') || 
                                wrapper.querySelector('.poster-expansion-container');
        if (expansionContent) {
            expansionContent.style.display = 'none';
        }
        
        // Animate cards back to their new positions
        requestAnimationFrame(() => {
            allCards.forEach(card => {
                const first = firstPositions.get(card);
                const last = card.getBoundingClientRect();
                
                const deltaX = first.x - last.left;
                const deltaY = first.y - last.top;
                
                if (Math.abs(deltaX) > 0.5 || Math.abs(deltaY) > 0.5) {
                    card.style.transform = `translate(${deltaX}px, ${deltaY}px)`;
                    card.style.transition = 'none';
                    
                    requestAnimationFrame(() => {
                        card.style.transition = 'transform 0.4s cubic-bezier(0.4, 0, 0.2, 1)';
                        card.style.transform = '';
                        
                        setTimeout(() => {
                            card.style.transition = '';
                        }, 400);
                    });
                }
            });
        });
        
        currentlyExpandedId = null;
        
        // Clear URL hash
        if (window.location.hash === `#poster=${posterId}`) {
            history.replaceState(null, '', window.location.pathname + window.location.search);
        }
    }
    
    /**
     * Create expansion content container.
     * 
     * @rtype: HTMLElement
     * @return: Expansion container element
     */
    function createExpansionContainer() {
        const container = document.createElement('div');
        container.className = 'poster-expansion-content';
        container.style.display = 'none';
        return container;
    }
    
    /**
     * Show loading state in expansion container.
     * 
     * @type container: HTMLElement
     * @param container: Expansion container element
     */
    function showLoadingState(container) {
        container.innerHTML = `
            <div class="expanded-content-inner">
                <div class="expanded-loading">
                    <div class="expanded-loading-spinner"></div>
                    <div class="expanded-loading-text">LOADING EVENT DETAILS...</div>
                </div>
            </div>
        `;
        container.style.display = 'block';
    }
    
    /**
     * Show error state in expansion container.
     * 
     * @type container: HTMLElement
     * @param container: Expansion container element
     * @type posterId: string
     * @param posterId: Poster ID that failed to load
     */
    function showErrorState(container, posterId) {
        container.innerHTML = `
            <div class="expanded-content-inner">
                <div class="expanded-error">
                    <div class="expanded-error-message">FAILED TO LOAD EVENT DETAILS</div>
                    <button class="expanded-error-retry" onclick="window.eventExpander.retryLoad('${posterId}')">
                        RETRY
                    </button>
                </div>
            </div>
        `;
    }
    
    /**
     * Retry loading event data.
     * 
     * @type posterId: string
     * @param posterId: Poster ID to retry
     */
    function retryLoad(posterId) {
        expansionDataCache.delete(posterId); // Clear cache
        expandCard(posterId);
    }
    
    /**
     * Fetch event data from API.
     * 
     * @type posterId: string
     * @param posterId: Poster ID to fetch
     * @rtype: Promise<Object|null>
     * @return: Event data object or null on error
     */
    async function fetchEventData(posterId) {
        try {
            const response = await fetch(`/api/events/${posterId}`);
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }
            const data = await response.json();
            return data;
        } catch (error) {
            console.error('Error fetching event data:', error);
            return null;
        }
    }
    
    /**
     * Populate expansion content with event data.
     * 
     * @type container: HTMLElement
     * @param container: Expansion container element
     * @type data: Object
     * @param data: Event data object from API
     */
    function populateExpansionContent(container, data) {
        const { event, venue, performers, vision_context, poster_url } = data;
        
        // Filter out Organization entities
        const artists = (performers || []).filter(p => {
            const entityType = (p.entity_type || '').toLowerCase();
            return !entityType.includes('organization') && 
                   !entityType.includes('venue') &&
                   entityType !== 'organization';
        });
        
        let html = '<div class="expanded-content-inner">';
        
        // Close button
        html += '<button class="expanded-close-btn" aria-label="Close">✕</button>';
        
        // Event description (full width at top)
        if (event.description) {
            html += `<div class="expanded-event-description">${escapeHtml(event.description)}</div>`;
        }
        
        // Event Information Table
        html += '<div class="expanded-info-table">';
        html += '<span class="expanded-section-header">[ EVENT INFORMATION ]</span>';
        
        if (event.event_datetime) {
            const date = new Date(event.event_datetime);
            html += `<div class="expanded-info-row"><span class="expanded-info-label">DATE</span><span class="expanded-info-value">${formatDate(date)}</span></div>`;
            const timeStr = formatTime(date);
            if (timeStr !== '00:00') {
                html += `<div class="expanded-info-row"><span class="expanded-info-label">TIME</span><span class="expanded-info-value">${timeStr}</span></div>`;
            }
        } else if (event.schedule && event.schedule.length > 0) {
            html += `<div class="expanded-info-row"><span class="expanded-info-label">DATE</span><span class="expanded-info-value">${escapeHtml(event.schedule[0])}</span></div>`;
        }
        
        if (event.pricing) {
            let priceHtml = formatPricing(event.pricing);
            html += `<div class="expanded-info-row"><span class="expanded-info-label">PRICE</span><span class="expanded-info-value">${priceHtml}</span></div>`;
        }
        
        if (vision_context && vision_context.event_type) {
            html += `<div class="expanded-info-row"><span class="expanded-info-label">EVENT TYPE</span><span class="expanded-info-value">${escapeHtml(vision_context.event_type.toUpperCase())}</span></div>`;
        }
        
        if (vision_context && vision_context.genre_hints && vision_context.genre_hints.length > 0) {
            const genres = vision_context.genre_hints.map(g => escapeHtml(g)).join(' ');
            html += `<div class="expanded-info-row"><span class="expanded-info-label">GENRES</span><span class="expanded-info-value">${genres}</span></div>`;
        }
        
        if (vision_context && vision_context.art_style_tags && vision_context.art_style_tags.length > 0) {
            const artStyles = vision_context.art_style_tags.map(s => escapeHtml(s)).join(' ');
            html += `<div class="expanded-info-row"><span class="expanded-info-label">ART STYLES</span><span class="expanded-info-value">${artStyles}</span></div>`;
        }
        
        html += '</div>'; // End event info table
        
        // Venue Section (full width)
        if (venue) {
            html += '<div class="expanded-venue-section">';
            html += '<span class="expanded-section-header">[ VENUE ]</span>';
            html += `<div class="expanded-venue-name">${escapeHtml(venue.name.toUpperCase())}</div>`;
            
            if (venue.google_places && venue.google_places.address) {
                html += `<div class="expanded-venue-address">${escapeHtml(venue.google_places.address)}</div>`;
            } else if (event.location) {
                html += `<div class="expanded-venue-address">${escapeHtml(event.location)}</div>`;
            }
            
            if (venue.google_places && venue.google_places.rating) {
                const rating = venue.google_places.rating;
                const stars = '★'.repeat(Math.round(rating)) + '☆'.repeat(5 - Math.round(rating));
                html += `<div class="expanded-venue-rating">${stars} ${rating}/5</div>`;
            }
            
            if (venue.google_places && venue.google_places.website) {
                html += `<a href="${escapeHtml(venue.google_places.website)}" target="_blank" class="expanded-venue-link">VISIT WEBSITE</a>`;
            }
            html += '</div>'; // End venue section
        }
        
        // Performing Artists Section
        if (artists.length > 0) {
            html += '<div class="expanded-artists-section">';
            html += '<span class="expanded-section-header">[ PERFORMING ARTISTS ]</span>';
            html += '<div class="expanded-artists-list">';
            
            artists.forEach(artist => {
                html += '<div class="expanded-artist-item">';
                html += `<div class="expanded-artist-header">`;
                html += `<span class="expanded-artist-name">◆ ${escapeHtml(artist.name.toUpperCase())}</span>`;
                if (artist.confidence) {
                    const matchPercent = Math.round(artist.confidence * 100);
                    html += `<span class="expanded-artist-match">${matchPercent}% match</span>`;
                }
                html += `</div>`;
                
                if (artist.entity_type) {
                    html += `<div class="expanded-artist-type">${escapeHtml(formatEntityType(artist.entity_type))}</div>`;
                }
                
                // Artist description
                if (artist.description) {
                    html += `<div class="expanded-artist-description">${escapeHtml(artist.description)}</div>`;
                }
                
                // Artist genres (from Spotify or Google KG)
                const artistGenres = [];
                if (artist.spotify && artist.spotify.genres && Array.isArray(artist.spotify.genres)) {
                    artistGenres.push(...artist.spotify.genres);
                }
                if (artistGenres.length > 0) {
                    html += `<div class="expanded-artist-genres">`;
                    artistGenres.forEach(genre => {
                        html += `<span class="expanded-genre-tag">${escapeHtml(genre)}</span>`;
                    });
                    html += `</div>`;
                }
                
                // Recent News & Mentions (from Google KG)
                if (artist.google_kg && artist.google_kg.news && Array.isArray(artist.google_kg.news) && artist.google_kg.news.length > 0) {
                    html += '<div class="expanded-news-section">';
                    html += '<span class="expanded-news-header">[ RECENT NEWS & MENTIONS ]</span>';
                    html += '<div class="expanded-news-mentions">';
                    artist.google_kg.news.slice(0, 5).forEach(news => {
                        const title = news.title || news.headline || 'News article';
                        const url = news.url || '#';
                        html += `<a href="${escapeHtml(url)}" target="_blank" class="expanded-news-link">📰 ${escapeHtml(title)}</a>`;
                    });
                    html += '</div>';
                    html += '</div>';
                }
                
                // Social media links
                if (artist.social_media) {
                    html += '<div class="expanded-social-links">';
                    if (artist.social_media.instagram) {
                        html += `<a href="${escapeHtml(artist.social_media.instagram)}" target="_blank" class="expanded-social-link">INSTAGRAM</a>`;
                    }
                    if (artist.social_media.facebook) {
                        html += `<a href="${escapeHtml(artist.social_media.facebook)}" target="_blank" class="expanded-social-link">FACEBOOK</a>`;
                    }
                    if (artist.social_media.twitter) {
                        html += `<a href="${escapeHtml(artist.social_media.twitter)}" target="_blank" class="expanded-social-link">TWITTER</a>`;
                    }
                    if (artist.social_media.website) {
                        html += `<a href="${escapeHtml(artist.social_media.website)}" target="_blank" class="expanded-social-link">WEBSITE</a>`;
                    }
                    html += '</div>';
                }
                
                // Spotify embed player
                if (artist.spotify && artist.spotify.url) {
                    const embedUrl = getSpotifyEmbedUrl(artist.spotify.url);
                    if (embedUrl) {
                        html += '<div class="expanded-spotify-embed">';
                        html += `<iframe src="${escapeHtml(embedUrl)}" width="100%" height="352" frameBorder="0" allowfullscreen="" allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture" loading="lazy" style="border-radius: 12px;"></iframe>`;
                        html += '</div>';
                    } else {
                        // Fallback to link if embed URL can't be generated
                        html += `<a href="${escapeHtml(artist.spotify.url)}" target="_blank" class="expanded-artist-spotify-link">[SPOTIFY] [ LISTEN ON SPOTIFY ]</a>`;
                    }
                }
                
                html += '</div>'; // End artist item
            });
            
            html += '</div>'; // End artists list
            html += '</div>'; // End artists section
        }
        
        // Share button (full width at bottom)
        html += '<div class="expanded-share-container">';
        html += `<button class="expanded-share-btn" onclick="window.eventExpander.shareEvent('${data.poster_id}')">`;
        html += '<span class="expanded-share-btn-icon">📤</span>';
        html += '<span>SHARE</span>';
        html += '</button>';
        html += '</div>';
        
        html += '</div>'; // End expanded-content-inner
        
        container.innerHTML = html;
        // Don't set inline display here - let CSS handle it via is-expanded class
        // This ensures CSS grid-area works properly
        
        // Bind close button
        const closeBtn = container.querySelector('.expanded-close-btn');
        if (closeBtn) {
            closeBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                collapseCard(data.poster_id);
            });
        }
    }
    
    /**
     * Format date for display.
     * 
     * @type date: Date
     * @param date: Date object
     * @rtype: string
     * @return: Formatted date string
     */
    function formatDate(date) {
        const months = ['January', 'February', 'March', 'April', 'May', 'June',
                       'July', 'August', 'September', 'October', 'November', 'December'];
        return `${date.getDate()} ${months[date.getMonth()]} ${date.getFullYear()}`;
    }
    
    /**
     * Format time for display.
     * 
     * @type date: Date
     * @param date: Date object
     * @rtype: string
     * @return: Formatted time string (HH:MM)
     */
    function formatTime(date) {
        const hours = String(date.getHours()).padStart(2, '0');
        const minutes = String(date.getMinutes()).padStart(2, '0');
        return `${hours}:${minutes}`;
    }
    
    /**
     * Format pricing for display.
     * 
     * @type pricing: Object|string
     * @param pricing: Pricing object or string
     * @rtype: string
     * @return: Formatted pricing HTML
     */
    function formatPricing(pricing) {
        if (typeof pricing === 'string') {
            return escapeHtml(pricing);
        }
        if (typeof pricing === 'object' && pricing !== null) {
            if (pricing.free) {
                return '<span class="tag">Free</span>';
            }
            if (pricing.min !== undefined && pricing.max !== undefined) {
                const currency = pricing.currency || '€';
                return `<span class="tag">${currency}${pricing.min} - ${currency}${pricing.max}</span>`;
            }
            if (pricing.amount !== undefined) {
                const currency = pricing.currency || '€';
                return `<span class="tag">${currency}${pricing.amount}</span>`;
            }
            if (pricing.details) {
                return escapeHtml(pricing.details);
            }
        }
        return 'Not specified';
    }
    
    /**
     * Format entity type for display.
     * 
     * @type entityType: string
     * @param entityType: Entity type string
     * @rtype: string
     * @return: Formatted entity type
     */
    function formatEntityType(entityType) {
        if (!entityType) return '';
        return entityType.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
    }
    
    /**
     * Escape HTML to prevent XSS.
     * 
     * @type text: string
     * @param text: Text to escape
     * @rtype: string
     * @return: Escaped HTML string
     */
    function escapeHtml(text) {
        if (text == null) return '';
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
    
    /**
     * Convert Spotify URL to embed URL.
     * 
     * @type spotifyUrl: string
     * @param spotifyUrl: Spotify web URL (e.g., https://open.spotify.com/artist/...)
     * @rtype: string|null
     * @return: Spotify embed URL or null if invalid
     */
    function getSpotifyEmbedUrl(spotifyUrl) {
        if (!spotifyUrl || typeof spotifyUrl !== 'string') return null;
        
        // Spotify URLs can be:
        // - https://open.spotify.com/artist/{id}
        // - https://open.spotify.com/track/{id}
        // - https://open.spotify.com/album/{id}
        // - https://open.spotify.com/playlist/{id}
        // - spotify:artist:{id} (URI format)
        
        // Handle URI format (spotify:artist:4Z8W4fKeB5YxbusRsdQVPb)
        if (spotifyUrl.startsWith('spotify:')) {
            const parts = spotifyUrl.split(':');
            if (parts.length >= 3) {
                const type = parts[1]; // artist, track, album, playlist
                const id = parts[2];
                return `https://open.spotify.com/embed/${type}/${id}`;
            }
            return null;
        }
        
        // Handle web URL format
        const urlMatch = spotifyUrl.match(/open\.spotify\.com\/(artist|track|album|playlist)\/([a-zA-Z0-9]+)/);
        if (urlMatch) {
            const type = urlMatch[1];
            const id = urlMatch[2];
            return `https://open.spotify.com/embed/${type}/${id}`;
        }
        
        return null;
    }
    
    /**
     * Update URL hash with poster ID.
     * 
     * @type posterId: string
     * @param posterId: Poster ID
     */
    function updateUrlHash(posterId) {
        const newHash = `#poster=${posterId}`;
        if (window.location.hash !== newHash) {
            history.replaceState(null, '', window.location.pathname + window.location.search + newHash);
        }
    }
    
    /**
     * Handle URL hash on page load or hash change.
     */
    function handleUrlHash() {
        const hash = window.location.hash;
        const match = hash.match(/^#poster=(.+)$/);
        if (match) {
            const posterId = match[1];
            // Small delay to ensure DOM is ready
            setTimeout(() => {
                expandCard(posterId);
            }, 100);
        } else if (currentlyExpandedId) {
            // Hash was cleared, collapse card
            collapseCard(currentlyExpandedId);
        }
    }
    
    /**
     * Share event URL.
     * 
     * @type posterId: string
     * @param posterId: Poster ID to share
     */
    function shareEvent(posterId) {
        const shareUrl = `${window.location.origin}${window.location.pathname}#poster=${posterId}`;
        
        if (navigator.share) {
            navigator.share({
                title: 'Check out this event',
                text: 'Check out this event on Local Pulse',
                url: shareUrl
            }).catch(() => {
                // User cancelled or error - fallback to copy
                copyToClipboard(shareUrl);
            });
        } else {
            copyToClipboard(shareUrl);
        }
    }
    
    /**
     * Copy text to clipboard.
     * 
     * @type text: string
     * @param text: Text to copy
     */
    async function copyToClipboard(text) {
        try {
            await navigator.clipboard.writeText(text);
            // Show feedback (could be enhanced with a toast notification)
            const shareBtn = document.querySelector('.expanded-share-btn');
            if (shareBtn) {
                const originalText = shareBtn.innerHTML;
                shareBtn.innerHTML = '<span class="expanded-share-btn-icon">✓</span><span>COPIED!</span>';
                setTimeout(() => {
                    shareBtn.innerHTML = originalText;
                }, 2000);
            }
        } catch (err) {
            console.error('Failed to copy:', err);
            // Fallback: show URL in alert
            alert(`Share URL: ${text}`);
        }
    }
    
    // Expose public API
    window.eventExpander = {
        expandCard,
        collapseCard,
        retryLoad,
        shareEvent
    };
    
    // Initialize on DOM ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();

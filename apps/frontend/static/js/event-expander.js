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
    let hasHover = false; // Will be set in init()
    
    /**
     * Check if current viewport is mobile (≤768px).
     * 
     * @rtype: boolean
     * @return: True if mobile viewport
     */
    function isMobileViewport() {
        return window.innerWidth <= 768;
    }
    
    /**
     * Clear all preview states from poster cards.
     */
    function clearAllPreviews() {
        const previewedCards = document.querySelectorAll('.poster-card-wrapper.is-previewed');
        previewedCards.forEach(card => {
            card.classList.remove('is-previewed');
        });
    }
    
    /**
     * Handle click on View Details button in preview overlay.
     * 
     * @type posterId: string
     * @param posterId: Poster ID to expand
     */
    function handleViewDetailsClick(posterId) {
        const wrapper = document.querySelector(`[data-poster-id="${posterId}"]`);
        if (wrapper) {
            wrapper.classList.remove('is-previewed');
            expandCard(posterId);
        }
    }
    
    /**
     * Initialize event expander on DOM ready.
     */
    function init() {
        // Detect hover capability and add class to body for CSS targeting
        hasHover = window.matchMedia('(hover: hover)').matches;
        if (hasHover) {
            document.body.classList.add('has-hover');
        }
        
        const posterWrappers = document.querySelectorAll('.poster-card-wrapper');
        
        // Use event delegation on document to catch all clicks, then check if they're on a poster card
        // This is more reliable than attaching to individual wrappers
        document.addEventListener('click', function(e) {
            // Find the closest poster-card-wrapper from the click target
            const wrapper = e.target.closest('.poster-card-wrapper');
            if (!wrapper) return;
            
            const posterId = wrapper.dataset.posterId;
            if (!posterId) {
                console.warn('Wrapper missing data-poster-id attribute:', wrapper);
                return;
            }
            
            // Don't handle clicks on interactive elements inside expansion
            if (e.target.closest('.expanded-share-btn')) {
                return;
            }
            
            // Create event-like object with wrapper as currentTarget
            const syntheticEvent = {
                target: e.target,
                currentTarget: wrapper,
                preventDefault: () => e.preventDefault(),
                stopPropagation: () => e.stopPropagation(),
                closest: (selector) => e.target.closest(selector)
            };
            
            handleCardClick(syntheticEvent);
        }, { capture: false });
        
        // Also attach directly to wrappers as backup
        posterWrappers.forEach((wrapper, index) => {
            const card = wrapper.querySelector('.poster-card');
            if (!card) {
                console.warn('No .poster-card found in wrapper');
                return;
            }
            
            const posterId = wrapper.dataset.posterId;
            if (!posterId) {
                console.warn('Wrapper missing data-poster-id attribute:', wrapper);
                return;
            }
            
            // Bind click handler directly to wrapper
            wrapper.addEventListener('click', handleCardClick);
            wrapper.style.cursor = 'pointer';
            
            // Debug: Log that handler was attached
            console.log(`✅ Attached click handler to card ${index + 1}: ${posterId}`);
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
        // Use capture: false so wrapper click handler runs first
        document.addEventListener('click', function(e) {
            if (!currentlyExpandedId) return;
            
            // Don't interfere with clicks on poster cards (those have their own handlers)
            if (e.target.closest('.poster-card-wrapper')) {
                return;
            }
            
            const wrapper = document.querySelector(`[data-poster-id="${currentlyExpandedId}"]`);
            if (!wrapper) return;
            
            // Check if click is outside the expanded card content
            const expandedContent = wrapper.querySelector('.poster-expansion-content');
            
            // If click is outside the expanded content, collapse
            if (expandedContent && !expandedContent.contains(e.target)) {
                collapseCard(currentlyExpandedId);
            }
        });
        
        // Handle click outside to clear preview states (for touch devices)
        if (!hasHover) {
            document.addEventListener('click', function(e) {
                // Don't clear if clicking on a poster card (that's handled in handleCardClick)
                if (e.target.closest('.poster-card-wrapper')) {
                    return;
                }
                // Clear all previews when clicking outside
                clearAllPreviews();
            });
        }
    }
    
    /**
     * Handle card click event.
     * 
     * @type e: Event
     * @param e: Click event
     */
    function handleCardClick(e) {
        console.log('🔵 handleCardClick called', e.target, e.currentTarget);
        try {
            // Get wrapper from currentTarget (works for both real and synthetic events)
            const wrapper = e.currentTarget;
            if (!wrapper || !wrapper.classList.contains('poster-card-wrapper')) {
                console.error('❌ Could not find poster-card-wrapper', wrapper);
                return;
            }
            
            const posterId = wrapper.dataset.posterId;
            if (!posterId) {
                console.error('❌ No poster-id found on wrapper', wrapper);
                return;
            }
            
            // Get event_id for multi-date events
            const eventId = wrapper.dataset.eventId || null;
            
            // Don't process clicks on interactive elements inside expansion
            const target = e.target;
            
            // Check if clicking on View Details button (handle it specially)
            if (target.closest('.poster-view-details-btn')) {
                wrapper.classList.remove('is-previewed');
                expandCard(posterId, eventId);
                return;
            }
            
            // Ignore other interactive elements
            if (target.closest('.expanded-share-btn') ||
                target.closest('a') ||
                (target.closest('button') && !target.closest('.poster-view-details-btn'))) {
                console.log('⏭️ Click on interactive element, ignoring');
                return;
            }
            
            // Don't process clicks inside expansion container (except empty space which collapses)
            if (target.closest('.poster-expansion-content') ||
                target.closest('.poster-expansion-container')) {
                // Only process if clicking empty space (not interactive elements)
                const isInteractive = target.closest('.expanded-share-btn') ||
                                     target.closest('a') ||
                                     target.closest('button');
                if (isInteractive) {
                    return;
                }
                // Otherwise, clicking empty space - treat as toggle (handled below)
            }
            
            // Prevent default navigation and stop propagation
            if (e.preventDefault) e.preventDefault();
            if (e.stopPropagation) e.stopPropagation();
            
            // Use posterId:eventId format for multi-date events, otherwise just posterId
            const cardIdentifier = eventId ? `${posterId}:${eventId}` : posterId;
            
            console.log(`✅ Card clicked: ${posterId}${eventId ? ' (event_id: ' + eventId + ')' : ''}, currently expanded: ${currentlyExpandedId}`);
            
            // If clicking the same card, collapse it
            if (currentlyExpandedId === cardIdentifier) {
                console.log('📉 Collapsing same card');
                collapseCard(cardIdentifier);
                wrapper.classList.remove('is-previewed');
                return;
            }
            
            // For touch devices (no hover), implement two-tap behavior
            if (!hasHover) {
                // If card is NOT previewed, show preview (first tap)
                if (!wrapper.classList.contains('is-previewed')) {
                    clearAllPreviews();
                    wrapper.classList.add('is-previewed');
                    console.log('📱 First tap: showing preview');
                    return; // Don't expand yet
                }
                // If card IS previewed, expand it (second tap)
                wrapper.classList.remove('is-previewed');
            }
            
            // Collapse any currently expanded card
            if (currentlyExpandedId) {
                console.log('📉 Collapsing previous card, then expanding new one');
                collapseCard(currentlyExpandedId);
                // Wait for collapse animation before expanding new one
                setTimeout(() => expandCard(posterId, eventId), 300);
            } else {
                console.log('📈 Expanding card');
                expandCard(posterId, eventId);
            }
        } catch (error) {
            console.error('❌ Error in handleCardClick:', error, error.stack);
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
     * @type eventId: string|null
     * @param eventId: Optional event ID for multi-date events
     */
    async function expandCard(posterId, eventId = null) {
        // For multi-date events, use event_id to find the specific card
        let wrapper;
        if (eventId) {
            wrapper = document.querySelector(`[data-poster-id="${posterId}"][data-event-id="${eventId}"]`);
        } else {
            wrapper = document.querySelector(`[data-poster-id="${posterId}"]`);
        }
        if (!wrapper) return;
        
        // Use posterId:eventId format for multi-date events, otherwise just posterId
        const cardIdentifier = eventId ? `${posterId}:${eventId}` : posterId;
        currentlyExpandedId = cardIdentifier;
        
        // Mobile: Use overlay (portal to body, not nested flip)
        if (isMobileViewport()) {
            // Create or get overlay - ALWAYS a direct child of body
            let overlay = document.getElementById('mobile-event-overlay');
            if (!overlay) {
                overlay = document.createElement('div');
                overlay.id = 'mobile-event-overlay';
                overlay.className = 'mobile-event-overlay';
                document.body.appendChild(overlay);
            }
            
            // Store reference to originating card for collapse
            overlay.dataset.posterId = posterId;
            
            // Show loading state
            overlay.innerHTML = `
                <button class="mobile-overlay-close" aria-label="Close">✕</button>
                <div class="mobile-overlay-content">
                    <div class="expanded-loading">
                        <div class="expanded-loading-spinner"></div>
                        <div class="expanded-loading-text">LOADING EVENT DETAILS...</div>
                    </div>
                </div>
            `;
            
            // Add close button handler
            const closeBtn = overlay.querySelector('.mobile-overlay-close');
            if (closeBtn) {
                closeBtn.addEventListener('click', (e) => {
                    e.stopPropagation();
                    collapseCard(posterId);
                });
            }
            
            // Show overlay immediately
            overlay.classList.add('is-visible');
            document.body.classList.add('has-expanded-mobile-card');
            
            // Hide other cards
            const posterWall = wrapper.closest('.poster-wall');
            if (posterWall) {
                posterWall.classList.add('has-expanded-mobile');
            }
            
            // Fetch event data (use cache if available)
            // For multi-date events, use event_id in cache key
            const cacheKey = eventId ? `${posterId}:${eventId}` : posterId;
            let eventData;
            if (expansionDataCache.has(cacheKey)) {
                eventData = expansionDataCache.get(cacheKey);
                populateMobileBackContent(overlay, eventData);
            } else {
                try {
                    eventData = await fetchEventData(posterId, eventId);
                    if (eventData) {
                        expansionDataCache.set(cacheKey, eventData);
                        populateMobileBackContent(overlay, eventData);
                    } else {
                        showMobileErrorState(overlay, cardIdentifier);
                        return;
                    }
                } catch (error) {
                    console.error('Failed to fetch event data:', error);
                    showMobileErrorState(overlay, cardIdentifier);
                    return;
                }
            }
            
            // Update URL hash
            updateUrlHash(cardIdentifier);
            return;
        }
        
        // Desktop: Use inline expansion (existing logic)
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
        // For multi-date events, use event_id in cache key
        const cacheKey = eventId ? `${posterId}:${eventId}` : posterId;
        let eventData;
        if (expansionDataCache.has(cacheKey)) {
            eventData = expansionDataCache.get(cacheKey);
            populateExpansionContent(expansionContent, eventData);
        } else {
            try {
                eventData = await fetchEventData(posterId, eventId);
                if (eventData) {
                    expansionDataCache.set(cacheKey, eventData);
                    populateExpansionContent(expansionContent, eventData);
                } else {
                    showErrorState(expansionContent, cardIdentifier);
                    return;
                }
            } catch (error) {
                console.error('Failed to fetch event data:', error);
                showErrorState(expansionContent, cardIdentifier);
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
        // Extract posterId from cardIdentifier for URL hash
        const posterIdForHash = cardIdentifier.includes(':') ? cardIdentifier.split(':')[0] : cardIdentifier;
        updateUrlHash(posterIdForHash);
    }
    
    /**
     * Collapse a poster card.
     * 
     * @type cardIdentifier: string
     * @param cardIdentifier: Poster ID or event ID (for multi-date events) to collapse
     */
    function collapseCard(cardIdentifier) {
        // cardIdentifier could be posterId or eventId for multi-date events
        // Try to find wrapper by event_id first (format: "posterId:eventId"), then by poster_id
        let wrapper;
        if (cardIdentifier.includes(':')) {
            // Multi-date event: format is "posterId:eventId"
            const [posterId, eventId] = cardIdentifier.split(':');
            wrapper = document.querySelector(`[data-poster-id="${posterId}"][data-event-id="${eventId}"]`);
        } else {
            // Single-date event: just posterId
            wrapper = document.querySelector(`[data-poster-id="${cardIdentifier}"]`);
        }
        if (!wrapper) return;
        
        const posterId = wrapper.dataset.posterId;
        
        // Mobile: Hide overlay
        if (isMobileViewport()) {
            const overlay = document.getElementById('mobile-event-overlay');
            if (overlay) {
                overlay.classList.remove('is-visible');
            }
            
            // Remove class from poster-wall to show all cards again
            const posterWall = wrapper.closest('.poster-wall');
            if (posterWall) {
                posterWall.classList.remove('has-expanded-mobile');
            }
            
            // Re-enable body scroll
            document.body.classList.remove('has-expanded-mobile-card');
            currentlyExpandedId = null;
            
            // Clear URL hash
            const currentHash = window.location.hash.slice(1);
            let shouldClear = false;
            
            if (wrapper && wrapper.dataset.slug && currentHash === wrapper.dataset.slug) {
                shouldClear = true;
            } else if (currentHash === `poster=${posterId}`) {
                shouldClear = true;
            }
            
            if (shouldClear) {
                history.replaceState(null, '', window.location.pathname + window.location.search);
            }
            return;
        }
        
        // Desktop: Animate grid reflow on collapse (cards return to original positions)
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
        
        // Clear URL hash (check both slug and UUID formats)
        // wrapper already declared above, reuse it
        const currentHash = window.location.hash.slice(1);
        let shouldClear = false;
        
        if (wrapper && wrapper.dataset.slug && currentHash === wrapper.dataset.slug) {
            shouldClear = true;
        } else if (currentHash === `poster=${posterId}`) {
            shouldClear = true;
        }
        
        if (shouldClear) {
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
    function showErrorState(container, cardIdentifier) {
        container.innerHTML = `
            <div class="expanded-content-inner">
                <div class="expanded-error">
                    <div class="expanded-error-message">FAILED TO LOAD EVENT DETAILS</div>
                    <button class="expanded-error-retry" onclick="window.eventExpander.retryLoad('${cardIdentifier}')">
                        RETRY
                    </button>
                </div>
            </div>
        `;
    }
    
    /**
     * Retry loading event data.
     * 
     * @type cardIdentifier: string
     * @param cardIdentifier: Poster ID or event ID (for multi-date events) to retry
     */
    function retryLoad(cardIdentifier) {
        // Parse cardIdentifier to extract posterId and eventId
        let posterId, eventId;
        if (cardIdentifier.includes(':')) {
            [posterId, eventId] = cardIdentifier.split(':');
        } else {
            posterId = cardIdentifier;
            eventId = null;
        }
        
        // Clear cache (use same cache key format as expandCard)
        const cacheKey = eventId ? `${posterId}:${eventId}` : posterId;
        expansionDataCache.delete(cacheKey);
        expandCard(posterId, eventId);
    }
    
    /**
     * Fetch event data from API.
     * 
     * @type posterId: string
     * @param posterId: Poster ID to fetch
     * @rtype: Promise<Object|null>
     * @return: Event data object or null on error
     */
    async function fetchEventData(posterId, eventId = null) {
        try {
            // For multi-date events, include event_id as query parameter
            let url = `/api/events/${posterId}`;
            if (eventId) {
                url += `?event_id=${encodeURIComponent(eventId)}`;
            }
            const response = await fetch(url);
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
     * Show error state in mobile back face.
     * 
     * @type overlay: HTMLElement
     * @param overlay: Overlay element
     * @type cardIdentifier: string
     * @param cardIdentifier: Poster ID or event ID (for multi-date events) that failed to load
     */
    function showMobileErrorState(overlay, cardIdentifier) {
        overlay.innerHTML = `
            <button class="mobile-overlay-close" aria-label="Close">✕</button>
            <div class="mobile-overlay-content">
                <div class="expanded-error">
                    <div class="expanded-error-message">FAILED TO LOAD EVENT DETAILS</div>
                    <button class="expanded-error-retry" onclick="window.eventExpander.retryLoad('${cardIdentifier}')">
                        RETRY
                    </button>
                </div>
            </div>
        `;
        const closeBtn = overlay.querySelector('.mobile-overlay-close');
        if (closeBtn) {
            closeBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                collapseCard(cardIdentifier);
            });
        }
    }
    
    /**
     * Populate mobile overlay content with event data.
     * 
     * @type overlay: HTMLElement
     * @param overlay: Overlay element (direct child of body)
     * @type data: Object
     * @param data: Event data object from API
     */
    function populateMobileBackContent(overlay, data) {
        const { event, venue, performers, vision_context, poster_id } = data;
        
        // Filter out Organization entities
        const artists = (performers || []).filter(p => {
            const entityType = (p.entity_type || '').toLowerCase();
            return !entityType.includes('organization') && 
                   !entityType.includes('venue') &&
                   entityType !== 'organization';
        });
        
        let html = '<button class="mobile-overlay-close" aria-label="Close">✕</button>';
        html += '<div class="mobile-overlay-content">';
        
        // Add event title at top
        html += `<h2 class="expanded-event-title" style="font-size: 1.2em; margin-bottom: 0.75em; word-wrap: break-word; overflow-wrap: break-word; max-width: 100%;">${escapeHtml(event.title)}</h2>`;
        
        // Event description (full, scrollable)
        if (event.description) {
            html += `<div class="expanded-event-description" style="font-size: 0.85em; margin-bottom: 1em; word-wrap: break-word; overflow-wrap: break-word; max-width: 100%;">${escapeHtml(event.description)}</div>`;
        }
        
        // Event Information Table (condensed)
        html += '<div class="expanded-info-table" style="margin-bottom: 1em; width: 100%; max-width: 100%; box-sizing: border-box;">';
        
        if (event.event_datetime) {
            const date = new Date(event.event_datetime);
            html += `<div class="expanded-info-row" style="padding: 0.75em 0; width: 100%; max-width: 100%; box-sizing: border-box;"><span class="expanded-info-label" style="font-size: 0.75em;">DATE</span><span class="expanded-info-value" style="font-size: 0.85em; word-wrap: break-word; overflow-wrap: break-word;">${formatDate(date)}</span></div>`;
            const timeStr = formatTime(date);
            if (timeStr !== '00:00') {
                html += `<div class="expanded-info-row" style="padding: 0.75em 0; width: 100%; max-width: 100%; box-sizing: border-box;"><span class="expanded-info-label" style="font-size: 0.75em;">TIME</span><span class="expanded-info-value" style="font-size: 0.85em; word-wrap: break-word; overflow-wrap: break-word;">${timeStr}</span></div>`;
            }
        } else if (event.schedule && event.schedule.length > 0) {
            html += `<div class="expanded-info-row" style="padding: 0.75em 0; width: 100%; max-width: 100%; box-sizing: border-box;"><span class="expanded-info-label" style="font-size: 0.75em;">DATE</span><span class="expanded-info-value" style="font-size: 0.85em; word-wrap: break-word; overflow-wrap: break-word;">${escapeHtml(event.schedule[0])}</span></div>`;
        }
        
        if (event.pricing) {
            let priceHtml = formatPricing(event.pricing);
            html += `<div class="expanded-info-row" style="padding: 0.75em 0; width: 100%; max-width: 100%; box-sizing: border-box;"><span class="expanded-info-label" style="font-size: 0.75em;">PRICE</span><span class="expanded-info-value" style="font-size: 0.85em; word-wrap: break-word; overflow-wrap: break-word;">${priceHtml}</span></div>`;
        }
        
        if (vision_context && vision_context.event_type) {
            const eventType = vision_context.event_type.toLowerCase();
            const eventTypeColor = window.getEventTypeColor ? window.getEventTypeColor(eventType) : '#64748b';
            html += `<div class="expanded-info-row" style="padding: 0.75em 0; width: 100%; max-width: 100%; box-sizing: border-box;"><span class="expanded-info-label" style="font-size: 0.75em;">TYPE</span><span class="expanded-info-value" style="font-size: 0.85em; word-wrap: break-word; overflow-wrap: break-word;"><span class="expanded-tag expanded-tag-event-type" style="--tag-color: ${eventTypeColor}; border-color: ${eventTypeColor}; font-size: 0.7em; padding: 0.3em 0.6em;">${escapeHtml(vision_context.event_type.toUpperCase())}</span></span></div>`;
        }
        
        if (vision_context && vision_context.genre_hints && vision_context.genre_hints.length > 0) {
            const genreTags = vision_context.genre_hints.slice(0, 3).map(g => 
                `<span class="expanded-tag expanded-tag-genre" style="font-size: 0.65em; padding: 0.25em 0.5em; word-wrap: break-word;">${escapeHtml(g)}</span>`
            ).join('');
            html += `<div class="expanded-info-row" style="padding: 0.75em 0; width: 100%; max-width: 100%; box-sizing: border-box;"><span class="expanded-info-label" style="font-size: 0.75em;">GENRES</span><span class="expanded-info-value" style="font-size: 0.85em; word-wrap: break-word; overflow-wrap: break-word;">${genreTags}</span></div>`;
        }
        
        html += '</div>'; // End event info table
        
        // Venue Section (condensed)
        if (venue) {
            html += '<div class="expanded-venue-section" style="margin-top: 1em; padding: 1em; background: var(--bg-tertiary); border: 1px solid var(--accent-cyan); border-radius: 4px; width: 100%; max-width: 100%; box-sizing: border-box;">';
            html += '<span class="expanded-section-header" style="font-size: 0.75em;">[ VENUE ]</span>';
            html += `<div class="expanded-venue-name" style="font-size: 1em; margin-bottom: 0.5em; word-wrap: break-word; overflow-wrap: break-word;">🏛 ${escapeHtml(venue.name.toUpperCase())}</div>`;
            
            // Address
            if (venue.google_places && venue.google_places.address) {
                const address = venue.google_places.address;
                let mapsUrl = null;
                if (venue.google_places.google_maps_uri) {
                    mapsUrl = venue.google_places.google_maps_uri;
                } else {
                    mapsUrl = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(address)}`;
                }
                html += `<div style="margin-bottom: 0.5em; width: 100%; max-width: 100%;"><a href="${escapeHtml(mapsUrl)}" target="_blank" class="expanded-venue-address-link" style="font-size: 0.8em; word-wrap: break-word; overflow-wrap: break-word; display: inline-block; max-width: 100%;">${escapeHtml(address)}</a></div>`;
            } else if (event.location) {
                const mapsUrl = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(event.location)}`;
                html += `<div style="margin-bottom: 0.5em; width: 100%; max-width: 100%;"><a href="${escapeHtml(mapsUrl)}" target="_blank" class="expanded-venue-address-link" style="font-size: 0.8em; word-wrap: break-word; overflow-wrap: break-word; display: inline-block; max-width: 100%;">${escapeHtml(event.location)}</a></div>`;
            }
            
            if (venue.google_places && venue.google_places.website) {
                html += `<div style="margin-top: 0.5em; width: 100%; max-width: 100%;"><a href="${escapeHtml(venue.google_places.website)}" target="_blank" style="color: var(--accent-cyan); font-size: 0.8em; word-break: break-all; word-wrap: break-word; overflow-wrap: break-word; display: inline-block; max-width: 100%;">${escapeHtml(venue.google_places.website)}</a></div>`;
            }
            
            html += '</div>';
        }
        
        // Artists Section (condensed - show first 2-3)
        if (artists.length > 0) {
            html += '<div class="expanded-artists-section" style="margin-top: 1em; width: 100%; max-width: 100%; box-sizing: border-box;">';
            html += '<span class="expanded-section-header" style="font-size: 0.75em;">[ ARTISTS ]</span>';
            html += '<div class="expanded-artists-list" style="margin-top: 0.5em; width: 100%; max-width: 100%;">';
            
            artists.slice(0, 3).forEach(artist => {
                html += '<div class="expanded-artist-item" style="padding: 0.75em; margin-bottom: 0.75em; background: var(--bg-tertiary); border: 1px solid var(--border-color); border-radius: 4px; width: 100%; max-width: 100%; box-sizing: border-box;">';
                html += `<span class="expanded-artist-name" style="font-size: 0.9em; display: block; margin-bottom: 0.5em; word-wrap: break-word; overflow-wrap: break-word;">◆ ${escapeHtml(artist.name.toUpperCase())}</span>`;
                
                // Social links (compact)
                if (artist.social_media) {
                    html += '<div class="expanded-social-links" style="display: flex; flex-wrap: wrap; gap: 0.4em; margin-bottom: 0.5em;">';
                    if (artist.social_media.instagram) {
                        html += `<a href="${escapeHtml(artist.social_media.instagram)}" target="_blank" class="expanded-social-link" style="font-size: 0.65em; padding: 0.25em 0.5em;">IG</a>`;
                    }
                    html += '</div>';
                }
                
                // Full description (scrollable)
                if (artist.description) {
                    html += `<div class="expanded-artist-description" style="font-size: 0.75em; color: var(--fg-secondary); word-wrap: break-word; margin-bottom: 0.75em;">${escapeHtml(artist.description)}</div>`;
                }
                
                // Spotify embed player
                if (artist.spotify && artist.spotify.url) {
                    const embedUrl = getSpotifyEmbedUrl(artist.spotify.url);
                    if (embedUrl) {
                        html += '<div class="expanded-spotify-embed" style="margin-top: 0.75em; width: 100%; max-width: 100%; box-sizing: border-box;">';
                        html += `<iframe src="${escapeHtml(embedUrl)}" width="100%" height="152" frameBorder="0" allowfullscreen="" allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture" loading="lazy" style="border-radius: 12px; border: none; max-width: 100%; box-sizing: border-box;"></iframe>`;
                        html += '</div>';
                    } else {
                        // Fallback to link if embed URL can't be generated
                        const spotifyUrl = artist.social_media?.spotify || artist.spotify.url;
                        html += `<div style="margin-top: 0.75em; width: 100%; max-width: 100%;"><a href="${escapeHtml(spotifyUrl)}" target="_blank" class="expanded-social-link" style="font-size: 0.65em; padding: 0.25em 0.5em; display: inline-block; word-wrap: break-word;">SPOTIFY</a></div>`;
                    }
                } else if (artist.social_media && artist.social_media.spotify) {
                    // Fallback: use social_media.spotify if available
                    html += `<div style="margin-top: 0.75em; width: 100%; max-width: 100%;"><a href="${escapeHtml(artist.social_media.spotify)}" target="_blank" class="expanded-social-link" style="font-size: 0.65em; padding: 0.25em 0.5em; display: inline-block; word-wrap: break-word;">SPOTIFY</a></div>`;
                }
                
                html += '</div>';
            });
            
            if (artists.length > 3) {
                html += `<div style="text-align: center; color: var(--fg-tertiary); font-size: 0.75em; margin-top: 0.5em;">+ ${artists.length - 3} more artist${artists.length - 3 > 1 ? 's' : ''}</div>`;
            }
            
            html += '</div>';
            html += '</div>';
        }
        
        // Share button
        html += '<div class="expanded-share-container">';
        html += `<button class="expanded-share-btn" onclick="window.eventExpander.shareEvent('${poster_id}')">`;
        html += '<span class="expanded-share-btn-icon">📤</span>';
        html += '<span>SHARE</span>';
        html += '</button>';
        html += '</div>';
        
        html += '</div>'; // End mobile-overlay-content
        
        overlay.innerHTML = html;
        
        // Add close button handler
        const closeBtn = overlay.querySelector('.mobile-overlay-close');
        if (closeBtn) {
            closeBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                collapseCard(poster_id);
            });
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
        
        // Add event title at top of expanded panel
        html += `<h2 class="expanded-event-title">${escapeHtml(event.title)}</h2>`;
        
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
            const eventType = vision_context.event_type.toLowerCase();
            const eventTypeColor = window.getEventTypeColor ? window.getEventTypeColor(eventType) : '#64748b';
            // Set CSS variable and border-color inline, let CSS handle text color (both default and hover)
            html += `<div class="expanded-info-row"><span class="expanded-info-label">EVENT TYPE</span><span class="expanded-info-value"><span class="expanded-tag expanded-tag-event-type" style="--tag-color: ${eventTypeColor}; border-color: ${eventTypeColor};">${escapeHtml(vision_context.event_type.toUpperCase())}</span></span></div>`;
        }
        
        if (vision_context && vision_context.genre_hints && vision_context.genre_hints.length > 0) {
            const genreTags = vision_context.genre_hints.map(g => 
                `<span class="expanded-tag expanded-tag-genre">${escapeHtml(g)}</span>`
            ).join('');
            html += `<div class="expanded-info-row"><span class="expanded-info-label">GENRES</span><span class="expanded-info-value">${genreTags}</span></div>`;
        }
        
        if (vision_context && vision_context.art_style_tags && vision_context.art_style_tags.length > 0) {
            const artStyleTags = vision_context.art_style_tags.map(s => 
                `<span class="expanded-tag expanded-tag-art-style">${escapeHtml(s)}</span>`
            ).join('');
            html += `<div class="expanded-info-row"><span class="expanded-info-label">ART STYLES</span><span class="expanded-info-value">${artStyleTags}</span></div>`;
        }
        
        html += '</div>'; // End event info table
        
        // Venue Section (full width)
        if (venue) {
            html += '<div class="expanded-venue-section">';
            html += '<span class="expanded-section-header">[ VENUE ]</span>';

            // Venue name with emoji
            html += `<div class="expanded-venue-name">🏛 ${escapeHtml(
                venue.name.toUpperCase()
            )}</div>`;

            // Description from Google Places API
            if (venue.google_places && venue.google_places.editorial_summary) {
                html += `<div class="expanded-venue-description">${escapeHtml(
                    venue.google_places.editorial_summary
                )}</div>`;
            }

            // Generate Google Maps URL first
            let mapsUrl = null;
            if (venue.google_places && venue.google_places.google_maps_uri) {
                mapsUrl = venue.google_places.google_maps_uri;
            } else if (venue.google_places && venue.google_places.address) {
                // Fallback: generate Google Maps search URL from address
                const address = encodeURIComponent(venue.google_places.address);
                mapsUrl = `https://www.google.com/maps/search/?api=1&query=${address}`;
            } else if (event.location) {
                // Fallback: use event location if available
                const location = encodeURIComponent(event.location);
                mapsUrl = `https://www.google.com/maps/search/?api=1&query=${location}`;
            }

            // Address block (no labels, no borders, simple address format)
            html += '<div class="expanded-venue-info">';

            // Address - make it clickable if we have a maps URL
            if (venue.google_places && venue.google_places.address) {
                const address = venue.google_places.address;
                if (mapsUrl) {
                    html += `<div class="expanded-venue-info-item"><a href="${escapeHtml(mapsUrl)}" target="_blank" class="expanded-venue-address-link">${escapeHtml(address)}</a></div>`;
                } else {
                    html += `<div class="expanded-venue-info-item">${escapeHtml(address)}</div>`;
                }
            } else if (event.location) {
                if (mapsUrl) {
                    html += `<div class="expanded-venue-info-item"><a href="${escapeHtml(mapsUrl)}" target="_blank" class="expanded-venue-address-link">${escapeHtml(event.location)}</a></div>`;
                } else {
                    html += `<div class="expanded-venue-info-item">${escapeHtml(event.location)}</div>`;
                }
            }

            if (
                venue.google_places &&
                (venue.google_places.phone_international || venue.google_places.phone)
            ) {
                const phone =
                    venue.google_places.phone_international || venue.google_places.phone;
                html += `<div class="expanded-venue-info-item">${escapeHtml(phone)}</div>`;
            }
            
            if (venue.google_places && venue.google_places.website) {
                const website = venue.google_places.website;
                const websiteEscaped = escapeHtml(website);
                // Always create a container that can detect overflow - we'll check after DOM insertion
                html += `<div class="expanded-venue-info-item expanded-venue-url-container"><a href="${websiteEscaped}" target="_blank" style="color: var(--accent-cyan);" class="expanded-venue-url-link">${websiteEscaped}</a></div>`;
            }

            html += "</div>";

            html += "</div>"; // End venue section
        }
        
        // Performing Artists Section
        if (artists.length > 0) {
            html += '<div class="expanded-artists-section">';
            html += '<span class="expanded-section-header">[ PERFORMING ARTISTS ]</span>';
            html += '<div class="expanded-artists-list">';
            
            artists.forEach(artist => {
                html += '<div class="expanded-artist-item">';
                
                // Artist name
                html += `<span class="expanded-artist-name">◆ ${escapeHtml(artist.name.toUpperCase())}</span>`;
                
                // Social media links - directly below name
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
                
                // Collect genres for inline display within description
                const artistGenres = [];
                if (artist.spotify && artist.spotify.genres && Array.isArray(artist.spotify.genres)) {
                    artistGenres.push(...artist.spotify.genres);
                }
                
                // Artist description with inline genre tags
                if (artist.description || artistGenres.length > 0) {
                    html += `<div class="expanded-artist-description">`;
                    // Insert genre tags inline at the start of description
                    if (artistGenres.length > 0) {
                        artistGenres.forEach(genre => {
                            html += `<span class="expanded-genre-tag expanded-genre-inline">${escapeHtml(genre)}</span> `;
                        });
                    }
                    if (artist.description) {
                        html += escapeHtml(artist.description);
                    }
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
        
        // Check for URL overflow and apply marquee if needed
        requestAnimationFrame(() => {
            const urlContainers = container.querySelectorAll('.expanded-venue-url-container');
            urlContainers.forEach(urlContainer => {
                const link = urlContainer.querySelector('.expanded-venue-url-link');
                if (link) {
                    // Get computed styles
                    const linkStyles = window.getComputedStyle(link);
                    const containerStyles = window.getComputedStyle(urlContainer);
                    
                    // Create a temporary span to measure the actual width needed
                    const tempSpan = document.createElement('span');
                    tempSpan.style.position = 'absolute';
                    tempSpan.style.visibility = 'hidden';
                    tempSpan.style.whiteSpace = 'nowrap';
                    tempSpan.style.fontSize = linkStyles.fontSize;
                    tempSpan.style.fontFamily = linkStyles.fontFamily;
                    tempSpan.style.fontWeight = linkStyles.fontWeight;
                    tempSpan.style.padding = linkStyles.padding;
                    tempSpan.textContent = link.textContent;
                    document.body.appendChild(tempSpan);
                    
                    const linkWidth = tempSpan.offsetWidth;
                    const containerPadding = parseFloat(containerStyles.paddingLeft) + parseFloat(containerStyles.paddingRight);
                    const containerWidth = urlContainer.offsetWidth - containerPadding;
                    document.body.removeChild(tempSpan);
                    
                    // If URL overflows (with small threshold), convert to marquee
                    if (linkWidth > containerWidth + 5) {
                        urlContainer.classList.add('expanded-venue-marquee');
                        const urlText = link.textContent;
                        link.innerHTML = `<span class="expanded-venue-marquee-content">${urlText}</span>`;
                    }
                }
            });
        });
        // Don't set inline display here - let CSS handle it via is-expanded class
        // This ensures CSS grid-area works properly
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
            // FIX: Check for null as well as undefined using loose equality
            if (pricing.min != null && pricing.max != null) {
                const currency = pricing.currency || '€';
                return `<span class="tag">${currency}${pricing.min} - ${currency}${pricing.max}</span>`;
            }
            if (pricing.amount != null) {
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
     * Update URL hash with readable slug.
     * 
     * @type posterId: string
     * @param posterId: Poster ID
     */
    function updateUrlHash(posterId) {
        // For multi-date events, we might have multiple wrappers with same poster_id
        // Use the first one found (they share the same slug anyway)
        const wrapper = document.querySelector(`[data-poster-id="${posterId}"]`);
        if (!wrapper) {
            // Fallback to UUID if slug not found
            const newHash = `#poster=${posterId}`;
            if (window.location.hash !== newHash) {
                history.replaceState(null, '', window.location.pathname + window.location.search + newHash);
            }
            return;
        }
        
        const slug = wrapper.dataset.slug;
        if (slug) {
            const newHash = `#${slug}`;
            // Only update if hash actually changed to avoid unnecessary updates
            if (window.location.hash !== newHash) {
                history.replaceState(null, '', window.location.pathname + window.location.search + newHash);
            }
        } else {
            // Fallback to UUID if slug not available
            const newHash = `#poster=${posterId}`;
            if (window.location.hash !== newHash) {
                history.replaceState(null, '', window.location.pathname + window.location.search + newHash);
            }
        }
    }
    
    /**
     * Handle URL hash on page load or hash change.
     * Supports both readable slug format (#city-event-name) and legacy UUID format (#poster=UUID).
     */
    function handleUrlHash() {
        const hash = window.location.hash.slice(1); // Remove leading #
        if (!hash) {
            // Hash was cleared - collapse if we have an expanded card
            if (currentlyExpandedId) {
                collapseCard(currentlyExpandedId);
            }
            return;
        }
        
        // Try to find card by slug first (readable format: city-event-name)
        const wrapperBySlug = document.querySelector(`[data-slug="${hash}"]`);
        if (wrapperBySlug) {
            const posterId = wrapperBySlug.dataset.posterId;
            if (posterId) {
                // Only expand if not already expanded (avoid re-triggering)
                if (currentlyExpandedId !== posterId) {
                    setTimeout(() => {
                        expandCard(posterId);
                    }, 100);
                }
                return;
            }
        }
        
        // Fallback to legacy UUID format (#poster=UUID)
        const match = hash.match(/^poster=(.+)$/);
        if (match) {
            const posterId = match[1];
            // Only expand if not already expanded
            if (currentlyExpandedId !== posterId) {
                setTimeout(() => {
                    expandCard(posterId);
                }, 100);
            }
        }
        // If hash doesn't match anything, leave current state as-is (don't collapse)
    }
    
    /**
     * Share event URL.
     * 
     * @type posterId: string
     * @param posterId: Poster ID to share
     */
    function shareEvent(posterId) {
        const wrapper = document.querySelector(`[data-poster-id="${posterId}"]`);
        let shareUrl;
        
        if (wrapper && wrapper.dataset.slug) {
            // Use readable slug format
            shareUrl = `${window.location.origin}${window.location.pathname}#${wrapper.dataset.slug}`;
        } else {
            // Fallback to UUID format
            shareUrl = `${window.location.origin}${window.location.pathname}#poster=${posterId}`;
        }
        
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
        shareEvent,
        handleViewDetailsClick
    };
    
    // Initialize on DOM ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();

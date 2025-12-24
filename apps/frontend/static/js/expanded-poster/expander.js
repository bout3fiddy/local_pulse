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
    
    // Cached mobile device detection - determined once at init, persists through session
    // This ensures consistent mobile behavior regardless of orientation changes
    let IS_MOBILE_DEVICE = null;
    
    // Debug toggle - set to true to enable console logging
    const DEBUG = false;
    // eslint-disable-next-line no-console
    const log = (...args) => DEBUG && console.log(...args);
    // eslint-disable-next-line no-console
    const warn = (...args) => DEBUG && console.warn(...args);
    // Always log errors, regardless of DEBUG flag
    
    // Read CSS variables once at init time for performance
    // These values are used for geometric calculations
    let CSS_VARS = null;
    
    // =============================================================================
    // EARLY HASH FETCH - Start API call immediately for direct poster links
    // This runs BEFORE DOMContentLoaded to parallelize fetch with page load
    // =============================================================================
    let earlyHashFetchPromise = null;
    let earlyHashPosterId = null;
    
    (function initEarlyHashFetch() {
        const hash = window.location.hash.slice(1);
        if (!hash) return;
        
        // Only handle UUID format (poster=UUID) - slug format needs DOM to resolve
        const uuidMatch = hash.match(/^poster=([a-f0-9-]{36})$/i);
        if (uuidMatch) {
            earlyHashPosterId = uuidMatch[1];
            earlyHashFetchPromise = fetch(`/api/events/${earlyHashPosterId}`)
                .then((r) => (r.ok ? r.json() : null))
                .catch(() => null);
        }
        
        // For slug format (#city-event-name), we need to wait for DOM
        // A future optimization could add a /api/events/by-slug/{slug} endpoint
    })();
    
    // Prefetch configuration
    const PREFETCH_CONFIG = {
        hoverDelay: 150,           // ms to wait before prefetching on hover
        adjacentCount: 3,          // Number of adjacent cards to prefetch
        batchEnabled: true,        // Use batch API for adjacent cards
        enabled: true              // Master feature flag
    };
    
    // Track active prefetch operations
    let _activeBatchPrefetch = null;  // Promise for current batch request
    let hoverPrefetchTimeout = null;
    
    function initCssVars() {
        const styles = getComputedStyle(document.documentElement);
        CSS_VARS = {
            edgeThreshold: parseFloat(styles.getPropertyValue('--edge-detection-threshold')) || 5,
            bubbleMaxDelay: parseFloat(styles.getPropertyValue('--bubble-animation-max-delay')) || 200,
            expansionColumns: parseInt(styles.getPropertyValue('--expansion-columns')) || 3,
        };
    }
    
    /**
     * Detect if user is on a mobile device using multi-layered approach.
     * Determined once at initialization and cached for session stability.
     * 
     * Detection layers (combined with OR logic):
     * 1. Navigator userAgentData.mobile (modern API - Chrome, Edge, Opera)
     * 2. Media query (pointer: coarse) - touch-first input devices
     * 3. User-Agent string fallback (legacy browsers + DevTools emulation)
     * 
     * Note: All signals are checked and combined with OR logic to ensure
     * DevTools device emulation works (which modifies UA but not userAgentData).
     * 
     * @rtype: boolean
     * @return: True if on mobile device
     */
    function detectMobileDevice() {
        // Check all signals and combine with OR logic
        // This ensures DevTools emulation works (via UA string)
        // while still being accurate on real devices (via userAgentData)
        
        // 1. Modern API (most reliable on real devices)
        const isUserAgentDataMobile = navigator.userAgentData?.mobile === true;
        
        // 2. Touch-first input device
        const isMobilePointer = window.matchMedia("(pointer: coarse)").matches;
        
        // 3. User-Agent string (works in DevTools emulation + legacy browsers)
        const isMobileUA = /Mobi|Android|iPhone|iPad|iPod|webOS|BlackBerry|IEMobile|Opera Mini/i.test(navigator.userAgent);
        
        // Any signal being true indicates mobile
        return isUserAgentDataMobile || isMobilePointer || isMobileUA;
    }
    
    /**
     * Check if device is mobile (uses cached detection).
     * Returns stable value that doesn't change with viewport/orientation.
     * 
     * @rtype: boolean
     * @return: True if on mobile device
     */
    function isMobileDevice() {
        if (IS_MOBILE_DEVICE === null) {
            IS_MOBILE_DEVICE = detectMobileDevice();
            log(`📱 Mobile device detection: ${IS_MOBILE_DEVICE}`);
        }
        return IS_MOBILE_DEVICE;
    }
    
    /**
     * Check if current viewport is narrow (≤768px).
     * Used for CSS-related viewport checks, not device detection.
     * 
     * @rtype: boolean
     * @return: True if narrow viewport
     */
    function _isNarrowViewport() {
        return window.innerWidth <= 768;
    }
    
    /**
     * Check if a click is within a padding zone around the like button overlay.
     * Prevents card expansion when clicking near the like button.
     * 
     * @type wrapper: Element
     * @param wrapper: The poster card wrapper element
     * @type clickX: number
     * @param clickX: X coordinate of the click
     * @type clickY: number
     * @param clickY: Y coordinate of the click
     * @type padding: number
     * @param padding: Padding in pixels around the button (default: 15px)
     * 
     * @rtype: boolean
     * @return: True if click is within padding zone around like button
     */
    function isClickNearLikeButton(wrapper, clickX, clickY, padding = 15) {
        // Find the like button overlay within this wrapper
        const likeButtonOverlay = wrapper.querySelector('.like-button-overlay');
        if (!likeButtonOverlay) {
            return false;
        }
        
        // Get the bounding rectangle of the button
        const buttonRect = likeButtonOverlay.getBoundingClientRect();
        
        // Expand the rectangle by padding amount
        const expandedRect = {
            left: buttonRect.left - padding,
            right: buttonRect.right + padding,
            top: buttonRect.top - padding,
            bottom: buttonRect.bottom + padding
        };
        
        // Check if click coordinates fall within expanded rectangle
        return clickX >= expandedRect.left &&
               clickX <= expandedRect.right &&
               clickY >= expandedRect.top &&
               clickY <= expandedRect.bottom;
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
        // Initialize CSS variable cache
        initCssVars();
        
        // Initialize mobile device detection (cached for session)
        const isMobile = isMobileDevice(); // This will cache the result
        
        // Add device class to body for CSS targeting (works across all orientations)
        if (isMobile) {
            document.body.classList.add('is-mobile-device');
        }
        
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
                warn('Wrapper missing data-poster-id attribute:', wrapper);
                return;
            }
            
            // Don't handle clicks on like buttons (handled by likes.js)
            const isLikeButton = e.target.closest('.like-button, .like-button-overlay, .pixel-heart');
            if (isLikeButton) {
                log('⏭️ Click on like button, ignoring in event-expander');
                return;
            }
            
            // Don't handle clicks within padding zone around like button overlay
            // Prevents card expansion when user tries to click like but misses slightly
            if (isClickNearLikeButton(wrapper, e.clientX, e.clientY)) {
                log('⏭️ Click near like button overlay, ignoring in event-expander');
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
        
        // Event delegation for security-action buttons (share, retry)
        // This replaces inline onclick handlers to prevent XSS
        document.addEventListener('click', function(e) {
            // Handle share button clicks
            const shareBtn = e.target.closest('[data-action="share"]');
            if (shareBtn) {
                e.preventDefault();
                e.stopPropagation();
                const posterId = shareBtn.dataset.posterId;
                if (posterId) {
                    shareEvent(posterId);
                }
                return;
            }
            
            // Handle retry button clicks
            const retryBtn = e.target.closest('[data-action="retry"]');
            if (retryBtn) {
                e.preventDefault();
                e.stopPropagation();
                const cardIdentifier = retryBtn.dataset.cardIdentifier;
                if (cardIdentifier) {
                    retryLoad(cardIdentifier);
                }
                return;
            }
        }, { capture: true }); // Use capture to handle before other handlers
        
        // Also attach directly to wrappers as backup
        posterWrappers.forEach((wrapper, index) => {
            const card = wrapper.querySelector('.poster-card');
            if (!card) {
                warn('No .poster-card found in wrapper');
                return;
            }
            
            const posterId = wrapper.dataset.posterId;
            if (!posterId) {
                warn('Wrapper missing data-poster-id attribute:', wrapper);
                return;
            }
            
            // Bind click handler directly to wrapper
            wrapper.addEventListener('click', function(e) {
                handleCardClick(e);
            });
            wrapper.style.cursor = 'pointer';
            
            // Debug: Log that handler was attached
            log(`✅ Attached click handler to card ${index + 1}: ${posterId}`);
        });
        
        log(`✅ Event expander initialized: ${posterWrappers.length} cards`);
        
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
        
        // Removed click-outside-to-close behavior - only X button closes the card
        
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
        
        // Set up hover-based prefetching for desktop
        setupHoverPrefetch();
        
        // Set up date badge animation for multi-day events
        setupDateBadgeAnimation();
        
        // Handle viewport resize - cleanup mobile overlay when transitioning to desktop
        window.addEventListener('resize', handleViewportChange);
    }
    
    /**
     * Set up date badge animation for multi-day events.
     * No longer needed - all dates are displayed horizontally.
     */
    function setupDateBadgeAnimation() {
        // All dates are now displayed horizontally, no animation needed
    }
    
    /**
     * Handle viewport size changes.
     * On mobile devices: No-op (mobile behavior is consistent across orientations).
     * On desktop: Handle edge case cleanup if mobile overlay somehow exists.
     */
    function handleViewportChange() {
        // On mobile devices, don't do anything - behavior stays consistent across orientations
        if (isMobileDevice()) {
            log('📱 Viewport changed on mobile device - no action needed (behavior stays consistent)');
            return;
        }
        
        // Desktop-only: Handle edge case where mobile overlay somehow exists
        const overlay = document.getElementById('mobile-event-overlay');
        if (overlay && overlay.classList.contains('is-visible')) {
            log('🖥️ Desktop with visible mobile overlay - cleaning up');
            
            overlay.classList.remove('is-visible');
            document.body.classList.remove('has-expanded-mobile-card');
            
            const posterWall = document.querySelector('.poster-wall');
            if (posterWall) {
                posterWall.classList.remove('has-expanded-mobile');
            }
            
            const posterId = overlay.dataset.posterId;
            currentlyExpandedId = null;
            
            // Clear URL hash
            if (posterId) {
                const wrapper = document.querySelector(`[data-poster-id="${posterId}"]`);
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
        }
    }
    
    /**
     * Handle card click event.
     * 
     * @type e: Event
     * @param e: Click event
     */
    function handleCardClick(e) {
        log('🔵 handleCardClick called', e.target, e.currentTarget);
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
            
            // Ignore clicks when text is selected (prevents card collapse when copying text)
            const selection = window.getSelection();
            if (selection && selection.toString().trim().length > 0) {
                log('⏭️ Text is selected, ignoring click to prevent card collapse');
                return;
            }
            
            // Don't process clicks on interactive elements inside expansion
            const target = e.target;
            
            // Check if clicking on View Details button (handle it specially)
            if (target.closest('.poster-view-details-btn')) {
                wrapper.classList.remove('is-previewed');
                expandCard(posterId);
                return;
            }
            
            // Ignore like buttons (handled by likes.js)
            const isLikeInHandler = target.closest('.like-button, .like-button-overlay, .pixel-heart');
            if (isLikeInHandler) {
                log('⏭️ Click on like button, ignoring');
                return;
            }
            
            // Don't handle clicks within padding zone around like button overlay
            // Prevents card expansion when user tries to click like but misses slightly
            if (e.clientX !== undefined && e.clientY !== undefined) {
                if (isClickNearLikeButton(wrapper, e.clientX, e.clientY)) {
                    log('⏭️ Click near like button overlay, ignoring');
                    return;
                }
            }
            
            // Ignore other interactive elements (but NOT the poster image - clicking it collapses)
            if (target.closest('.expanded-share-btn') ||
                target.closest('a') ||
                (target.closest('button') && !target.closest('.poster-view-details-btn'))) {
                log('⏭️ Click on interactive element, ignoring');
                return;
            }
            
            // Use posterId as card identifier
            const cardIdentifier = posterId;
            
            // Don't process clicks inside expansion container - let users interact with content
            if (target.closest('.poster-expansion-content') ||
                target.closest('.poster-expansion-container')) {
                // Ignore clicks inside expansion content
                log('⏭️ Click inside expansion content, ignoring');
                return;
            }
            
            // If clicking on the poster image of an already expanded card, collapse it
            if (currentlyExpandedId === cardIdentifier) {
                // Only collapse if clicking on the poster image or poster card area
                if (target.closest('.poster-card-inner') || target.closest('.poster-card')) {
                    log('📉 Clicking on expanded poster to collapse');
                    // Stop propagation to prevent document-level handler from re-expanding
                    if (e.stopPropagation) e.stopPropagation();
                    collapseCard(cardIdentifier);
                    return;
                }
                // Ignore other clicks on expanded card
                log('⏭️ Click on expanded card (not poster), ignoring');
                return;
            }
            
            // Prevent default navigation and stop propagation
            if (e.preventDefault) e.preventDefault();
            if (e.stopPropagation) e.stopPropagation();
            
            log(`✅ Card clicked: ${posterId}, currently expanded: ${currentlyExpandedId}`);
            
            // For touch devices (no hover), implement two-tap behavior
            if (!hasHover) {
                // If card is NOT previewed, show preview (first tap)
                if (!wrapper.classList.contains('is-previewed')) {
                    clearAllPreviews();
                    wrapper.classList.add('is-previewed');
                    log('📱 First tap: showing preview');
                    
                    // Prefetch data (with adjacent cards) while user sees the preview
                    prefetchEventData(posterId, wrapper);
                    
                    return; // Don't expand yet
                }
                // If card IS previewed, expand it (second tap)
                wrapper.classList.remove('is-previewed');
            }
            
            // Collapse any currently expanded card
            if (currentlyExpandedId) {
                log('📉 Collapsing previous card, then expanding new one');
                collapseCard(currentlyExpandedId);
                // Wait for collapse animation before expanding new one
                setTimeout(() => expandCard(posterId), 300);
            } else {
                log('📈 Expanding card');
                expandCard(posterId);
            }
        } catch (error) {
            console.error('❌ Error in handleCardClick:', error, error.stack);
        }
    }
    
    /**
     * Calculate grid position using geometric detection.
     * Returns { isRightEdge, needsRepositioning, startColumn, rowNumber }
     * 
     * Uses getBoundingClientRect() to detect if a poster is visually at the right edge
     * or would overflow when expanding, and calculates its row number. This is more robust than 
     * index-based calculations because it works regardless of column count, hidden 
     * elements, or responsive reflows.
     * 
     * @type wrapper: HTMLElement
     * @param wrapper: The poster card wrapper element
     * @rtype: Object
     * @return: Object with isRightEdge boolean, needsRepositioning boolean, startColumn number, and rowNumber (1-indexed)
     */
    function getGridPosition(wrapper) {
        const posterWall = wrapper.closest('.poster-wall');
        if (!posterWall) return { isRightEdge: false, needsRepositioning: false, startColumn: null, rowNumber: 1 };
        
        // Get bounding rectangles for geometric comparison
        const wallRect = posterWall.getBoundingClientRect();
        const wrapperRect = wrapper.getBoundingClientRect();
        
        // Check computed style for padding/border that might offset the content box
        const wallStyle = window.getComputedStyle(posterWall);
        const paddingRight = parseFloat(wallStyle.paddingRight) || 0;
        const paddingLeft = parseFloat(wallStyle.paddingLeft) || 0;
        const borderRight = parseFloat(wallStyle.borderRightWidth) || 0;
        const borderLeft = parseFloat(wallStyle.borderLeftWidth) || 0;
        
        // Calculate the visual edges of the content area
        const containerRightEdge = wallRect.right - paddingRight - borderRight;
        const _containerLeftEdge = wallRect.left + paddingLeft + borderLeft;
        
        // Check if the wrapper's right side is within a small threshold of the container's right edge
        // We use a small threshold to account for sub-pixel rendering differences
        const isRightEdge = Math.abs(containerRightEdge - wrapperRect.right) < CSS_VARS.edgeThreshold;
        
        // Calculate row number by finding unique row top positions
        const allWrappers = Array.from(posterWall.querySelectorAll('.poster-card-wrapper'))
            .filter(w => w.style.display !== 'none' && !w.classList.contains('is-expanded'));
        
        // Find unique row top positions (with tolerance for sub-pixel differences)
        const rowTops = [];
        allWrappers.forEach(w => {
            const top = w.getBoundingClientRect().top;
            if (!rowTops.some(rt => Math.abs(rt - top) < 10)) {
                rowTops.push(top);
            }
        });
        rowTops.sort((a, b) => a - b);
        
        // Find which row this wrapper is in (1-indexed)
        const wrapperTop = wrapperRect.top;
        let rowNumber = 1;
        for (let i = 0; i < rowTops.length; i++) {
            if (Math.abs(rowTops[i] - wrapperTop) < 10) {
                rowNumber = i + 1;
                break;
            }
        }
        
        // Calculate actual column count from grid template
        const gridTemplateColumns = wallStyle.gridTemplateColumns;
        const totalColumns = gridTemplateColumns ? gridTemplateColumns.split(' ').length : 0;
        
        // Get expansion column count
        const expansionColumns = CSS_VARS.expansionColumns || 3;
        
        // Find which column this card is in (1-indexed) by finding cards in same row
        const cardsInSameRow = allWrappers
            .filter(w => {
                const rect = w.getBoundingClientRect();
                return Math.abs(rect.top - wrapperRect.top) < 10;
            })
            .sort((a, b) => a.getBoundingClientRect().left - b.getBoundingClientRect().left);
        
        const columnIndex = cardsInSameRow.findIndex(w => w === wrapper) + 1;
        
        // Check if expansion would overflow: columnIndex + expansionColumns - 1 > totalColumns
        // Example: column 3 in 4-column grid with 3-column expansion: 3 + 3 - 1 = 5 > 4 → overflow
        const wouldOverflow = totalColumns > 0 && columnIndex + expansionColumns - 1 > totalColumns;
        
        // Calculate correct starting column if overflow
        // startColumn + expansionColumns - 1 = totalColumns
        // startColumn = totalColumns - expansionColumns + 1
        let startColumn = null;
        if (wouldOverflow && !isRightEdge) {
            startColumn = totalColumns - expansionColumns + 1;
            if (startColumn < 1) startColumn = 1;
        }
        
        return { 
            isRightEdge, 
            needsRepositioning: wouldOverflow && !isRightEdge, 
            startColumn, 
            rowNumber 
        };
    }
    
    /**
     * Calculate staggered animation delays for bubble effect.
     * Cards closer to the expanded card animate first, creating a ripple.
     * 
     * @type expandedWrapper: HTMLElement
     * @param expandedWrapper: The wrapper element being expanded
     * @type posterWall: HTMLElement
     * @param posterWall: The parent poster-wall container
     */
    function setBubbleDelays(expandedWrapper, posterWall) {
        const expandedRect = expandedWrapper.getBoundingClientRect();
        const expandedCenter = {
            x: expandedRect.left + expandedRect.width / 2,
            y: expandedRect.top + expandedRect.height / 2
        };
        
        const allWrappers = posterWall.querySelectorAll('.poster-card-wrapper:not(.is-expanded)');
        const maxDelay = CSS_VARS.bubbleMaxDelay;
        let maxDistance = 0;
        
        // First pass: find max distance
        allWrappers.forEach(wrapper => {
            if (wrapper.style.display === 'none') return;
            const rect = wrapper.getBoundingClientRect();
            const center = {
                x: rect.left + rect.width / 2,
                y: rect.top + rect.height / 2
            };
            const distance = Math.sqrt(
                Math.pow(center.x - expandedCenter.x, 2) + 
                Math.pow(center.y - expandedCenter.y, 2)
            );
            maxDistance = Math.max(maxDistance, distance);
        });
        
        // Second pass: set delays proportional to distance
        allWrappers.forEach(wrapper => {
            if (wrapper.style.display === 'none') {
                wrapper.style.removeProperty('--bubble-delay');
                return;
            }
            const rect = wrapper.getBoundingClientRect();
            const center = {
                x: rect.left + rect.width / 2,
                y: rect.top + rect.height / 2
            };
            const distance = Math.sqrt(
                Math.pow(center.x - expandedCenter.x, 2) + 
                Math.pow(center.y - expandedCenter.y, 2)
            );
            // Closer cards = shorter delay (animate first)
            const delay = maxDistance > 0 ? Math.round((distance / maxDistance) * maxDelay) : 0;
            wrapper.style.setProperty('--bubble-delay', `${delay}ms`);
        });
    }
    
    /**
     * Clear all bubble delays from cards.
     * 
     * @type posterWall: HTMLElement
     * @param posterWall: The parent poster-wall container
     */
    function clearBubbleDelays(posterWall) {
        const allWrappers = posterWall.querySelectorAll('.poster-card-wrapper');
        allWrappers.forEach(wrapper => {
            wrapper.style.removeProperty('--bubble-delay');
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
        
        // Mobile: Use overlay (portal to body, not nested flip)
        if (isMobileDevice()) {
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
                <button class="btn btn--close mobile-overlay-close" aria-label="Close">✕</button>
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
            const cacheKey = posterId;
            let eventData;
            if (expansionDataCache.has(cacheKey)) {
                eventData = expansionDataCache.get(cacheKey);
                populateMobileBackContent(overlay, eventData);
                
                // Check if user can edit and show edit button
                if (window.PulseEditor) {
                    try {
                        // Check if user can edit this poster
                        const canEdit = await window.PulseEditor.checkCanEdit(posterId);
                        const editBtn = overlay.querySelector('.edit-event-btn');
                        if (editBtn) {
                            if (canEdit) {
                                editBtn.style.display = 'block';
                                editBtn.onclick = (e) => {
                                    e.stopPropagation();
                                    window.PulseEditor.openForPoster(posterId);
                                };
                            } else {
                                editBtn.style.display = 'none';
                            }
                        }
                    } catch (error) {
                        // EditMode failures are non-critical - log but don't break expansion
                        console.error('Failed to check edit permission (non-critical):', error);
                        const editBtn = overlay.querySelector('.edit-event-btn');
                        if (editBtn) {
                            editBtn.style.display = 'none';
                        }
                    }
                }
            } else {
                try {
                    eventData = await fetchEventData(posterId);
                    if (eventData) {
                        expansionDataCache.set(cacheKey, eventData);
                        populateMobileBackContent(overlay, eventData);
                        
                        // Check if user can edit and show edit button
                        if (window.PulseEditor) {
                            try {
                                // Check if user can edit this poster
                                const canEdit = await window.PulseEditor.checkCanEdit(posterId);
                                const editBtn = overlay.querySelector('.edit-event-btn');
                                if (editBtn) {
                                    if (canEdit) {
                                        editBtn.style.display = 'block';
                                        editBtn.onclick = (e) => {
                                            e.stopPropagation();
                                            window.PulseEditor.openForPoster(posterId);
                                        };
                                    } else {
                                        editBtn.style.display = 'none';
                                    }
                                }
                            } catch (error) {
                                // EditMode failures are non-critical - log but don't break expansion
                                console.error('Failed to check edit permission (non-critical):', error);
                                const editBtn = overlay.querySelector('.edit-event-btn');
                                if (editBtn) {
                                    editBtn.style.display = 'none';
                                }
                            }
                        }
                    } else {
                        showMobileErrorState(overlay, posterId);
                        return;
                    }
                } catch (error) {
                    console.error('Failed to fetch event data:', error);
                    showMobileErrorState(overlay, posterId);
                    return;
                }
            }
            
            // Update URL hash
            updateUrlHash(posterId);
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
        
        // Check grid position for edge handling using geometric detection
        // Calculate now but apply in RAF to batch all layout changes
        const { isRightEdge, needsRepositioning, startColumn, rowNumber } = getGridPosition(wrapper);
        
        // Calculate bubble delays BEFORE any layout changes (so we measure original positions)
        const posterWall = wrapper.closest('.poster-wall');
        if (posterWall) {
            setBubbleDelays(wrapper, posterWall);
        }
        
        // Batch ALL layout changes in a single requestAnimationFrame to prevent double reflow
        // This ensures grid positioning, has-expanded-card, and is-expanded are applied together
        // CRITICAL: Apply expansion classes IMMEDIATELY (before async data operations) to prevent lag
        requestAnimationFrame(() => {
            // Apply grid positioning (must happen in same frame as expansion)
            if (isRightEdge) {
                wrapper.classList.add('is-right-edge');
                wrapper.classList.remove('is-middle-column');
                wrapper.style.gridRow = String(rowNumber);
            } else if (needsRepositioning && startColumn !== null) {
                wrapper.classList.add('is-middle-column');
                wrapper.classList.remove('is-right-edge');
                wrapper.style.gridColumnStart = String(startColumn);
                wrapper.style.gridRow = String(rowNumber);
            } else {
                wrapper.classList.remove('is-right-edge', 'is-middle-column');
                wrapper.style.removeProperty('grid-row');
                wrapper.style.removeProperty('grid-column-start');
            }
            
            // Ensure expansion content is visible (clear any inline display:none from previous collapse)
            if (expansionContent) {
                expansionContent.style.removeProperty('display');
            }
            
            // Add expansion classes together to batch layout changes
            if (posterWall) {
                posterWall.classList.add('has-expanded-card');
            }
            wrapper.classList.add('is-expanded');
            
            // DON'T call scrollIntoView() - card expands in place
        });
        
        // Update URL hash
        updateUrlHash(posterId);
        
        // Load event data asynchronously AFTER expansion classes are applied
        // This prevents blocking the visual expansion animation
        const cacheKey = posterId;
        
        (async () => {
            try {
                let eventData;
                if (expansionDataCache.has(cacheKey)) {
                    eventData = expansionDataCache.get(cacheKey);
                    populateExpansionContent(expansionContent, eventData);
                } else {
                    eventData = await fetchEventData(posterId);
                    if (eventData) {
                        expansionDataCache.set(cacheKey, eventData);
                        populateExpansionContent(expansionContent, eventData);
                    } else {
                        showErrorState(expansionContent, posterId);
                        return;
                    }
                }
                
                // Check if user can edit and show edit button (async, after expansion)
                if (window.PulseEditor && eventData) {
                    try {
                        // User can edit if they own the poster (checked by API)
                        const editBtn = expansionContent.querySelector('.edit-event-btn');
                        if (editBtn) {
                            const canEdit = await window.PulseEditor.checkCanEdit(posterId);
                            if (canEdit) {
                                editBtn.style.display = 'block';
                                editBtn.onclick = (e) => {
                                    e.stopPropagation();
                                    window.PulseEditor.openForPoster(posterId);
                                };
                            } else {
                                editBtn.style.display = 'none';
                            }
                        }
                    } catch (error) {
                        // EditMode failures are non-critical - log but don't break expansion
                        console.error('Failed to check edit permission (non-critical):', error);
                        const editBtn = expansionContent.querySelector('.edit-event-btn');
                        if (editBtn) {
                            editBtn.style.display = 'none';
                        }
                    }
                }
            } catch (error) {
                console.error('Failed to load event data:', error);
                showErrorState(expansionContent, posterId);
            }
        })();
    }
    
    /**
     * Collapse a poster card.
     *
     * @type cardIdentifier: string
     * @param cardIdentifier: Poster ID to collapse
     */
    function collapseCard(cardIdentifier) {
        const wrapper = document.querySelector(`[data-poster-id="${cardIdentifier}"]`);
        if (!wrapper) return;
        
        const posterId = wrapper.dataset.posterId;
        
        // Mobile: Hide overlay
        if (isMobileDevice()) {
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
        
        // Desktop: Simple collapse - CSS transitions handle animation
        const posterWall = wrapper.closest('.poster-wall');
        if (posterWall) {
            // Trigger collapse animation
            posterWall.classList.add('is-collapsing');
            posterWall.classList.remove('has-expanded-card');
        }
        
        // Remove expanded classes (triggers CSS transition back to 1x1)
        wrapper.classList.remove('is-expanded', 'is-right-edge', 'is-middle-column');
        // Clear grid positioning styles to restore normal flow
        // NOTE: removeProperty requires CSS property name (kebab-case), not JS camelCase
        wrapper.style.removeProperty('grid-row');
        wrapper.style.removeProperty('grid-column-start');
        
        // Hide the expansion content container
        const expansionContent = wrapper.querySelector('.poster-expansion-content') || 
                                wrapper.querySelector('.poster-expansion-container');
        if (expansionContent) {
            expansionContent.style.display = 'none';
        }
        
        // After animation completes, clean up
        setTimeout(() => {
            if (posterWall) {
                posterWall.classList.remove('is-collapsing');
                clearBubbleDelays(posterWall);
            }
        }, 600); // Match animation duration
        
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
    function showErrorState(container, posterId) {
        container.innerHTML = `
            <div class="expanded-content-inner">
                <div class="expanded-error">
                    <div class="expanded-error-message">FAILED TO LOAD EVENT DETAILS</div>
                    <button class="btn btn--secondary expanded-error-retry" data-action="retry" data-card-identifier="${escapeHtmlAttr(posterId)}">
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
     * @param cardIdentifier: Poster ID to retry
     */
    function retryLoad(cardIdentifier) {
        // Clear cache and re-expand
        expansionDataCache.delete(cardIdentifier);
        expandCard(cardIdentifier);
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
            const url = `/api/events/${posterId}`;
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
     * Fetch multiple events in a single batch request.
     * 
     * @type posterIds: string[]
     * @param posterIds: Array of poster IDs to fetch
     * @rtype: Promise<Object>
     * @return: Object mapping poster_id to event data
     */
    async function fetchEventDataBatch(posterIds) {
        if (!posterIds || posterIds.length === 0) {
            return {};
        }
        
        try {
            const response = await fetch('/api/events/batch', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ poster_ids: posterIds })
            });
            
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }
            
            return await response.json();
        } catch (error) {
            return {};
        }
    }
    
    /**
     * Find adjacent poster cards in the grid layout.
     * Returns IDs of cards to the left, right, and below the given card.
     * 
     * @type wrapper: HTMLElement
     * @param wrapper: The poster card wrapper element
     * @type count: number
     * @param count: Maximum number of adjacent cards to return
     * @rtype: Array<string>
     * @return: Array of adjacent poster IDs
     */
    function getAdjacentPosterIds(wrapper, count = 3) {
        const posterWall = wrapper.closest('.poster-wall');
        if (!posterWall) return [];
        
        const allWrappers = Array.from(posterWall.querySelectorAll('.poster-card-wrapper'))
            .filter(w => w.style.display !== 'none' && !w.classList.contains('is-expanded'));
        
        const currentIndex = allWrappers.indexOf(wrapper);
        if (currentIndex === -1) return [];
        
        // Get adjacent indices: right, below-left, below, below-right
        // In a responsive grid, we approximate "below" as +columns
        const wrapperRect = wrapper.getBoundingClientRect();
        const cardWidth = wrapperRect.width;
        const containerWidth = posterWall.getBoundingClientRect().width;
        const columnsEstimate = Math.max(1, Math.floor(containerWidth / cardWidth));
        
        const adjacentIndices = [
            currentIndex + 1,                    // Right
            currentIndex + columnsEstimate - 1,  // Below-left
            currentIndex + columnsEstimate,      // Below
            currentIndex + columnsEstimate + 1,  // Below-right
            currentIndex - 1,                    // Left (in case user moves left)
        ];
        
        const results = [];
        for (const idx of adjacentIndices) {
            if (idx >= 0 && idx < allWrappers.length && idx !== currentIndex) {
                const adjWrapper = allWrappers[idx];
                const posterId = adjWrapper.dataset.posterId;
                
                // Only include if not already cached
                if (posterId && !expansionDataCache.has(posterId)) {
                    results.push(posterId);
                }
            }
            if (results.length >= count) break;
        }
        
        return results;
    }
    
    /**
     * Prefetch event data for a poster card and its adjacent cards.
     * Uses batch API to fetch all in a single request.
     * 
     * @type posterId: string
     * @param posterId: Primary poster ID to prefetch
     * @type wrapper: HTMLElement|null
     * @param wrapper: Optional wrapper element for finding adjacent cards
     * @rtype: Promise<void>
     */
    async function prefetchEventData(posterId, wrapper = null) {
        if (!PREFETCH_CONFIG.enabled) return;
        
        // Skip if primary card already cached
        if (expansionDataCache.has(posterId)) {
            log(`⏭️ Prefetch skipped (already cached): ${posterId}`);
            return;
        }
        
        // If batch is disabled or no wrapper, fall back to single fetch
        if (!PREFETCH_CONFIG.batchEnabled || !wrapper) {
            log(`🔄 Single prefetch: ${posterId}`);
            try {
                const data = await fetchEventData(posterId);
                if (data) {
                    expansionDataCache.set(posterId, data);
                    log(`✅ Prefetched: ${posterId}`);
                }
            } catch (error) {
                log(`⚠️ Prefetch failed: ${posterId}`);
            }
            return;
        }
        
        // Collect IDs for batch fetch: primary + adjacent
        const idsToFetch = [posterId];
        const adjacent = getAdjacentPosterIds(wrapper, PREFETCH_CONFIG.adjacentCount);
        
        for (const adjId of adjacent) {
            if (!idsToFetch.includes(adjId)) {
                idsToFetch.push(adjId);
            }
        }
        
        log(`🔄 Batch prefetch: ${idsToFetch.length} cards (${idsToFetch.join(', ')})`);
        
        try {
            const batchData = await fetchEventDataBatch(idsToFetch);
            
            // Cache all returned events with poster_id keys
            let cachedCount = 0;
            for (const [pid, data] of Object.entries(batchData)) {
                expansionDataCache.set(pid, data);
                cachedCount++;
            }
            
            log(`✅ Batch prefetched and cached: ${cachedCount} events`);
        } catch (error) {
            log(`⚠️ Batch prefetch failed: ${error.message}`);
            
            // Fallback: try to fetch just the primary card
            try {
                const data = await fetchEventData(posterId);
                if (data) {
                    expansionDataCache.set(posterId, data);
                }
            } catch (fallbackError) {
                log(`⚠️ Fallback prefetch also failed`);
            }
        }
    }
    
    /**
     * Set up hover-based prefetching for desktop devices.
     * Uses mouseenter with debounce to avoid excessive fetches.
     */
    function setupHoverPrefetch() {
        if (!hasHover || !PREFETCH_CONFIG.enabled) {
            log('⏭️ Hover prefetch disabled (no hover capability or feature off)');
            return;
        }
        
        const posterWrappers = document.querySelectorAll('.poster-card-wrapper');
        
        posterWrappers.forEach(wrapper => {
            wrapper.addEventListener('mouseenter', function() {
                const posterId = this.dataset.posterId;
                
                if (!posterId) return;
                
                // Clear any pending prefetch from previous hover
                if (hoverPrefetchTimeout) {
                    clearTimeout(hoverPrefetchTimeout);
                }
                
                // Debounce: only prefetch if user hovers for a moment
                hoverPrefetchTimeout = setTimeout(() => {
                    prefetchEventData(posterId, this);
                }, PREFETCH_CONFIG.hoverDelay);
            });
            
            wrapper.addEventListener('mouseleave', function() {
                // Cancel prefetch if user moves away quickly
                if (hoverPrefetchTimeout) {
                    clearTimeout(hoverPrefetchTimeout);
                    hoverPrefetchTimeout = null;
                }
            });
        });
        
        log(`✅ Hover prefetch enabled for ${posterWrappers.length} cards`);
    }
    
    /**
     * Show error state in mobile back face.
     * 
     * @type overlay: HTMLElement
     * @param overlay: Overlay element
     * @type posterId: string
     * @param posterId: Poster ID that failed to load
     */
    function showMobileErrorState(overlay, posterId) {
        overlay.innerHTML = `
            <button class="btn btn--close mobile-overlay-close" aria-label="Close">✕</button>
            <div class="mobile-overlay-content">
                <div class="expanded-error">
                    <div class="expanded-error-message">FAILED TO LOAD EVENT DETAILS</div>
                    <button class="btn btn--secondary expanded-error-retry" data-action="retry" data-card-identifier="${escapeHtmlAttr(posterId)}">
                        RETRY
                    </button>
                </div>
            </div>
        `;
        const closeBtn = overlay.querySelector('.mobile-overlay-close');
        if (closeBtn) {
            closeBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                collapseCard(posterId);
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
        const { event, venue, performers, vision_context, poster_id, poster } = data;
        
        // Check if we have a compiled Pulse Script to render
        if (poster?.compiled_pulse_script && window.PulseRenderer) {
            const pulseScriptHtml = window.PulseRenderer.render(poster.compiled_pulse_script);
            if (pulseScriptHtml) {
                // Build mobile overlay with close button and proper content structure
                let html = '<button class="btn btn--close mobile-overlay-close" aria-label="Close">✕</button>';
                html += '<div class="mobile-overlay-content expanded-content-inner pulse-script-rendered">';
                
                // Share button container (positioned by CSS flex order)
                html += '<div class="expanded-share-container">';
                html += `<button class="btn btn--secondary edit-event-btn" data-poster-id="${escapeHtmlAttr(poster_id)}" style="display: none;">`;
                html += '<span>EDIT</span>';
                html += '</button>';
                html += `<button class="btn btn--secondary expanded-share-btn" data-action="share" data-poster-id="${escapeHtmlAttr(poster_id)}">`;
                html += '<span class="expanded-share-btn-icon">📤</span>';
                html += '<span>SHARE</span>';
                html += '</button>';
                html += '</div>';
                
                // Pulse Script content
                html += pulseScriptHtml;
                
                html += '</div>';
                
                overlay.innerHTML = sanitizeHtmlContent(html);
                
                // Add close button handler
                const closeBtn = overlay.querySelector('.mobile-overlay-close');
                if (closeBtn) {
                    closeBtn.addEventListener('click', (e) => {
                        e.stopPropagation();
                        collapseCard(poster_id);
                    });
                }
                return;
            }
        }
        
        // Fallback: Manual HTML construction (legacy path when no Pulse Script available)
        // Filter out Organization, Venue, and Event entities
        const artists = (performers || []).filter(p => {
            const entityType = (p.entity_type || '').toLowerCase();
            return !entityType.includes('organization') && 
                   !entityType.includes('venue') &&
                   !entityType.includes('event') &&
                   entityType !== 'organization';
        });
        
        let html = '<button class="btn btn--close mobile-overlay-close" aria-label="Close">✕</button>';
        html += '<div class="mobile-overlay-content">';
        
        // Add event title at top
        html += `<h2 class="expanded-event-title" style="font-size: 1.2em; margin-bottom: 0.75em; word-wrap: break-word; overflow-wrap: break-word; max-width: 100%;">${escapeHtml(event.title)}`;
        // Add status badges
        if (event.is_cancelled) {
            html += ` <span class="event-status-badge cancelled">CANCELLED</span>`;
        }
        if (event.is_sold_out) {
            html += ` <span class="event-status-badge sold-out">SOLD OUT</span>`;
        }
        if (event.is_postponed) {
            html += ` <span class="event-status-badge postponed">POSTPONED</span>`;
        }
        html += `</h2>`;
        
        // Event description (full, scrollable)
        if (event.description) {
            html += `<div class="expanded-event-description" style="font-size: 0.85em; margin-bottom: 1em; word-wrap: break-word; overflow-wrap: break-word; max-width: 100%;">${escapeHtml(event.description)}</div>`;
        }
        
        // Event Information Table (condensed)
        html += '<div class="expanded-info-table expanded-info-table--mobile" style="margin-bottom: 1em; width: 100%; max-width: 100%; box-sizing: border-box;">';
        
        // DATE - only render if data exists
        // Show range for more than 2 dates, otherwise show all dates
        let dateValue = '';
        if (event.event_datetimes && event.event_datetimes.length > 2) {
            // More than 2 dates: show range
            const firstDate = new Date(event.event_datetimes[0]);
            const lastDate = new Date(event.event_datetimes[event.event_datetimes.length - 1]);
            dateValue = `${formatDate(firstDate)} - ${formatDate(lastDate)}`;
        } else if (event.event_datetimes && event.event_datetimes.length > 1) {
            // Exactly 2 dates: show both
            dateValue = event.event_datetimes.map(dt => {
                const date = new Date(dt);
                return formatDate(date);
            }).join(', ');
        } else if (event.event_datetime) {
            const date = new Date(event.event_datetime);
            dateValue = formatDate(date);
        } else if (event.schedule && event.schedule.length > 0) {
            dateValue = escapeHtml(event.schedule[0]);
        }
        if (dateValue) {
            html += `<div class="expanded-info-row expanded-info-row--mobile" data-field="date" style="padding: 0.75em 0; width: 100%; max-width: 100%; box-sizing: border-box;"><span class="expanded-info-label" style="font-size: 0.75em;">DATE</span><span class="expanded-info-value" style="font-size: 0.85em; word-wrap: break-word; overflow-wrap: break-word;">${dateValue}</span></div>`;
        }
        
        // TIME - only render if data exists
        let timeValue = '';
        if (event.event_datetime) {
            const date = new Date(event.event_datetime);
            const timeStr = formatTime(date);
            if (timeStr !== '00:00') {
                timeValue = timeStr;
            }
        }
        if (timeValue) {
            html += `<div class="expanded-info-row expanded-info-row--mobile" data-field="time" style="padding: 0.75em 0; width: 100%; max-width: 100%; box-sizing: border-box;"><span class="expanded-info-label" style="font-size: 0.75em;">TIME</span><span class="expanded-info-value" style="font-size: 0.85em; word-wrap: break-word; overflow-wrap: break-word;">${timeValue}</span></div>`;
        }
        
        // PRICE - only render if data exists
        let priceValue = '';
        if (event.pricing) {
            priceValue = formatPricing(event.pricing);
        }
        if (priceValue) {
            html += `<div class="expanded-info-row expanded-info-row--mobile" data-field="price" style="padding: 0.75em 0; width: 100%; max-width: 100%; box-sizing: border-box;"><span class="expanded-info-label" style="font-size: 0.75em;">PRICE</span><span class="expanded-info-value" style="font-size: 0.85em; word-wrap: break-word; overflow-wrap: break-word;">${priceValue}</span></div>`;
        }
        
        // EVENT TYPE - only render if data exists
        // Split comma-separated event types into separate tags
        let eventTypeValue = '';
        if (vision_context && vision_context.event_type) {
            const eventTypes = vision_context.event_type.split(',').map(t => t.trim()).filter(Boolean);
            eventTypeValue = eventTypes.map(eventType => {
                const eventTypeLower = eventType.toLowerCase();
                const eventTypeColor = sanitizeCssColor(window.getEventTypeColor ? window.getEventTypeColor(eventTypeLower) : '#64748b');
                return `<span class="expanded-tag expanded-tag-event-type" style="--tag-color: ${eventTypeColor}; border-color: ${eventTypeColor}; font-size: 0.7em; padding: 0.3em 0.6em;">${escapeHtml(eventType.toUpperCase())}</span>`;
            }).join('');
        }
        if (eventTypeValue) {
            html += `<div class="expanded-info-row expanded-info-row--mobile" data-field="event-type" style="padding: 0.75em 0; width: 100%; max-width: 100%; box-sizing: border-box;"><span class="expanded-info-label" style="font-size: 0.75em;">TYPE</span><span class="expanded-info-value" style="font-size: 0.85em; word-wrap: break-word; overflow-wrap: break-word;">${eventTypeValue}</span></div>`;
        }
        
        // GENRES - only render if data exists
        let genresValue = '';
        if (vision_context && vision_context.genre_hints && vision_context.genre_hints.length > 0) {
            genresValue = vision_context.genre_hints.slice(0, 3).map(g =>
                `<span class="expanded-tag expanded-tag-genre" style="font-size: 0.65em; padding: 0.25em 0.5em; word-wrap: break-word;">${escapeHtml(g)}</span>`
            ).join('');
        }
        if (genresValue) {
            html += `<div class="expanded-info-row expanded-info-row--mobile" data-field="genres" style="padding: 0.75em 0; width: 100%; max-width: 100%; box-sizing: border-box;"><span class="expanded-info-label" style="font-size: 0.75em;">GENRES</span><span class="expanded-info-value" style="font-size: 0.85em; word-wrap: break-word; overflow-wrap: break-word;">${genresValue}</span></div>`;
        }
        
        // TICKETING URL - only render if data exists
        let ticketingValue = '';
        if (event.ticketing_url) {
            ticketingValue = `<a href="${sanitizeUrl(event.ticketing_url)}" target="_blank" style="color: var(--accent-cyan);">${escapeHtml(event.ticketing_url)}</a>`;
        }
        if (ticketingValue) {
            html += `<div class="expanded-info-row expanded-info-row--mobile" data-field="ticketing-url" style="padding: 0.75em 0; width: 100%; max-width: 100%; box-sizing: border-box;"><span class="expanded-info-label" style="font-size: 0.75em;">TICKETING</span><span class="expanded-info-value" style="font-size: 0.85em; word-wrap: break-word; overflow-wrap: break-word;">${ticketingValue}</span></div>`;
        }
        
        // EVENT PAGE URL - only render if data exists
        let eventPageValue = '';
        if (event.event_page_url) {
            eventPageValue = `<div class="expanded-event-page-url-container">
                <a href="${sanitizeUrl(event.event_page_url)}" target="_blank" 
                   class="expanded-event-page-url-marquee"
                   style="display: inline-block; color: var(--accent-cyan); text-decoration: none; white-space: nowrap;">
                    <span class="expanded-event-page-url-content">${escapeHtml(event.event_page_url)}</span>
                </a>
            </div>`;
        }
        if (eventPageValue) {
            html += `<div class="expanded-info-row expanded-info-row--mobile" data-field="event-page-url" style="padding: 0.75em 0; width: 100%; max-width: 100%; box-sizing: border-box;">
                <span class="expanded-info-label" style="font-size: 0.75em;">EVENT PAGE</span>
                <span class="expanded-info-value" style="font-size: 0.85em; overflow: hidden; white-space: nowrap; max-width: 100%; position: relative;">${eventPageValue}</span>
            </div>`;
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
                html += `<div style="margin-bottom: 0.5em; width: 100%; max-width: 100%;"><a href="${sanitizeUrl(mapsUrl)}" target="_blank" class="expanded-venue-address-link" style="font-size: 0.8em; word-wrap: break-word; overflow-wrap: break-word; display: inline-block; max-width: 100%;">${escapeHtml(address)}</a></div>`;
            } else if (event.location) {
                const mapsUrl = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(event.location)}`;
                html += `<div style="margin-bottom: 0.5em; width: 100%; max-width: 100%;"><a href="${sanitizeUrl(mapsUrl)}" target="_blank" class="expanded-venue-address-link" style="font-size: 0.8em; word-wrap: break-word; overflow-wrap: break-word; display: inline-block; max-width: 100%;">${escapeHtml(event.location)}</a></div>`;
            }
            
            if (venue.google_places && venue.google_places.website) {
                html += `<div style="margin-top: 0.5em; width: 100%; max-width: 100%;"><a href="${sanitizeUrl(venue.google_places.website)}" target="_blank" style="color: var(--accent-cyan); font-size: 0.8em; word-break: break-all; word-wrap: break-word; overflow-wrap: break-word; display: inline-block; max-width: 100%;">${escapeHtml(venue.google_places.website)}</a></div>`;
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
                        const instagramUrl = typeof artist.social_media.instagram === 'object' 
                            ? artist.social_media.instagram.url 
                            : artist.social_media.instagram;
                        html += `<a href="${sanitizeUrl(instagramUrl)}" target="_blank" 
                                    class="expanded-social-link" style="font-size: 0.65em; padding: 0.25em 0.5em;">
                                    📷 IG
                                 </a>`;
                    }
                    
                    if (artist.social_media.facebook) {
                        const fbUrl = typeof artist.social_media.facebook === 'object' 
                            ? artist.social_media.facebook.url 
                            : artist.social_media.facebook;
                        html += `<a href="${sanitizeUrl(fbUrl)}" target="_blank" 
                                    class="expanded-social-link" style="font-size: 0.65em; padding: 0.25em 0.5em;">
                                    📘 FB
                                 </a>`;
                    }
                    
                    if (artist.social_media.website) {
                        const websiteUrl = typeof artist.social_media.website === 'object' 
                            ? artist.social_media.website.url 
                            : artist.social_media.website;
                        html += `<a href="${sanitizeUrl(websiteUrl)}" target="_blank" 
                                    class="expanded-social-link" style="font-size: 0.65em; padding: 0.25em 0.5em;">
                                    🌐 WEB
                                 </a>`;
                    }
                    
                    html += '</div>';
                }
                
                // Event role (event-specific)
                if (artist.event_role) {
                    html += `<div class="expanded-artist-event-role" style="font-size: 0.7em; color: var(--accent-color); margin-bottom: 0.5em; font-weight: 500;">${escapeHtml(artist.event_role.toUpperCase())}</div>`;
                }
                
                // Full description (scrollable)
                if (artist.description) {
                    html += `<div class="expanded-artist-description" style="font-size: 0.75em; color: var(--fg-secondary); word-wrap: break-word; margin-bottom: 0.75em;">${escapeHtml(artist.description)}</div>`;
                }
                
                // Spotify embed player - use same validation as desktop
                if (artist.spotify && artist.spotify.url && isSpotifyProfileValid(artist.spotify)) {
                    const embedUrl = getSpotifyEmbedUrl(artist.spotify.url);
                    if (embedUrl) {
                        html += '<div class="expanded-spotify-embed" style="margin-top: 0.75em; width: 100%; max-width: 100%; box-sizing: border-box;">';
                        html += `<iframe src="${escapeHtml(embedUrl)}" width="100%" height="152" frameBorder="0" allowfullscreen="" allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture" loading="lazy" style="border-radius: 12px; border: none; max-width: 100%; box-sizing: border-box;"></iframe>`;
                        html += '</div>';
                    } else {
                        // Fallback to link if embed URL can't be generated
                        const spotifyUrl = artist.social_media?.spotify || artist.spotify.url;
                        html += `<div style="margin-top: 0.75em; width: 100%; max-width: 100%;"><a href="${sanitizeUrl(spotifyUrl)}" target="_blank" class="expanded-social-link" style="font-size: 0.65em; padding: 0.25em 0.5em; display: inline-block; word-wrap: break-word;">SPOTIFY</a></div>`;
                    }
                } else if (artist.spotify && artist.spotify.url) {
                    // Profile exists but doesn't meet validation - still show embed if URL is valid
                    // Spotify embed player works with just a URL, even without tracks/albums data
                    const embedUrl = getSpotifyEmbedUrl(artist.spotify.url);
                    if (embedUrl) {
                        html += '<div class="expanded-spotify-embed" style="margin-top: 0.75em; width: 100%; max-width: 100%; box-sizing: border-box;">';
                        html += `<iframe src="${escapeHtml(embedUrl)}" width="100%" height="152" frameBorder="0" allowfullscreen="" allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture" loading="lazy" style="border-radius: 12px; border: none; max-width: 100%; box-sizing: border-box;"></iframe>`;
                        html += '</div>';
                    } else {
                        // Fallback to link if embed URL can't be generated
                        html += `<div style="margin-top: 0.75em; width: 100%; max-width: 100%;"><a href="${sanitizeUrl(artist.spotify.url)}" target="_blank" class="expanded-social-link" style="font-size: 0.65em; padding: 0.25em 0.5em; display: inline-block; word-wrap: break-word;">SPOTIFY</a></div>`;
                    }
                } else if (artist.social_media && artist.social_media.spotify) {
                    // Fallback: use social_media.spotify if available (no embed, just link)
                    html += `<div style="margin-top: 0.75em; width: 100%; max-width: 100%;"><a href="${sanitizeUrl(artist.social_media.spotify)}" target="_blank" class="expanded-social-link" style="font-size: 0.65em; padding: 0.25em 0.5em; display: inline-block; word-wrap: break-word;">SPOTIFY</a></div>`;
                }
                
                html += '</div>';
            });
            
            if (artists.length > 3) {
                html += `<div style="text-align: center; color: var(--fg-tertiary); font-size: 0.75em; margin-top: 0.5em;">+ ${artists.length - 3} more artist${artists.length - 3 > 1 ? 's' : ''}</div>`;
            }
            
            html += '</div>';
            html += '</div>';
        }
        
        // Share button container - add edit button here
        html += '<div class="expanded-share-container">';
        
        // Add edit button (will be shown if user owns poster)
        html += `<button class="btn btn--secondary edit-event-btn" data-poster-id="${escapeHtmlAttr(poster_id)}" style="display: none;">`;
        html += '<span>EDIT</span>';
        html += '</button>';
        
        html += `<button class="btn btn--primary expanded-share-btn" data-action="share" data-poster-id="${escapeHtmlAttr(poster_id)}">`;
        html += '<span class="expanded-share-btn-icon">📤</span>';
        html += '<span>SHARE</span>';
        html += '</button>';
        html += '</div>';
        
        html += '</div>'; // End mobile-overlay-content
        
        // Sanitize HTML with DOMPurify for XSS protection
        overlay.innerHTML = sanitizeHtmlContent(html);
        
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
        const { event, venue, performers, vision_context, poster_url: _poster_url, poster } = data;
        
        // Check if we have a compiled Pulse Script to render
        if (poster?.compiled_pulse_script && window.PulseRenderer) {
            const pulseScriptHtml = window.PulseRenderer.render(poster.compiled_pulse_script);
            if (pulseScriptHtml) {
                // Build the complete expanded content with proper structure
                // All elements must be direct children for CSS flex ordering to work:
                // - .expanded-tag-header (order: -3) - Tags first
                // - .expanded-event-title (order: -2) - Title second
                // - .expanded-share-container (order: -1) - Share button third
                // - everything else (order: 0) - Content below
                let html = '<div class="expanded-content-inner pulse-script-rendered">';
                
                // Share button container (will be positioned by CSS flex order)
                html += '<div class="expanded-share-container">';
                html += `<button class="btn btn--secondary edit-event-btn" data-poster-id="${escapeHtmlAttr(data.poster_id)}" style="display: none;">`;
                html += '<span>EDIT</span>';
                html += '</button>';
                html += `<button class="btn btn--secondary expanded-share-btn" data-action="share" data-poster-id="${escapeHtmlAttr(data.poster_id)}">`;
                html += '<span class="expanded-share-btn-icon">📤</span>';
                html += '<span>SHARE</span>';
                html += '</button>';
                html += '</div>';
                
                // Pulse Script content (tags, title, description, entities)
                html += pulseScriptHtml;
                
                html += '</div>';
                
                const sanitizedHtml = sanitizeHtmlContent(html);
                if (sanitizedHtml && sanitizedHtml.trim().length > 0) {
                    container.innerHTML = sanitizedHtml;
                }
                return;
            }
        }
        
        // Fallback: Manual HTML construction (legacy path when no Pulse Script available)
        // Filter out Organization, Venue, and Event entities
        const artists = (performers || []).filter(p => {
            const entityType = (p.entity_type || '').toLowerCase();
            return !entityType.includes('organization') && 
                   !entityType.includes('venue') &&
                   !entityType.includes('event') &&
                   entityType !== 'organization';
        });
        
        let html = '<div class="expanded-content-inner">';
        
        // No close button - user clicks poster image to collapse
        
        // Add event title at top of expanded panel
        html += `<h2 class="expanded-event-title">${escapeHtml(event.title)}`;
        // Add status badges
        if (event.is_cancelled) {
            html += ` <span class="event-status-badge cancelled">CANCELLED</span>`;
        }
        if (event.is_sold_out) {
            html += ` <span class="event-status-badge sold-out">SOLD OUT</span>`;
        }
        if (event.is_postponed) {
            html += ` <span class="event-status-badge postponed">POSTPONED</span>`;
        }
        html += `</h2>`;
        
        // Event description (full width at top)
        if (event.description) {
            html += `<div class="expanded-event-description">${escapeHtml(event.description)}</div>`;
        }

        // Event Information Table
        html += '<div class="expanded-info-table">';
        html += '<span class="expanded-section-header">[ EVENT INFORMATION ]</span>';
        
        // DATE - only render if data exists
        // Show range for more than 2 dates, otherwise show all dates
        let dateValue = '';
        if (event.event_datetimes && event.event_datetimes.length > 2) {
            // More than 2 dates: show range
            const firstDate = new Date(event.event_datetimes[0]);
            const lastDate = new Date(event.event_datetimes[event.event_datetimes.length - 1]);
            dateValue = `${formatDate(firstDate)} - ${formatDate(lastDate)}`;
        } else if (event.event_datetimes && event.event_datetimes.length > 1) {
            // Exactly 2 dates: show both
            dateValue = event.event_datetimes.map(dt => {
                const date = new Date(dt);
                return formatDate(date);
            }).join(', ');
        } else if (event.event_datetime) {
            const date = new Date(event.event_datetime);
            dateValue = formatDate(date);
        } else if (event.schedule && event.schedule.length > 0) {
            dateValue = escapeHtml(event.schedule[0]);
        }
        if (dateValue) {
            html += `<div class="expanded-info-row" data-field="date"><span class="expanded-info-label">DATE</span><span class="expanded-info-value">${dateValue}</span></div>`;
        }
        
        // TIME - only render if data exists
        let timeValue = '';
        if (event.event_datetime) {
            const date = new Date(event.event_datetime);
            const timeStr = formatTime(date);
            if (timeStr !== '00:00') {
                timeValue = timeStr;
            }
        }
        if (timeValue) {
            html += `<div class="expanded-info-row" data-field="time"><span class="expanded-info-label">TIME</span><span class="expanded-info-value">${timeValue}</span></div>`;
        }
        
        // PRICE - only render if data exists
        let priceValue = '';
        if (event.pricing) {
            priceValue = formatPricing(event.pricing);
        }
        if (priceValue) {
            html += `<div class="expanded-info-row" data-field="price"><span class="expanded-info-label">PRICE</span><span class="expanded-info-value">${priceValue}</span></div>`;
        }
        
        // EVENT TYPE - only render if data exists
        // Split comma-separated event types into separate tags
        let eventTypeValue = '';
        if (vision_context && vision_context.event_type) {
            const eventTypes = vision_context.event_type.split(',').map(t => t.trim()).filter(Boolean);
            eventTypeValue = eventTypes.map(eventType => {
                const eventTypeLower = eventType.toLowerCase();
                const eventTypeColor = sanitizeCssColor(window.getEventTypeColor ? window.getEventTypeColor(eventTypeLower) : '#64748b');
                return `<span class="expanded-tag expanded-tag-event-type" style="--tag-color: ${eventTypeColor}; border-color: ${eventTypeColor};">${escapeHtml(eventType.toUpperCase())}</span>`;
            }).join('');
        }
        if (eventTypeValue) {
            html += `<div class="expanded-info-row" data-field="event-type"><span class="expanded-info-label">EVENT TYPE</span><span class="expanded-info-value">${eventTypeValue}</span></div>`;
        }
        
        // GENRES - only render if data exists
        let genresValue = '';
        if (vision_context && vision_context.genre_hints && vision_context.genre_hints.length > 0) {
            genresValue = vision_context.genre_hints.map(g => 
                `<span class="expanded-tag expanded-tag-genre">${escapeHtml(g)}</span>`
            ).join('');
        }
        if (genresValue) {
            html += `<div class="expanded-info-row" data-field="genres"><span class="expanded-info-label">GENRES</span><span class="expanded-info-value">${genresValue}</span></div>`;
        }
        
        // ART STYLES - only render if data exists
        let artStylesValue = '';
        if (vision_context && vision_context.art_style_tags && vision_context.art_style_tags.length > 0) {
            artStylesValue = vision_context.art_style_tags.map(s => 
                `<span class="expanded-tag expanded-tag-art-style">${escapeHtml(s)}</span>`
            ).join('');
        }
        if (artStylesValue) {
            html += `<div class="expanded-info-row" data-field="art-styles"><span class="expanded-info-label">ART STYLES</span><span class="expanded-info-value">${artStylesValue}</span></div>`;
        }
        
        // TICKETING URL - only render if data exists
        let ticketingValue = '';
        if (event.ticketing_url) {
            ticketingValue = `<a href="${sanitizeUrl(event.ticketing_url)}" target="_blank" style="color: var(--accent-cyan);">${escapeHtml(event.ticketing_url)}</a>`;
        }
        if (ticketingValue) {
            html += `<div class="expanded-info-row" data-field="ticketing-url"><span class="expanded-info-label">TICKETING</span><span class="expanded-info-value">${ticketingValue}</span></div>`;
        }
        
        // EVENT PAGE URL - only render if data exists
        let eventPageValue = '';
        if (event.event_page_url) {
            eventPageValue = `<div class="expanded-event-page-url-container">
                <a href="${sanitizeUrl(event.event_page_url)}" target="_blank" 
                   class="expanded-event-page-url-marquee"
                   style="display: inline-block; color: var(--accent-cyan); text-decoration: none; white-space: nowrap;">
                    <span class="expanded-event-page-url-content">${escapeHtml(event.event_page_url)}</span>
                </a>
            </div>`;
        }
        if (eventPageValue) {
            html += `<div class="expanded-info-row" data-field="event-page-url"><span class="expanded-info-label">EVENT PAGE</span><span class="expanded-info-value" style="overflow: hidden; white-space: nowrap; max-width: 100%; position: relative;">${eventPageValue}</span></div>`;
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
                    html += `<div class="expanded-venue-info-item"><a href="${sanitizeUrl(mapsUrl)}" target="_blank" class="expanded-venue-address-link">${escapeHtml(address)}</a></div>`;
                } else {
                    html += `<div class="expanded-venue-info-item">${escapeHtml(address)}</div>`;
                }
            } else if (event.location) {
                if (mapsUrl) {
                    html += `<div class="expanded-venue-info-item"><a href="${sanitizeUrl(mapsUrl)}" target="_blank" class="expanded-venue-address-link">${escapeHtml(event.location)}</a></div>`;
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
                const websiteSanitized = sanitizeUrl(website);
                const websiteDisplay = escapeHtml(website);
                // Always create a container that can detect overflow - we'll check after DOM insertion
                html += `<div class="expanded-venue-info-item expanded-venue-url-container"><a href="${websiteSanitized}" target="_blank" style="color: var(--accent-cyan);" class="expanded-venue-url-link">${websiteDisplay}</a></div>`;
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
                        const instagramUrl = typeof artist.social_media.instagram === 'object' 
                            ? artist.social_media.instagram.url 
                            : artist.social_media.instagram;
                        html += `<a href="${sanitizeUrl(instagramUrl)}" target="_blank" class="expanded-social-link">📷 INSTAGRAM</a>`;
                    }
                    if (artist.social_media.facebook) {
                        const fbUrl = typeof artist.social_media.facebook === 'object' 
                            ? artist.social_media.facebook.url 
                            : artist.social_media.facebook;
                        html += `<a href="${sanitizeUrl(fbUrl)}" target="_blank" class="expanded-social-link">📘 FACEBOOK</a>`;
                    }
                    if (artist.social_media.website) {
                        const websiteUrl = typeof artist.social_media.website === 'object' 
                            ? artist.social_media.website.url 
                            : artist.social_media.website;
                        html += `<a href="${sanitizeUrl(websiteUrl)}" target="_blank" class="expanded-social-link">🌐 WEBSITE</a>`;
                    }
                    if (artist.social_media.twitter) {
                        html += `<a href="${sanitizeUrl(artist.social_media.twitter)}" target="_blank" class="expanded-social-link">TWITTER</a>`;
                    }
                    html += '</div>';
                }
                
                // Collect genres for inline display within description
                const artistGenres = [];
                if (artist.spotify && artist.spotify.genres && Array.isArray(artist.spotify.genres)) {
                    artistGenres.push(...artist.spotify.genres);
                }
                
                // Event role (event-specific)
                if (artist.event_role) {
                    html += `<div style="font-size: 0.7em; color: var(--accent-color); margin-bottom: 0.4em; font-weight: 500;">${escapeHtml(artist.event_role.toUpperCase())}</div>`;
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
                        html += `<a href="${sanitizeUrl(url)}" target="_blank" class="expanded-news-link">📰 ${escapeHtml(title)}</a>`;
                    });
                    html += '</div>';
                    html += '</div>';
                }
                
                // Spotify embed player - only if profile has meaningful content
                if (artist.spotify && artist.spotify.url && isSpotifyProfileValid(artist.spotify)) {
                    const embedUrl = getSpotifyEmbedUrl(artist.spotify.url);
                    if (embedUrl) {
                        html += '<div class="expanded-spotify-embed">';
                        // embedUrl is validated by getSpotifyEmbedUrl() which only returns open.spotify.com URLs
                        html += `<iframe src="${escapeHtml(embedUrl)}" width="100%" height="352" frameBorder="0" allowfullscreen="" allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture" loading="lazy" style="border-radius: 12px;"></iframe>`;
                        html += '</div>';
                    } else {
                        // Fallback to link if embed URL can't be generated
                        html += `<a href="${sanitizeUrl(artist.spotify.url)}" target="_blank" class="expanded-artist-spotify-link">[SPOTIFY] [ LISTEN ON SPOTIFY ]</a>`;
                    }
                } else if (artist.spotify && artist.spotify.url) {
                    // Profile exists but doesn't meet validation - still show embed if URL is valid
                    // Spotify embed player works with just a URL, even without tracks/albums data
                    const embedUrl = getSpotifyEmbedUrl(artist.spotify.url);
                    if (embedUrl) {
                        html += '<div class="expanded-spotify-embed">';
                        html += `<iframe src="${escapeHtml(embedUrl)}" width="100%" height="352" frameBorder="0" allowfullscreen="" allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture" loading="lazy" style="border-radius: 12px;"></iframe>`;
                        html += '</div>';
                    } else {
                        // Fallback to link if embed URL can't be generated
                        html += `<a href="${sanitizeUrl(artist.spotify.url)}" target="_blank" class="expanded-artist-spotify-link">[SPOTIFY] [ LISTEN ON SPOTIFY ]</a>`;
                    }
                }
                
                html += '</div>'; // End artist item
            });
            
            html += '</div>'; // End artists list
            html += '</div>'; // End artists section
        }
        
        // Share button container - add edit button here
        html += '<div class="expanded-share-container">';
        
        // Add edit button (will be shown if user owns poster)
        html += `<button class="btn btn--secondary edit-event-btn" data-poster-id="${escapeHtmlAttr(data.poster_id)}" style="display: none;">`;
        html += '<span>EDIT</span>';
        html += '</button>';
        
        html += `<button class="btn btn--primary expanded-share-btn" data-action="share" data-poster-id="${escapeHtmlAttr(data.poster_id)}">`;
        html += '<span class="expanded-share-btn-icon">📤</span>';
        html += '<span>SHARE</span>';
        html += '</button>';
        html += '</div>';
        
        html += '</div>'; // End expanded-content-inner
        
        // Sanitize HTML with DOMPurify for XSS protection
        const sanitizedHtml = sanitizeHtmlContent(html);
        // Only replace if we have valid content (prevent clearing if HTML is empty or invalid)
        if (sanitizedHtml && sanitizedHtml.trim().length > 0) {
            container.innerHTML = sanitizedHtml;
        }
        
        // No close button - user clicks poster image to collapse (highlight shows it's clickable)
        
        // Check for URL overflow and apply marquee if needed
        requestAnimationFrame(() => {
            // Venue URL marquee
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
            
            // Event Page URL marquee (slow scrolling)
            const eventPageContainers = container.querySelectorAll('.expanded-event-page-url-container');
            eventPageContainers.forEach(containerEl => {
                const link = containerEl.querySelector('.expanded-event-page-url-marquee');
                const content = containerEl.querySelector('.expanded-event-page-url-content');
                if (link && content) {
                    // Get computed styles
                    const linkStyles = window.getComputedStyle(link);
                    const _containerStyles = window.getComputedStyle(containerEl);
                    const valueContainer = containerEl.closest('.expanded-info-value');
                    
                    // Create a temporary span to measure the actual width needed
                    const tempSpan = document.createElement('span');
                    tempSpan.style.position = 'absolute';
                    tempSpan.style.visibility = 'hidden';
                    tempSpan.style.whiteSpace = 'nowrap';
                    tempSpan.style.fontSize = linkStyles.fontSize;
                    tempSpan.style.fontFamily = linkStyles.fontFamily;
                    tempSpan.style.fontWeight = linkStyles.fontWeight;
                    tempSpan.textContent = content.textContent;
                    document.body.appendChild(tempSpan);
                    
                    const contentWidth = tempSpan.offsetWidth;
                    const availableWidth = valueContainer ? valueContainer.offsetWidth - 100 : containerEl.offsetWidth; // Subtract label width
                    document.body.removeChild(tempSpan);
                    
                    // If URL overflows, apply marquee animation
                    if (contentWidth > availableWidth + 10) {
                        containerEl.classList.add('expanded-event-page-url-marquee-active');
                        // Calculate translate distance for smooth scrolling
                        const translateX = -(contentWidth - availableWidth);
                        containerEl.style.setProperty('--marquee-translate-x', `${translateX}px`);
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
    function _formatEntityType(entityType) {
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
     * Escape text for use in HTML attributes.
     * More comprehensive than escapeHtml() for attribute contexts.
     * 
     * @type text: string
     * @param text: Text to escape
     * @rtype: string
     * @return: Escaped string safe for HTML attributes
     */
    function escapeHtmlAttr(text) {
        if (text == null) return '';
        return String(text)
            .replace(/&/g, '&amp;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#x27;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;');
    }
    
    /**
     * Sanitize URL to prevent javascript:, data:, and other dangerous schemes.
     * Only allows http, https, and mailto schemes.
     * 
     * @type url: string
     * @param url: URL to sanitize
     * @rtype: string
     * @return: Sanitized URL or '#' if dangerous
     */
    function sanitizeUrl(url) {
        if (!url || typeof url !== 'string') return '#';
        const trimmed = url.trim().toLowerCase();
        // Only allow http, https, and mailto schemes
        if (trimmed.startsWith('http://') || 
            trimmed.startsWith('https://') || 
            trimmed.startsWith('mailto:')) {
            return escapeHtml(url);
        }
        // Block javascript:, data:, vbscript:, and other dangerous schemes
        warn('Blocked potentially dangerous URL:', url);
        return '#';
    }
    
    /**
     * Sanitize CSS color value to prevent CSS injection.
     * Only allows hex colors and named CSS colors.
     * 
     * @type color: string
     * @param color: Color value to sanitize
     * @rtype: string
     * @return: Sanitized color or fallback gray
     */
    function sanitizeCssColor(color) {
        if (!color || typeof color !== 'string') return '#64748b';
        const trimmed = color.trim();
        // Allow hex colors (#RGB, #RRGGBB, #RRGGBBAA)
        if (/^#[0-9A-Fa-f]{3,8}$/.test(trimmed)) return trimmed;
        // Allow named CSS colors (letters only, no special chars)
        if (/^[a-zA-Z]+$/.test(trimmed)) return trimmed;
        // Reject anything else (could contain CSS injection)
        warn('Blocked potentially dangerous CSS color:', color);
        return '#64748b'; // Fallback gray
    }
    
    /**
     * Sanitize HTML content using DOMPurify if available.
     * Falls back to returning the HTML as-is if DOMPurify is not loaded.
     * 
     * This provides defense-in-depth against XSS when setting innerHTML.
     * The HTML should already be escaped at construction time, but this
     * adds an extra layer of protection.
     * 
     * @type html: string
     * @param html: HTML string to sanitize
     * @rtype: string
     * @return: Sanitized HTML safe for innerHTML
     */
    function sanitizeHtmlContent(html) {
        if (typeof DOMPurify !== 'undefined') {
            return DOMPurify.sanitize(html, {
                ALLOWED_TAGS: ['div', 'span', 'h2', 'h3', 'a', 'button', 'iframe', 'img', 'p', 'br'],
                ALLOWED_ATTR: ['class', 'style', 'href', 'target', 'src', 'data-action', 'data-poster-id', 
                               'data-card-identifier', 'width', 'height', 'frameborder', 'allowfullscreen', 
                               'allow', 'loading', 'alt', 'aria-label', 'title'],
                ALLOWED_URI_REGEXP: /^(?:https?|mailto):/i,
                ADD_ATTR: ['target'] // Allow target="_blank" for links
            });
        }
        // Fallback: return as-is (should still be safe due to escaping)
        return html;
    }
    
    /**
     * Check if Spotify profile has meaningful content.
     * 
     * A profile is considered valid if it has:
     * - At least one top track, OR
     * - At least one album, OR
     * - At least 10 followers AND popularity >= 5
     * 
     * @type spotifyData: Object
     * @param spotifyData: Spotify artist data object
     * @rtype: boolean
     * @return: True if profile has meaningful content
     */
    function isSpotifyProfileValid(spotifyData) {
        if (!spotifyData || !spotifyData.url) {
            return false;
        }
        
        // Check for tracks - handle nested format {tracks: [...]} from Spotify API
        let topTracks = spotifyData.top_tracks || [];
        if (topTracks && typeof topTracks === 'object' && !Array.isArray(topTracks) && 'tracks' in topTracks) {
            topTracks = topTracks.tracks || [];
        }
        const hasTracks = Array.isArray(topTracks) && topTracks.length > 0;
        
        // Check for albums - handle nested format {items: [...]} from Spotify API
        let albums = spotifyData.albums || [];
        if (albums && typeof albums === 'object' && !Array.isArray(albums) && 'items' in albums) {
            albums = albums.items || [];
        }
        const hasAlbums = Array.isArray(albums) && albums.length > 0;
        
        // Check for sufficient followers and popularity
        // Handle case where followers is a dict object {total: N} (Spotify API format)
        let followers = spotifyData.followers || 0;
        if (typeof followers === 'object' && followers !== null && 'total' in followers) {
            followers = followers.total || 0;
        }
        const popularity = spotifyData.popularity || 0;
        const hasSufficientFollowers = followers >= 10 && popularity >= 5;
        
        // Valid if has tracks OR albums OR sufficient followers
        return hasTracks || hasAlbums || hasSufficientFollowers;
    }
    
    function getSpotifyEmbedUrl(spotifyUrl) {
        if (!spotifyUrl || typeof spotifyUrl !== 'string') return null;
        
        // Spotify URLs can be:
        // - https://open.spotify.com/artist/{id}
        // - https://open.spotify.com/track/{id}
        // - https://open.spotify.com/album/{id}
        // - https://open.spotify.com/playlist/{id}
        // - https://open.spotify.com/embed/artist/{id} (already embed format)
        // - spotify:artist:{id} (URI format)
        
        // Handle URI format (spotify:artist:4Z8W4fKeB5YxbusRsdQVPb)
        if (spotifyUrl.startsWith('spotify:')) {
            const parts = spotifyUrl.split(':');
            if (parts.length >= 3) {
                const type = parts[1]; // artist, track, album, playlist
                const id = parts[2].split('?')[0]; // Remove query params
                return `https://open.spotify.com/embed/${type}/${id}`;
            }
            return null;
        }
        
        // Handle embed URL format (already embed) - just clean query params
        const embedMatch = spotifyUrl.match(/open\.spotify\.com\/embed\/(artist|track|album|playlist)\/([a-zA-Z0-9]+)/);
        if (embedMatch) {
            const type = embedMatch[1];
            const id = embedMatch[2];
            return `https://open.spotify.com/embed/${type}/${id}`;
        }
        
        // Handle regular web URL format - convert to embed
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
        let wrapper = document.querySelector(`[data-slug="${hash}"]`);
        let posterId = null;
        
        if (wrapper) {
            posterId = wrapper.dataset.posterId;
        } else {
            // Fallback to legacy UUID format (#poster=UUID)
            const match = hash.match(/^poster=(.+)$/);
            if (match) {
                posterId = match[1];
                wrapper = document.querySelector(`[data-poster-id="${posterId}"]`);
            }
        }
        
        if (wrapper && posterId) {
            // Only expand if not already expanded (avoid re-triggering)
            if (currentlyExpandedId !== posterId) {
                // First scroll to the poster position (instant, no animation)
                wrapper.scrollIntoView({ behavior: 'instant', block: 'center' });
                
                // Then expand after a brief delay to ensure scroll completes
                setTimeout(async () => {
                    // Check if we have early fetch data for this poster
                    if (earlyHashPosterId === posterId && earlyHashFetchPromise) {
                        const earlyData = await earlyHashFetchPromise;
                        if (earlyData) {
                            expansionDataCache.set(posterId, earlyData);
                            log(`✅ Used early hash fetch data for: ${posterId}`);
                        }
                        // Clear early fetch state (one-time use)
                        earlyHashFetchPromise = null;
                        earlyHashPosterId = null;
                    }
                    expandCard(posterId);
                }, 100);
            }
        }
        // If hash doesn't match anything, leave current state as-is (don't collapse)
    }
    
    /**
     * Refresh card data after edit.
     * 
     * @type posterId: string
     * @param posterId: Poster ID to refresh
     */
    async function refreshCard(posterId) {
        // Clear cache for this poster
        // Clear cache for this poster
        expansionDataCache.delete(posterId);
        
        // If card is currently expanded, reload it
        const wrapper = document.querySelector(`[data-poster-id="${posterId}"]`);
        if (wrapper && currentlyExpandedId === posterId) {
            // Check if mobile overlay is active
            const mobileOverlay = document.querySelector('.mobile-overlay.is-visible');
            if (mobileOverlay) {
                // Mobile view - refresh overlay content
                const eventData = await fetchEventData(posterId);
                if (eventData) {
                    expansionDataCache.set(posterId, eventData);
                    populateMobileBackContent(mobileOverlay, eventData);
                    
                    // Re-check edit permission
                    if (window.PulseEditor) {
                        try {
                            // User can edit if they own the poster (checked by API)
                            const editBtn = mobileOverlay.querySelector('.edit-event-btn');
                            if (editBtn) {
                                const canEdit = await window.PulseEditor.checkCanEdit(posterId);
                            if (canEdit) {
                                    editBtn.style.display = 'block';
                                    editBtn.onclick = (e) => {
                                        e.stopPropagation();
                                        window.PulseEditor.openForPoster(posterId);
                                    };
                                } else {
                                    editBtn.style.display = 'none';
                                }
                            }
                        } catch (error) {
                            // EditMode failures are non-critical - log but don't break refresh
                            console.error('Failed to check edit permission (non-critical):', error);
                            const editBtn = mobileOverlay.querySelector('.edit-event-btn');
                            if (editBtn) {
                                editBtn.style.display = 'none';
                            }
                        }
                    }
                }
            } else {
                // Desktop view - refresh expansion content
                const expansionContent = wrapper.querySelector('.poster-expansion-content') || 
                                       wrapper.querySelector('.poster-expansion-container');
                if (expansionContent) {
                    // Re-fetch and populate
                    const eventData = await fetchEventData(posterId);
                    if (eventData) {
                        expansionDataCache.set(posterId, eventData);
                        populateExpansionContent(expansionContent, eventData);
                        
                        // Re-check edit permission
                        if (window.PulseEditor) {
                            try {
                                // User can edit if they own the poster (checked by API)
                                const editBtn = expansionContent.querySelector('.edit-event-btn');
                                if (editBtn) {
                                    const canEdit = await window.PulseEditor.checkCanEdit(posterId);
                            if (canEdit) {
                                        editBtn.style.display = 'block';
                                        editBtn.onclick = (e) => {
                                            e.stopPropagation();
                                            window.PulseEditor.openForPoster(posterId);
                                        };
                                    } else {
                                        editBtn.style.display = 'none';
                                    }
                                }
                            } catch (error) {
                                // EditMode failures are non-critical - log but don't break refresh
                                console.error('Failed to check edit permission (non-critical):', error);
                                const editBtn = expansionContent.querySelector('.edit-event-btn');
                                if (editBtn) {
                                    editBtn.style.display = 'none';
                                }
                            }
                        }
                    }
                }
            }
        }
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
        handleViewDetailsClick,
        refreshCard,
        prefetchEventData  // Add for external use if needed
    };
    
    // Also expose as EventExpander for consistency
    window.EventExpander = window.eventExpander;
    
    // Initialize on DOM ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();

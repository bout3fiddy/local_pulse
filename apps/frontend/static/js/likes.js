/**
 * Event Likes System
 * 
 * Handles like/unlike functionality for events using the Auth abstraction layer.
 * Persists likes to backend and updates UI state.
 */

(function() {
    'use strict';
    
    // Track liked posters for current user
    let userLikes = new Set();
    let likeCounts = {};
    let isInitialized = false;
    let clickHandlersSetup = false;
    
    /**
     * Initialize the likes system.
     * Called after Auth is initialized.
     */
    async function initLikes() {
        if (isInitialized) return;
        
        // Wait for Auth to be ready
        if (!window.Auth || !window.Auth.isAuthenticated()) {
            // Not authenticated - click handlers already setup at module load
            return;
        }
        
        // Load user's liked events
        await loadUserLikes();
        
        // Click handlers already setup at module load - no need to setup again
        
        isInitialized = true;
        console.log('[Likes] System initialized');
    }
    
    /**
     * Load current user's liked events from backend.
     */
    async function loadUserLikes() {
        if (!window.Auth || !window.Auth.isAuthenticated()) return;
        
        try {
            const response = await window.Auth.authFetch('/api/users/me');
            if (response.ok) {
                const data = await response.json();
                userLikes = new Set(data.likes.map(like => like.poster_id));
                
                // Update UI for liked events
                updateAllLikeButtons();
                console.log(`[Likes] Loaded ${userLikes.size} liked events`);
            }
        } catch (error) {
            console.error('[Likes] Failed to load user likes:', error);
        }
    }
    
    /**
     * Setup click handlers for all like buttons (both inline and overlay).
     * Only sets up handlers once to prevent duplicate event listeners.
     */
    function setupClickHandlers() {
        // Prevent duplicate handler registration
        if (clickHandlersSetup) {
            return;
        }
        
        // Use event delegation on the document
        // Must use capture: true to run BEFORE event-expander.js which also uses document delegation
        document.addEventListener('click', async function(e) {
            // Handle both .like-button and .like-button-overlay
            const likeButton = e.target.closest('.like-button, .like-button-overlay');
            if (!likeButton) return;
            
            console.log('[Likes] Heart button clicked');
            e.preventDefault();
            e.stopImmediatePropagation(); // Stop other document handlers (event-expander.js)
            
            const posterId = likeButton.dataset.posterId;
            if (!posterId) return;
            
            // Check if user is authenticated
            if (!window.Auth || !window.Auth.isAuthenticated()) {
                // Prompt to sign in
                showAuthPrompt();
                return;
            }
            
            await toggleLike(posterId, likeButton);
        }, true);  // capture: true to run before event-expander.js
        
        clickHandlersSetup = true;
    }
    
    /**
     * Show prompt to sign in - opens multi-provider login modal.
     */
    function showAuthPrompt() {
        // Show the login modal (multi-provider selector)
        if (window.LoginModal && window.LoginModal.show) {
            window.LoginModal.show();
        } else {
            // Fallback: direct Google sign-in if modal not loaded
            if (window.Auth && window.Auth.signInWithGoogle) {
                window.Auth.signInWithGoogle().catch(error => {
                    console.error('[Likes] Sign-in failed:', error);
                });
            } else {
                alert('Please sign in to like events');
            }
        }
    }
    
    /**
     * Toggle like status for a poster.
     */
    async function toggleLike(posterId, button) {
        const wasLiked = userLikes.has(posterId);
        
        // If unliking, temporarily add a class to prevent hover state
        // This ensures the button returns to baseline immediately, even if cursor is still hovering
        if (wasLiked) {
            const allButtons = document.querySelectorAll(`[data-poster-id="${posterId}"]`);
            allButtons.forEach(btn => {
                btn.classList.add('unliking');
            });
            
            // Remove the class after delay, allowing hover to work again on re-hover
            // Longer delay ensures baseline state persists and prevents immediate re-hover effects
            setTimeout(() => {
                allButtons.forEach(btn => {
                    btn.classList.remove('unliking');
                });
            }, 1000); // 1 second delay before hover effects re-enable
        }
        
        // Optimistic UI update - update state and sync all buttons
        if (wasLiked) {
            userLikes.delete(posterId);
        } else {
            userLikes.add(posterId);
        }
        updateAllLikeButtons();
        
        try {
            const response = await window.Auth.authFetch(`/api/events/${posterId}/like`, {
                method: 'POST'
            });
            
            if (!response.ok) {
                // Revert on error - sync all buttons
                if (wasLiked) {
                    userLikes.add(posterId);
                } else {
                    userLikes.delete(posterId);
                }
                updateAllLikeButtons();
                throw new Error('Failed to toggle like');
            }
            
            const data = await response.json();
            
            // Update like counts for all buttons with this poster_id
            document.querySelectorAll(`[data-poster-id="${posterId}"]`).forEach(btn => {
                const countEl = btn.querySelector('.like-count');
                if (countEl) {
                    if (data.count > 0) {
                        countEl.textContent = data.count;
                        countEl.style.display = 'inline';
                    } else {
                        countEl.style.display = 'none';
                    }
                }
            });
            
            // Sync all like buttons for this poster (both overlay and inline)
            updateAllLikeButtons();
            
            console.log(`[Likes] ${data.liked ? 'Liked' : 'Unliked'} event ${posterId}`);
            
        } catch (error) {
            // On error (network failure, timeout, etc.), revert optimistic update
            // Restore userLikes to previous state
            if (wasLiked) {
                userLikes.add(posterId);
            } else {
                userLikes.delete(posterId);
            }
            // Sync all buttons to reflect reverted state
            updateAllLikeButtons();
            console.error('[Likes] Failed to toggle like:', error);
        }
    }
    
    /**
     * Update all like buttons based on userLikes set.
     */
    function updateAllLikeButtons() {
        // Handle both inline and overlay like buttons
        document.querySelectorAll('.like-button, .like-button-overlay').forEach(button => {
            const posterId = button.dataset.posterId;
            if (posterId && userLikes.has(posterId)) {
                button.classList.add('liked');
            } else {
                button.classList.remove('liked');
            }
        });
    }
    
    /**
     * Check like status for a poster (for lazy loading).
     */
    async function checkLikeStatus(posterId) {
        try {
            const response = await window.Auth.authFetch(`/api/events/${posterId}/like`);
            if (response.ok) {
                const data = await response.json();
                if (data.liked) {
                    userLikes.add(posterId);
                }
                likeCounts[posterId] = data.count;
                return data;
            }
        } catch (error) {
            console.error('[Likes] Failed to check like status:', error);
        }
        return { liked: false, count: 0 };
    }
    
    // Initialize when Auth is ready
    if (window.Auth) {
        window.Auth.onAuthStateChanged(function(user) {
            if (user) {
                loadUserLikes();
            } else {
                // Clear likes when signed out
                userLikes.clear();
                updateAllLikeButtons();
            }
        });
    }
    
    // Setup click handlers immediately (even before auth)
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', setupClickHandlers);
    } else {
        setupClickHandlers();
    }
    
    // Expose for external use
    window.Likes = {
        init: initLikes,
        checkStatus: checkLikeStatus,
        isLiked: (posterId) => userLikes.has(posterId),
        refresh: loadUserLikes
    };
})();


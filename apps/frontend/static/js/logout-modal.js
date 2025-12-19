/**
 * Logout Modal - Confirmation dialog for signing out
 * 
 * Shows a modal to confirm user wants to sign out.
 * Uses the same design system patterns as LoginModal and UploadModal.
 */

(function() {
    'use strict';
    
    let modalElement = null;
    
    /**
     * Create the modal HTML structure.
     */
    function createModal() {
        const modal = document.createElement('div');
        modal.id = 'logout-modal';
        modal.className = 'logout-modal';
        modal.innerHTML = `
            <div class="logout-modal-backdrop"></div>
            <div class="logout-modal-content">
                <button class="logout-modal-close" aria-label="Close">✕</button>
                <div class="logout-modal-header">
                    <h2 class="logout-modal-title">SIGN OUT</h2>
                    <p class="logout-modal-subtitle">Are you sure you want to sign out?</p>
                </div>
                <div class="logout-modal-actions">
                    <button class="btn btn--danger logout-confirm-btn">
                        SIGN OUT
                    </button>
                    <button class="btn btn--secondary logout-cancel-btn">
                        CANCEL
                    </button>
                </div>
            </div>
        `;
        
        document.body.appendChild(modal);
        return modal;
    }
    
    /**
     * Show the logout modal.
     */
    function showLogoutModal() {
        if (!modalElement) {
            modalElement = createModal();
            setupEventListeners();
        }
        modalElement.classList.add('is-visible');
        document.body.classList.add('has-logout-modal');
    }
    
    /**
     * Hide the logout modal.
     */
    function hideLogoutModal() {
        if (modalElement) {
            modalElement.classList.remove('is-visible');
            document.body.classList.remove('has-logout-modal');
        }
    }
    
    /**
     * Handle logout confirmation.
     */
    async function handleLogout() {
        if (!window.Auth) {
            console.error('[LogoutModal] Auth not initialized');
            return;
        }
        
        try {
            hideLogoutModal();
            await window.Auth.signOut();
        } catch (error) {
            console.error('[LogoutModal] Logout failed:', error);
            // Re-show modal on error
            showLogoutModal();
        }
    }
    
    /**
     * Setup event listeners for the modal.
     */
    function setupEventListeners() {
        // Close button
        const closeBtn = modalElement.querySelector('.logout-modal-close');
        closeBtn.addEventListener('click', hideLogoutModal);
        
        // Backdrop click
        const backdrop = modalElement.querySelector('.logout-modal-backdrop');
        backdrop.addEventListener('click', hideLogoutModal);
        
        // Cancel button
        const cancelBtn = modalElement.querySelector('.logout-cancel-btn');
        cancelBtn.addEventListener('click', hideLogoutModal);
        
        // Confirm button
        const confirmBtn = modalElement.querySelector('.logout-confirm-btn');
        confirmBtn.addEventListener('click', handleLogout);
        
        // Escape key
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && modalElement.classList.contains('is-visible')) {
                hideLogoutModal();
            }
        });
    }
    
    // Export for use by auth.js
    window.LogoutModal = {
        show: showLogoutModal,
        hide: hideLogoutModal
    };
})();

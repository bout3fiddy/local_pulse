/**
 * Cancel Confirmation Modal - Confirmation dialog for canceling edits
 * 
 * Shows a modal to confirm user wants to cancel editing and lose unsaved changes.
 * Uses the same design system patterns as LogoutModal.
 */

(function() {
    'use strict';
    
    let modalElement = null;
    let resolveCallback = null;
    
    /**
     * Create the modal HTML structure.
     */
    function createModal() {
        const modal = document.createElement('div');
        modal.id = 'cancel-confirm-modal';
        modal.className = 'cancel-confirm-modal';
        modal.innerHTML = `
            <div class="cancel-confirm-modal-backdrop"></div>
            <div class="cancel-confirm-modal-content">
                <button class="cancel-confirm-modal-close" aria-label="Close">✕</button>
                <div class="cancel-confirm-modal-header">
                    <h2 class="cancel-confirm-modal-title">CANCEL EDITING</h2>
                    <p class="cancel-confirm-modal-subtitle">You have unsaved changes. Are you sure you want to cancel? All changes will be lost.</p>
                </div>
                <div class="cancel-confirm-modal-actions">
                    <button class="btn btn--danger cancel-confirm-btn">
                        YES, CANCEL
                    </button>
                    <button class="btn btn--secondary cancel-confirm-cancel-btn">
                        KEEP EDITING
                    </button>
                </div>
            </div>
        `;
        
        document.body.appendChild(modal);
        return modal;
    }
    
    /**
     * Show the cancel confirmation modal.
     * 
     * @return: Promise that resolves to true if user confirms, false if cancelled
     * @rtype: Promise<boolean>
     */
    function showCancelConfirmModal() {
        return new Promise((resolve) => {
            resolveCallback = resolve;
            
            if (!modalElement) {
                modalElement = createModal();
                setupEventListeners();
            }
            modalElement.classList.add('is-visible');
            document.body.classList.add('has-cancel-confirm-modal');
        });
    }
    
    /**
     * Hide the cancel confirmation modal.
     */
    function hideCancelConfirmModal() {
        if (modalElement) {
            modalElement.classList.remove('is-visible');
            document.body.classList.remove('has-cancel-confirm-modal');
        }
    }
    
    /**
     * Handle confirmation - user wants to cancel editing.
     */
    function handleConfirm() {
        hideCancelConfirmModal();
        if (resolveCallback) {
            resolveCallback(true);
            resolveCallback = null;
        }
    }
    
    /**
     * Handle cancellation - user wants to keep editing.
     */
    function handleCancel() {
        hideCancelConfirmModal();
        if (resolveCallback) {
            resolveCallback(false);
            resolveCallback = null;
        }
    }
    
    /**
     * Setup event listeners for the modal.
     */
    function setupEventListeners() {
        // Close button
        const closeBtn = modalElement.querySelector('.cancel-confirm-modal-close');
        closeBtn.addEventListener('click', handleCancel);
        
        // Backdrop click
        const backdrop = modalElement.querySelector('.cancel-confirm-modal-backdrop');
        backdrop.addEventListener('click', handleCancel);
        
        // Cancel button (keep editing)
        const cancelBtn = modalElement.querySelector('.cancel-confirm-cancel-btn');
        cancelBtn.addEventListener('click', handleCancel);
        
        // Confirm button (yes, cancel)
        const confirmBtn = modalElement.querySelector('.cancel-confirm-btn');
        confirmBtn.addEventListener('click', handleConfirm);
        
        // Escape key - confirm cancellation (discard changes)
        const escapeHandler = (e) => {
            if (e.key === 'Escape' && modalElement.classList.contains('is-visible')) {
                e.preventDefault();
                e.stopPropagation();
                handleConfirm();
            }
        };
        document.addEventListener('keydown', escapeHandler);
    }
    
    // Export for use by edit-mode.js
    window.CancelConfirmModal = {
        show: showCancelConfirmModal
    };
})();

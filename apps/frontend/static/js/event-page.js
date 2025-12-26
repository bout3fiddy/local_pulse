/**
 * Event Page JavaScript
 * 
 * Handles:
 * - Poster modal functionality
 * - Share modal functionality
 * 
 * Reads configuration from JSON data block (#share-config)
 */

(function() {
    'use strict';
    
    // Read share configuration from JSON data block
    const configElement = document.getElementById('share-config');
    let shareData = {
        title: '',
        text: '',
        url: ''
    };
    
    if (configElement) {
        try {
            shareData = JSON.parse(configElement.textContent);
        } catch (e) {
            console.error('❌ Failed to parse share-config:', e);
        }
    }
    
    document.addEventListener('DOMContentLoaded', function() {
        // ============================================================================
        // Poster Modal Functionality
        // ============================================================================
        
        const posterImage = document.getElementById('poster-image');
        const modal = document.getElementById('poster-modal');
        const overlay = modal?.querySelector('.poster-modal-overlay');
        const closeBtn = modal?.querySelector('.poster-modal-close');
        
        if (!posterImage || !modal) return;
        
        // Open modal
        posterImage.addEventListener('click', function(e) {
            e.preventDefault();
            modal.style.display = 'flex';
            // Trigger animation
            requestAnimationFrame(() => {
                modal.classList.add('modal-open');
            });
            // Prevent body scroll
            document.body.style.overflow = 'hidden';
        });
        
        // Close modal
        function closeModal() {
            modal.classList.remove('modal-open');
            setTimeout(() => {
                modal.style.display = 'none';
                document.body.style.overflow = '';
            }, 300); // Match CSS transition duration
        }
        
        if (overlay) {
            overlay.addEventListener('click', closeModal);
        }
        
        if (closeBtn) {
            closeBtn.addEventListener('click', closeModal);
        }
        
        // Close on Escape key
        document.addEventListener('keydown', function(e) {
            if (e.key === 'Escape' && modal.classList.contains('modal-open')) {
                closeModal();
            }
        });
        
        // Hover effect on poster
        posterImage.addEventListener('mouseenter', function() {
            this.style.transform = 'scale(1.02)';
        });
        
        posterImage.addEventListener('mouseleave', function() {
            this.style.transform = 'scale(1)';
        });
        
        // ============================================================================
        // Share Modal Functionality
        // ============================================================================
        
        const shareButton = document.getElementById('share-button');
        const shareModal = document.getElementById('share-modal');
        const shareModalOverlay = shareModal?.querySelector('.share-modal-overlay');
        const shareModalClose = shareModal?.querySelector('.share-modal-close');
        const nativeShareOption = document.getElementById('native-share-option');
        
        // Show native share option if available
        const shareOptionsContainer = document.querySelector('.share-options');
        if (nativeShareOption && navigator.share) {
            nativeShareOption.style.display = 'flex';
            // Update grid layout to accommodate 5 items (3 columns)
            if (shareOptionsContainer) {
                shareOptionsContainer.classList.add('has-native-share');
            }
        } else {
            // Ensure 2-column layout when native share is not available
            if (shareOptionsContainer) {
                shareOptionsContainer.classList.remove('has-native-share');
            }
        }
        
        // Open share modal
        function openShareModal() {
            if (!shareModal) return;
            shareModal.style.display = 'flex';
            requestAnimationFrame(() => {
                shareModal.classList.add('modal-open');
            });
            document.body.style.overflow = 'hidden';
        }
        
        // Close share modal
        function closeShareModal() {
            if (!shareModal) return;
            shareModal.classList.remove('modal-open');
            setTimeout(() => {
                shareModal.style.display = 'none';
                document.body.style.overflow = '';
            }, 300);
        }
        
        // Share button click
        if (shareButton) {
            shareButton.addEventListener('click', function(e) {
                e.preventDefault();
                openShareModal();
            });
        }
        
        // Close modal handlers
        if (shareModalOverlay) {
            shareModalOverlay.addEventListener('click', closeShareModal);
        }
        
        if (shareModalClose) {
            shareModalClose.addEventListener('click', closeShareModal);
        }
        
        // Close on Escape key
        document.addEventListener('keydown', function(e) {
            if (e.key === 'Escape' && shareModal && shareModal.classList.contains('modal-open')) {
                closeShareModal();
            }
        });
        
        // Share option handlers
        const shareOptions = document.querySelectorAll('.share-option');
        shareOptions.forEach(option => {
            option.addEventListener('click', async function() {
                const platform = this.dataset.platform;
                const encodedText = encodeURIComponent(shareData.text);
                const encodedUrl = encodeURIComponent(shareData.url);
                const _encodedTitle = encodeURIComponent(shareData.title);
                
                let shareUrl = '';
                
                switch(platform) {
                    case 'whatsapp':
                        shareUrl = `https://wa.me/?text=${encodedText}`;
                        window.open(shareUrl, '_blank');
                        break;
                        
                    case 'twitter':
                        shareUrl = `https://twitter.com/intent/tweet?text=${encodedText}`;
                        window.open(shareUrl, '_blank');
                        break;
                        
                    case 'facebook':
                        shareUrl = `https://www.facebook.com/sharer/sharer.php?u=${encodedUrl}`;
                        window.open(shareUrl, '_blank');
                        break;
                        
                    case 'copy':
                        try {
                            // Ensure URL is included in copied text
                            const textToCopy = shareData.text || `${shareData.title} - ${shareData.url}`;
                            await navigator.clipboard.writeText(textToCopy);
                            const copyBtn = this;
                            const originalLabel = copyBtn.querySelector('.share-option-label').textContent;
                            copyBtn.querySelector('.share-option-label').textContent = 'COPIED!';
                            copyBtn.classList.add('share-option-copied');
                            setTimeout(() => {
                                copyBtn.querySelector('.share-option-label').textContent = originalLabel;
                                copyBtn.classList.remove('share-option-copied');
                            }, 2000);
                            closeShareModal();
                        } catch (err) {
                            console.error('Failed to copy:', err);
                            // Fallback: show URL in alert
                            alert('Share URL: ' + shareData.url);
                        }
                        break;
                        
                    case 'native':
                        // This would be shown if navigator.share is available
                        if (navigator.share) {
                            try {
                                await navigator.share(shareData);
                                closeShareModal();
                            } catch (err) {
                                if (err.name !== 'AbortError') {
                                    console.error('Share failed:', err);
                                }
                            }
                        }
                        break;
                }
                
                // Close modal after sharing (except for copy which handles it)
                if (platform !== 'copy' && platform !== 'native') {
                    setTimeout(() => closeShareModal(), 500);
                }
            });
        });
    });
})();


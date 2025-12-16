/**
 * Login Modal - Multi-provider authentication selector
 * 
 * Shows a modal with sign-in options when user needs to authenticate.
 * Currently supports Google, with architecture for Apple, Facebook, Spotify, Email, ENS.
 */

(function() {
    'use strict';
    
    let modalElement = null;
    
    /**
     * Create the modal HTML structure.
     */
    function createModal() {
        const modal = document.createElement('div');
        modal.id = 'login-modal';
        modal.className = 'login-modal';
        modal.innerHTML = `
            <div class="login-modal-backdrop"></div>
            <div class="login-modal-content">
                <button class="login-modal-close" aria-label="Close">✕</button>
                <div class="login-modal-header">
                    <h2 class="login-modal-title">SIGN IN</h2>
                    <p class="login-modal-subtitle">to like & save events</p>
                </div>
                <div class="login-modal-providers">
                    <button class="login-provider-btn" data-provider="google">
                        <span class="login-provider-icon">
                            <svg viewBox="0 0 24 24" width="20" height="20">
                                <path fill="currentColor" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
                                <path fill="currentColor" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
                                <path fill="currentColor" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
                                <path fill="currentColor" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
                            </svg>
                        </span>
                        <span class="login-provider-text">Continue with Google</span>
                    </button>
                    
                    <button class="login-provider-btn login-provider-disabled" data-provider="apple" disabled>
                        <span class="login-provider-icon">
                            <svg viewBox="0 0 24 24" width="20" height="20">
                                <path fill="currentColor" d="M17.05 20.28c-.98.95-2.05.88-3.08.4-1.09-.5-2.08-.48-3.24 0-1.44.62-2.2.44-3.06-.4C2.79 15.25 3.51 7.59 9.05 7.31c1.35.07 2.29.74 3.08.8 1.18-.24 2.31-.93 3.57-.84 1.51.12 2.65.72 3.4 1.8-3.12 1.87-2.38 5.98.48 7.13-.57 1.5-1.31 2.99-2.54 4.09l.01-.01zM12.03 7.25c-.15-2.23 1.66-4.07 3.74-4.25.29 2.58-2.34 4.5-3.74 4.25z"/>
                            </svg>
                        </span>
                        <span class="login-provider-text">Continue with Apple</span>
                        <span class="login-provider-soon">SOON</span>
                    </button>
                    
                    <button class="login-provider-btn login-provider-disabled" data-provider="spotify" disabled>
                        <span class="login-provider-icon">
                            <svg viewBox="0 0 24 24" width="20" height="20">
                                <path fill="currentColor" d="M12 0C5.4 0 0 5.4 0 12s5.4 12 12 12 12-5.4 12-12S18.66 0 12 0zm5.521 17.34c-.24.359-.66.48-1.021.24-2.82-1.74-6.36-2.101-10.561-1.141-.418.122-.779-.179-.899-.539-.12-.421.18-.78.54-.9 4.56-1.021 8.52-.6 11.64 1.32.42.18.479.659.301 1.02zm1.44-3.3c-.301.42-.841.6-1.262.3-3.239-1.98-8.159-2.58-11.939-1.38-.479.12-1.02-.12-1.14-.6-.12-.48.12-1.021.6-1.141C9.6 9.9 15 10.561 18.72 12.84c.361.181.54.78.241 1.2zm.12-3.36C15.24 8.4 8.82 8.16 5.16 9.301c-.6.179-1.2-.181-1.38-.721-.18-.601.18-1.2.72-1.381 4.26-1.26 11.28-1.02 15.721 1.621.539.3.719 1.02.419 1.56-.299.421-1.02.599-1.559.3z"/>
                            </svg>
                        </span>
                        <span class="login-provider-text">Continue with Spotify</span>
                        <span class="login-provider-soon">SOON</span>
                    </button>
                    
                    <button class="login-provider-btn login-provider-disabled" data-provider="facebook" disabled>
                        <span class="login-provider-icon">
                            <svg viewBox="0 0 24 24" width="20" height="20">
                                <path fill="currentColor" d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z"/>
                            </svg>
                        </span>
                        <span class="login-provider-text">Continue with Meta</span>
                        <span class="login-provider-soon">SOON</span>
                    </button>
                </div>
                <div class="login-modal-divider">
                    <span>or</span>
                </div>
                <div class="login-modal-alt">
                    <button class="login-provider-btn login-provider-email login-provider-disabled" data-provider="email" disabled>
                        <span class="login-provider-icon">✉</span>
                        <span class="login-provider-text">Sign in with Email</span>
                        <span class="login-provider-soon">SOON</span>
                    </button>
                </div>
                <div class="login-modal-footer">
                    <p>By signing in, you agree to our Terms & Privacy Policy</p>
                </div>
            </div>
        `;
        
        document.body.appendChild(modal);
        return modal;
    }
    
    /**
     * Show the login modal.
     */
    function showLoginModal() {
        if (!modalElement) {
            modalElement = createModal();
            setupEventListeners();
        }
        modalElement.classList.add('is-visible');
        document.body.classList.add('has-login-modal');
    }
    
    /**
     * Hide the login modal.
     */
    function hideLoginModal() {
        if (modalElement) {
            modalElement.classList.remove('is-visible');
            document.body.classList.remove('has-login-modal');
        }
    }
    
    /**
     * Setup event listeners for the modal.
     */
    function setupEventListeners() {
        // Close button
        const closeBtn = modalElement.querySelector('.login-modal-close');
        closeBtn.addEventListener('click', hideLoginModal);
        
        // Backdrop click
        const backdrop = modalElement.querySelector('.login-modal-backdrop');
        backdrop.addEventListener('click', hideLoginModal);
        
        // Provider buttons
        modalElement.querySelectorAll('.login-provider-btn:not(.login-provider-disabled)').forEach(btn => {
            btn.addEventListener('click', async () => {
                const provider = btn.dataset.provider;
                await handleProviderLogin(provider);
            });
        });
        
        // Escape key
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && modalElement.classList.contains('is-visible')) {
                hideLoginModal();
            }
        });
    }
    
    /**
     * Handle login with a specific provider.
     */
    async function handleProviderLogin(provider) {
        if (!window.Auth) {
            console.error('[LoginModal] Auth not initialized');
            return;
        }
        
        try {
            hideLoginModal();
            
            switch (provider) {
                case 'google':
                    await window.Auth.signInWithGoogle();
                    break;
                // Future providers:
                // case 'apple':
                //     await window.Auth.signInWithApple();
                //     break;
                // case 'spotify':
                //     await window.Auth.signInWithSpotify();
                //     break;
                // case 'facebook':
                //     await window.Auth.signInWithFacebook();
                //     break;
                // case 'email':
                //     showEmailForm();
                //     break;
                default:
                    console.warn(`[LoginModal] Provider ${provider} not yet implemented`);
            }
        } catch (error) {
            console.error('[LoginModal] Login failed:', error);
            // Show error toast or re-show modal
            showLoginModal();
        }
    }
    
    // Export for use by likes.js
    window.LoginModal = {
        show: showLoginModal,
        hide: hideLoginModal
    };
})();


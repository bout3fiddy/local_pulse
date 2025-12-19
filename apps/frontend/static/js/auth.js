/**
 * Authentication layer using Supabase.
 * 
 * Reads configuration from #app-config JSON block and initializes Supabase auth.
 * 
 * @summary Supabase authentication client for Local Pulse.
 */

// Capture hash at script load time BEFORE Supabase SDK can clear it
const CAPTURED_HASH = window.location.hash;
const CAPTURED_ACCESS_TOKEN = CAPTURED_HASH.includes('access_token=') ? new URLSearchParams(CAPTURED_HASH.substring(1)).get('access_token') : null;
const CAPTURED_REFRESH_TOKEN = CAPTURED_HASH.includes('refresh_token=') ? new URLSearchParams(CAPTURED_HASH.substring(1)).get('refresh_token') : null;

let supabaseClient = null;
let authStateCallbacks = [];
let currentUser = null;

/**
 * Initialize the auth system using Supabase.
 */
async function initAuth() {
    try {
        // Get config from app-config JSON block (set by server)
        const configElement = document.getElementById('app-config');
        if (!configElement) {
            throw new Error('app-config JSON block not found');
        }
        
        const config = JSON.parse(configElement.textContent);
        
        if (!config.supabaseUrl || !config.supabaseAnonKey) {
            throw new Error('Supabase config missing from app-config');
        }
        
        await initSupabase(config.supabaseUrl, config.supabaseAnonKey);
        console.log('[Auth] Supabase initialized');
        return true;
    } catch (error) {
        console.error('[Auth] Failed to initialize:', error);
        throw error;
    }
}

/**
 * Initialize Supabase auth client.
 * @param {string} url - Supabase project URL
 * @param {string} anonKey - Supabase anon/public key
 */
async function initSupabase(url, anonKey) {
    if (!window.supabase) {
        throw new Error('Supabase SDK not loaded. Add @supabase/supabase-js to page.');
    }
    
    supabaseClient = window.supabase.createClient(url, anonKey, {
        auth: {
            autoRefreshToken: true,
            persistSession: true,
            detectSessionInUrl: false  // We handle this manually with captured tokens
        }
    });
    
    // Listen for auth state changes
    supabaseClient.auth.onAuthStateChange((event, session) => {
        currentUser = session?.user || null;
        console.log(`[Auth] State change: ${event}`, currentUser?.email);
        notifyAuthStateChange(currentUser);
    });
    
    // Check if we captured tokens from the URL hash at script load time (OAuth callback)
    if (CAPTURED_ACCESS_TOKEN && CAPTURED_REFRESH_TOKEN) {
        // Set the session manually using captured tokens
        const { data, error } = await supabaseClient.auth.setSession({
            access_token: CAPTURED_ACCESS_TOKEN,
            refresh_token: CAPTURED_REFRESH_TOKEN
        });
        
        if (error) {
            console.error('[Auth] Failed to restore session:', error.message);
            // Clear invalid tokens from URL and continue to check for existing session
            window.history.replaceState(null, '', window.location.pathname);
        }
        
        if (data?.session) {
            // currentUser is already updated by onAuthStateChange listener (line 64)
            // notifyAuthStateChange is already called by onAuthStateChange listener (line 66)
            // Clear the hash from URL
            window.history.replaceState(null, '', window.location.pathname);
            return;
        }
    }
    
    // Check initial session (no hash tokens)
    const { data: { session } } = await supabaseClient.auth.getSession();
    currentUser = session?.user || null;
    notifyAuthStateChange(currentUser);
}

/**
 * Sign in with Google OAuth via Supabase.
 */
async function signInWithGoogle() {
    // Use current origin for redirect (works for both localhost and production)
    const redirectUrl = window.location.origin;
    console.log('[Auth] OAuth redirect URL:', redirectUrl);
    
    const { data, error } = await supabaseClient.auth.signInWithOAuth({
        provider: 'google',
        options: {
            redirectTo: redirectUrl,
            queryParams: {
                prompt: 'select_account'
            }
        }
    });
    
    if (error) {
        console.error('[Auth] Google sign-in error:', error);
        throw error;
    }
    
    return data;
}

/**
 * Sign out current user.
 */
async function signOut() {
    const { error } = await supabaseClient.auth.signOut();
    if (error) throw error;
    currentUser = null;
    notifyAuthStateChange(null);
}

/**
 * Get the current access token for API requests.
 * @returns {Promise<string|null>} Access token or null if not authenticated
 */
async function getAccessToken() {
    if (!supabaseClient) {
        console.error('❌ Supabase client not initialized');
        return null;
    }
    
    try {
        const { data: { session }, error } = await supabaseClient.auth.getSession();
        if (error) {
            console.error('❌ Error getting session:', error);
            return null;
        }
        
        if (!session || !session.access_token) {
            console.warn('⚠️ No active session');
            return null;
        }
        
        // Check if token is expired (with 5 minute buffer)
        if (session.expires_at && session.expires_at * 1000 < Date.now() + 5 * 60 * 1000) {
            console.warn('⚠️ Token expired, refreshing...');
            // Try to refresh
            const { data: refreshData, error: refreshError } = await supabaseClient.auth.refreshSession();
            if (refreshError || !refreshData.session) {
                console.error('❌ Failed to refresh session:', refreshError);
                return null;
            }
            return refreshData.session.access_token;
        }
        
        return session.access_token;
    } catch (error) {
        console.error('❌ Exception getting access token:', error);
        return null;
    }
}

/**
 * Get current user object.
 * @returns {object|null} User object with email, id, etc.
 */
function getCurrentUser() {
    return currentUser;
}

/**
 * Check if user is authenticated.
 * @returns {boolean}
 */
function isAuthenticated() {
    return currentUser !== null;
}

/**
 * Register callback for auth state changes.
 * @param {function} callback - Called with user object (or null on sign-out)
 */
function onAuthStateChanged(callback) {
    authStateCallbacks.push(callback);
    // Call immediately with current state
    callback(currentUser);
}

/**
 * Notify all registered callbacks of auth state change.
 */
function notifyAuthStateChange(user) {
    // Update auth indicator UI
    updateAuthIndicator(user);
    
    authStateCallbacks.forEach(callback => {
        try {
            callback(user);
        } catch (e) {
            console.error('[Auth] Callback error:', e);
        }
    });
}

/**
 * Update the auth indicator button in the UI.
 */
function updateAuthIndicator(user) {
    const indicator = document.getElementById('auth-indicator');
    if (!indicator) return;
    
    const label = indicator.querySelector('.auth-label');
    
    if (user) {
        indicator.classList.add('logged-in');
        if (label) {
            // Show truncated email or name
            const displayName = user.user_metadata?.full_name || user.email || 'Account';
            label.textContent = displayName.split('@')[0].substring(0, 12);
        }
        indicator.title = `Signed in as ${user.email}\nClick to sign out`;
    } else {
        indicator.classList.remove('logged-in');
        if (label) {
            label.textContent = 'LOGIN';
        }
        indicator.title = 'Click to sign in';
    }
}

/**
 * Make an authenticated API request.
 * Automatically adds Authorization header with current token.
 * 
 * @param {string} url - API endpoint
 * @param {object} options - fetch options
 * @returns {Promise<Response>}
 */
async function authFetch(url, options = {}) {
    const token = await getAccessToken();
    
    const headers = {
        ...options.headers,
    };
    
    if (token) {
        headers['Authorization'] = `Bearer ${token}`;
    }
    
    return fetch(url, {
        ...options,
        headers
    });
}

/**
 * Setup click handler for auth indicator.
 */
function setupAuthIndicatorClick() {
    const indicator = document.getElementById('auth-indicator');
    if (!indicator) return;
    
    indicator.addEventListener('click', async function(e) {
        e.preventDefault();
        e.stopPropagation();
        
        if (isAuthenticated()) {
            // Sign out - show logout modal
            if (window.LogoutModal && window.LogoutModal.show) {
                window.LogoutModal.show();
            } else {
                // Fallback to confirm if modal not loaded
                if (confirm('Sign out?')) {
                    try {
                        await signOut();
                    } catch (error) {
                        console.error('[Auth] Sign out failed:', error);
                    }
                }
            }
        } else {
            // Sign in - show login modal
            if (window.LoginModal && window.LoginModal.show) {
                window.LoginModal.show();
            } else {
                // Fallback to direct Google sign-in if modal not loaded
                try {
                    await signInWithGoogle();
                } catch (error) {
                    console.error('[Auth] Sign in failed:', error);
                }
            }
        }
    });
}

// Setup indicator click when DOM ready
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', setupAuthIndicatorClick);
} else {
    setupAuthIndicatorClick();
}

// Export for use in other scripts
window.Auth = {
    init: initAuth,
    signInWithGoogle,
    signOut,
    getAccessToken,
    getCurrentUser,
    isAuthenticated,
    onAuthStateChanged,
    authFetch,
    getProvider: () => 'supabase'
};

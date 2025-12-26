/**
 * Application Initialization
 * 
 * Reads server configuration from JSON data block and initializes:
 * - Global variables (INGESTION_API_URL)
 * - Supabase configuration (read by auth.js)
 * 
 * Must load before upload-modal.js and auth.js.
 */

(function() {
    'use strict';
    
    // Read configuration from JSON data block
    const configElement = document.getElementById('app-config');
    if (!configElement) {
        console.error('[app-init] app-config JSON block not found');
        return;
    }
    
    let config;
    try {
        config = JSON.parse(configElement.textContent);
    } catch (e) {
        console.error('[app-init] Failed to parse app-config:', e);
        return;
    }
    
    // Set global variables from server configuration
    // Backend handles LOCAL_MODE detection and passes correct URL via app-config
    window.INGESTION_API_URL = config.ingestionApiUrl;
})();

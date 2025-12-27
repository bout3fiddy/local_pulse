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
    
    const configElement = document.getElementById('app-config');
    if (!configElement) {
        throw new Error('app-config JSON block not found - check base template');
    }
    
    let config;
    try {
        config = JSON.parse(configElement.textContent);
    } catch (e) {
        throw new Error('Failed to parse app-config JSON');
    }
    
    // Set global variables from server configuration
    // Backend handles LOCAL_MODE detection and passes correct URL via app-config
    window.INGESTION_API_URL = config.ingestionApiUrl;
})();

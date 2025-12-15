/**
 * Application Initialization
 * 
 * Reads server configuration from JSON data block and initializes:
 * - Global variables (LOCAL_MODE, INGESTION_API_URL)
 * - Firebase authentication (production mode)
 * - Mock Firebase (local mode)
 * 
 * Must load before upload-modal.js which depends on window.LOCAL_MODE and window.firebase
 */

(function() {
    'use strict';
    
    // Read configuration from JSON data block
    const configElement = document.getElementById('app-config');
    if (!configElement) {
        console.error('❌ app-config JSON block not found');
        return;
    }
    
    let config;
    try {
        config = JSON.parse(configElement.textContent);
    } catch (e) {
        console.error('❌ Failed to parse app-config:', e);
        return;
    }
    
    // Set global variables
    window.LOCAL_MODE = config.localMode === true || config.localMode === 'true';
    window.INGESTION_API_URL = config.ingestionApiUrl || 'https://ingestion-api-940133235587.europe-west1.run.app';
    
    console.log('🌐 Ingestion API URL:', window.INGESTION_API_URL);
    console.log('🏠 LOCAL_MODE:', window.LOCAL_MODE);
    
    // Initialize Firebase or create mock
    if (window.LOCAL_MODE) {
        // LOCAL_MODE: Create mock Firebase object
        window.firebase = {
            auth: function() {
                return {
                    signInWithPopup: function() { 
                        return Promise.resolve({ user: { email: 'local-dev@localpulse.nl' } }); 
                    },
                    signOut: function() { 
                        return Promise.resolve(); 
                    },
                    onAuthStateChanged: function(callback) { 
                        callback({ email: 'local-dev@localpulse.nl' }); 
                    }
                };
            }
        };
        window.firebase.auth.GoogleAuthProvider = function() {};
        console.log('✅ Mock Firebase initialized for LOCAL_MODE');
    } else if (config.firebaseConfig && typeof firebase !== 'undefined') {
        // Production mode: Initialize Firebase
        try {
            firebase.initializeApp(config.firebaseConfig);
            console.log('✅ Firebase initialized');
        } catch (e) {
            console.error('❌ Firebase initialization failed:', e);
        }
    } else {
        console.warn('⚠️ Firebase config not available and not in LOCAL_MODE');
    }
})();


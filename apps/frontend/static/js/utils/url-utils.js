/**
 * URL Utilities
 *
 * Reusable URL validation, normalization, and formatting functions.
 * Used across the application for consistent URL handling.
 */

(function() {
    'use strict';

    /**
     * Normalize URL for display in input field (strip protocol and trailing slash).
     * Validates URL format before stripping to avoid issues with malformed URLs.
     *
     * @param {string} url - URL string to normalize
     * @returns {string} URL without protocol and trailing slash, or empty string if invalid
     */
    function normalizeUrlForInput(url) {
        if (!url || typeof url !== 'string') {
            return '';
        }

        const trimmed = url.trim();
        if (!trimmed) {
            return '';
        }

        try {
            // Try to parse as URL to validate format
            // If it already has a protocol, use it; otherwise add https:// for validation
            let urlToParse = trimmed;
            if (!/^https?:\/\//i.test(trimmed)) {
                urlToParse = `https://${trimmed}`;
            }

            const urlObj = new URL(urlToParse);

            // Reconstruct without protocol and trailing slash
            let normalized = urlObj.hostname + urlObj.pathname + urlObj.search + urlObj.hash;

            // Remove trailing slash
            normalized = normalized.replace(/\/$/, '');

            return normalized;
        } catch (e) {
            // If URL parsing fails, use simple regex-based approach for display
            // Fallback: simple strip of protocol and trailing slash
            return trimmed.replace(/^https?:\/\//i, '').replace(/\/$/, '');
        }
    }

    /**
     * Validate and normalize URL for saving.
     * Ensures URL has a protocol and is valid format.
     *
     * @param {string} url - URL string from input
     * @returns {string|null} Valid URL with protocol, or null if empty/invalid
     */
    function normalizeUrlForSave(url) {
        if (!url || typeof url !== 'string') {
            return null;
        }

        const trimmed = url.trim();
        if (!trimmed) {
            return null;
        }

        try {
            // If URL already has protocol, validate as-is
            if (/^https?:\/\//i.test(trimmed)) {
                new URL(trimmed); // Validate
                return trimmed;
            }

            // Otherwise, add https:// and validate
            const urlWithProtocol = `https://${trimmed}`;
            new URL(urlWithProtocol); // Validate
            return urlWithProtocol;
        } catch (e) {
            // Invalid URL format
            console.error('Invalid URL format:', trimmed, e);
            // Return null to indicate invalid URL (will be rejected by backend validation)
            return null;
        }
    }

    /**
     * Normalize Spotify URL - converts embed URLs to regular URLs for storage.
     * Handles both embed URLs and regular Spotify URLs.
     *
     * @param {string} url - Spotify URL (can be embed or regular format)
     * @returns {string|null} Normalized regular Spotify URL, or null if invalid/empty
     */
    function normalizeSpotifyUrl(url) {
        if (!url || typeof url !== 'string') {
            return null;
        }

        const trimmed = url.trim();
        if (!trimmed) {
            return null;
        }

        // Extract URL from iframe HTML if present
        // Handles: <iframe src="https://open.spotify.com/embed/artist/..." ...></iframe>
        let extractedUrl = trimmed;
        const iframeMatch = trimmed.match(/src=["']([^"']+)["']/i);
        if (iframeMatch) {
            extractedUrl = iframeMatch[1];
        }

        // Handle Spotify URI format (spotify:artist:4Z8W4fKeB5YxbusRsdQVPb)
        if (extractedUrl.startsWith('spotify:')) {
            const parts = extractedUrl.split(':');
            if (parts.length >= 3) {
                const type = parts[1]; // artist, track, album, playlist
                const id = parts[2].split('?')[0]; // Remove query params if any
                return `https://open.spotify.com/${type}/${id}`;
            }
            return null;
        }

        // Handle embed URL format (https://open.spotify.com/embed/artist/...)
        const embedMatch = extractedUrl.match(/open\.spotify\.com\/embed\/(artist|track|album|playlist)\/([a-zA-Z0-9]+)/);
        if (embedMatch) {
            const type = embedMatch[1];
            const id = embedMatch[2];
            return `https://open.spotify.com/${type}/${id}`;
        }

        // Handle regular Spotify URL format (https://open.spotify.com/artist/...)
        const regularMatch = extractedUrl.match(/open\.spotify\.com\/(artist|track|album|playlist)\/([a-zA-Z0-9]+)/);
        if (regularMatch) {
            const type = regularMatch[1];
            const id = regularMatch[2];
            return `https://open.spotify.com/${type}/${id}`;
        }

        // If it's a full URL but doesn't match Spotify patterns, try to validate as URL
        try {
            if (/^https?:\/\//i.test(extractedUrl)) {
                new URL(extractedUrl); // Validate
                // If it's a valid URL but not Spotify, return as-is (might be a different format)
                return extractedUrl;
            }

            // Otherwise, add https:// and validate
            const urlWithProtocol = `https://${extractedUrl}`;
            new URL(urlWithProtocol); // Validate
            return urlWithProtocol;
        } catch (e) {
            // Invalid URL format
            console.error('Invalid Spotify URL format:', trimmed, e);
            return null;
        }
    }

    /**
     * Check if a URL is a valid Spotify URL.
     *
     * @param {string} url - URL to check
     * @returns {boolean} True if valid Spotify URL
     */
    function isSpotifyUrl(url) {
        if (!url || typeof url !== 'string') {
            return false;
        }
        return /open\.spotify\.com\/(artist|track|album|playlist)\/[a-zA-Z0-9]+/.test(url);
    }

    /**
     * Extract Spotify artist ID from URL.
     *
     * @param {string} url - Spotify URL
     * @returns {string|null} Artist ID or null if not an artist URL
     */
    function extractSpotifyArtistId(url) {
        if (!url || typeof url !== 'string') {
            return null;
        }

        const match = url.match(/open\.spotify\.com\/artist\/([a-zA-Z0-9]+)/);
        return match ? match[1] : null;
    }

    // Export functions
    window.UrlUtils = {
        normalizeUrlForInput,
        normalizeUrlForSave,
        normalizeSpotifyUrl,
        isSpotifyUrl,
        extractSpotifyArtistId
    };

})();

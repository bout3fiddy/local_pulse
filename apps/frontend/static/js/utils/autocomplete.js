/**
 * Autocomplete Utilities
 *
 * Reusable autocomplete widgets for Spotify and Google Places.
 * Provides a consistent API for typeahead search functionality.
 */

(function() {
    'use strict';

    const DEBOUNCE_DELAY = 300; // ms

    /**
     * Debounce function to limit API calls.
     * @param {Function} func - Function to debounce
     * @param {number} delay - Delay in milliseconds
     * @returns {Function} Debounced function
     */
    function debounce(func, delay) {
        let timeoutId;
        return function(...args) {
            clearTimeout(timeoutId);
            timeoutId = setTimeout(() => func.apply(this, args), delay);
        };
    }

    /**
     * Escape HTML to prevent XSS.
     * @param {string} str - String to escape
     * @returns {string} Escaped string
     */
    function escapeHtml(str) {
        const div = document.createElement('div');
        div.textContent = str;
        return div.innerHTML;
    }

    /**
     * Highlight matching text in search results.
     * @param {string} text - Full text
     * @param {string} query - Search query
     * @returns {string} HTML with highlighted matches
     */
    function highlightMatches(text, query) {
        if (!query) return escapeHtml(text);

        const escapedText = escapeHtml(text);
        const escapedQuery = query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        const regex = new RegExp(`(${escapedQuery})`, 'gi');

        return escapedText.replace(regex, '<span class="autocomplete__match">$1</span>');
    }

    /**
     * Create a Spotify artist autocomplete widget.
     *
     * @param {HTMLElement} container - Container element
     * @param {Object} options - Configuration options
     * @param {Function} options.onSelect - Callback when artist is selected
     * @param {string} options.placeholder - Input placeholder text
     * @returns {Object} API for controlling the autocomplete
     */
    function createSpotifyAutocomplete(container, options = {}) {
        const {
            onSelect = () => {},
            placeholder = 'Search for an artist...'
        } = options;

        // Create HTML structure
        container.classList.add('autocomplete', 'autocomplete--spotify');
        container.innerHTML = `
            <input type="text"
                   class="autocomplete__input"
                   placeholder="${escapeHtml(placeholder)}"
                   autocomplete="off">
            <div class="autocomplete__dropdown"></div>
        `;

        const input = container.querySelector('.autocomplete__input');
        const dropdown = container.querySelector('.autocomplete__dropdown');

        let currentResults = [];
        let selectedIndex = -1;

        /**
         * Search Spotify for artists.
         */
        const searchArtists = debounce(async function(query) {
            if (!query || query.trim().length < 2) {
                hideDropdown();
                return;
            }

            showLoading();

            try {
                const response = await fetch(`/api/spotify/search?query=${encodeURIComponent(query)}&limit=10`);

                if (!response.ok) {
                    throw new Error(`HTTP ${response.status}`);
                }

                const data = await response.json();
                currentResults = data.artists || [];

                if (currentResults.length === 0) {
                    showEmpty();
                } else {
                    showResults(currentResults, query);
                }
            } catch (error) {
                console.error('Spotify search error:', error);
                showError('Failed to search Spotify');
            }
        }, DEBOUNCE_DELAY);

        /**
         * Show loading state.
         */
        function showLoading() {
            dropdown.innerHTML = '<div class="autocomplete__loading">Searching...</div>';
            dropdown.classList.add('autocomplete__dropdown--visible');
        }

        /**
         * Show empty state.
         */
        function showEmpty() {
            dropdown.innerHTML = '<div class="autocomplete__empty">No artists found</div>';
            dropdown.classList.add('autocomplete__dropdown--visible');
        }

        /**
         * Show error state.
         */
        function showError(message) {
            dropdown.innerHTML = `<div class="autocomplete__error">${escapeHtml(message)}</div>`;
            dropdown.classList.add('autocomplete__dropdown--visible');
        }

        /**
         * Show search results.
         */
        function showResults(artists, query) {
            selectedIndex = -1;

            const html = artists.map((artist, index) => {
                const imageHtml = artist.image_url
                    ? `<img src="${escapeHtml(artist.image_url)}" alt="" class="autocomplete__item-image">`
                    : '<div class="autocomplete__item-image" style="background: var(--bg-tertiary);"></div>';

                const genresHtml = artist.genres && artist.genres.length > 0
                    ? artist.genres.map(g => `<span class="autocomplete__item-badge">${escapeHtml(g)}</span>`).join('')
                    : '';

                const followersText = artist.followers >= 1000
                    ? `${Math.floor(artist.followers / 1000)}k followers`
                    : `${artist.followers} followers`;

                return `
                    <div class="autocomplete__item" data-index="${index}">
                        ${imageHtml}
                        <div class="autocomplete__item-content">
                            <div class="autocomplete__item-primary">
                                ${highlightMatches(artist.name, query)}
                            </div>
                            <div class="autocomplete__item-secondary">
                                ${escapeHtml(followersText)}
                            </div>
                            ${genresHtml ? `<div class="autocomplete__item-meta">${genresHtml}</div>` : ''}
                        </div>
                    </div>
                `;
            }).join('');

            dropdown.innerHTML = html;
            dropdown.classList.add('autocomplete__dropdown--visible');

            // Add click handlers
            dropdown.querySelectorAll('.autocomplete__item').forEach(item => {
                item.addEventListener('click', () => {
                    const index = parseInt(item.dataset.index);
                    selectArtist(currentResults[index]);
                });
            });
        }

        /**
         * Hide dropdown.
         */
        function hideDropdown() {
            dropdown.classList.remove('autocomplete__dropdown--visible');
            dropdown.innerHTML = '';
            selectedIndex = -1;
        }

        /**
         * Select an artist.
         */
        function selectArtist(artist) {
            input.value = artist.name;
            hideDropdown();
            onSelect(artist);
        }

        /**
         * Handle keyboard navigation.
         */
        function handleKeyDown(e) {
            const items = dropdown.querySelectorAll('.autocomplete__item');

            if (e.key === 'ArrowDown') {
                e.preventDefault();
                selectedIndex = Math.min(selectedIndex + 1, items.length - 1);
                updateSelection(items);
            } else if (e.key === 'ArrowUp') {
                e.preventDefault();
                selectedIndex = Math.max(selectedIndex - 1, -1);
                updateSelection(items);
            } else if (e.key === 'Enter') {
                e.preventDefault();
                if (selectedIndex >= 0 && selectedIndex < currentResults.length) {
                    selectArtist(currentResults[selectedIndex]);
                }
            } else if (e.key === 'Escape') {
                hideDropdown();
            }
        }

        /**
         * Update visual selection.
         */
        function updateSelection(items) {
            items.forEach((item, index) => {
                if (index === selectedIndex) {
                    item.classList.add('autocomplete__item--selected');
                    item.scrollIntoView({ block: 'nearest' });
                } else {
                    item.classList.remove('autocomplete__item--selected');
                }
            });
        }

        // Event listeners
        input.addEventListener('input', (e) => searchArtists(e.target.value));
        input.addEventListener('keydown', handleKeyDown);

        // Close dropdown when clicking outside
        document.addEventListener('click', (e) => {
            if (!container.contains(e.target)) {
                hideDropdown();
            }
        });

        // API
        return {
            getValue: () => input.value,
            setValue: (value) => { input.value = value; },
            clear: () => {
                input.value = '';
                hideDropdown();
            },
            focus: () => input.focus()
        };
    }

    /**
     * Create a Google Places autocomplete widget.
     *
     * @param {HTMLElement} inputElement - Input element
     * @param {Object} options - Configuration options
     * @param {Function} options.onSelect - Callback when place is selected
     * @returns {Object} API for controlling the autocomplete
     */
    function createGooglePlacesAutocomplete(inputElement, options = {}) {
        const {
            onSelect = () => {},
            types = ['establishment'],
            componentRestrictions = { country: 'nl' }
        } = options;

        // Check if Google Places API is loaded
        if (!window.google || !window.google.maps || !window.google.maps.places) {
            console.error('Google Places API not loaded');
            return {
                getValue: () => inputElement.value,
                setValue: (value) => { inputElement.value = value; },
                clear: () => { inputElement.value = ''; },
                focus: () => inputElement.focus()
            };
        }

        // Create autocomplete
        const autocomplete = new window.google.maps.places.Autocomplete(inputElement, {
            types,
            componentRestrictions
        });

        // Handle place selection
        autocomplete.addListener('place_changed', () => {
            const place = autocomplete.getPlace();
            if (place && place.place_id) {
                onSelect(place);
            }
        });

        // API
        return {
            getValue: () => inputElement.value,
            setValue: (value) => { inputElement.value = value; },
            clear: () => { inputElement.value = ''; },
            focus: () => inputElement.focus(),
            getPlace: () => autocomplete.getPlace()
        };
    }

    // Export
    window.Autocomplete = {
        createSpotifyAutocomplete,
        createGooglePlacesAutocomplete
    };

})();

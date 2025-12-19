/**
 * Edit Mode functionality for event editing.
 * 
 * Handles inline editing of event data, image replacement, and saving changes.
 */

(function() {
    'use strict';
    
    let editModeActive = false;
    let currentPosterId = null;
    let currentEventId = null;  // Track event_id for multi-day events
    let originalData = null;
    
    /**
     * Normalize URL for display in input field (strip protocol and trailing slash).
     * Validates URL format before stripping to avoid issues with malformed URLs.
     * 
     * @type url: string
     * @param url: URL string to normalize
     * @rtype: string
     * @return: URL without protocol and trailing slash, or empty string if invalid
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
            // If URL parsing fails, try simple regex-based approach for display
            // but log warning for debugging
            console.warn('URL validation failed, using fallback:', trimmed, e);
            
            // Fallback: simple strip of protocol and trailing slash
            return trimmed.replace(/^https?:\/\//i, '').replace(/\/$/, '');
        }
    }
    
    /**
     * Normalize Spotify URL - converts embed URLs to regular URLs for storage.
     * Handles both embed URLs and regular Spotify URLs.
     * 
     * @type url: string
     * @param url: Spotify URL (can be embed or regular format)
     * @rtype: string|null
     * @return: Normalized regular Spotify URL, or null if invalid/empty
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
     * Validate and normalize URL for saving.
     * Ensures URL has a protocol and is valid format.
     * 
     * @type url: string
     * @param url: URL string from input
     * @rtype: string|null
     * @return: Valid URL with protocol, or null if empty/invalid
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
     * Check if user can edit a poster.
     * 
     * @type posterId: string
     * @param posterId: Poster UUID
     * @rtype: Promise<boolean>
     * @return: True if user can edit
     */
    async function checkCanEdit(posterId) {
        try {
            if (!window.Auth || !window.Auth.isAuthenticated()) {
                return false;
            }
            
            const token = await window.Auth.getAccessToken();
            if (!token) {
                return false;
            }
            
            const response = await window.Auth.authFetch(`/api/poster/${posterId}/can-edit`);
            if (!response.ok) {
                return false;
            }
            
            const data = await response.json();
            return data.can_edit === true;
        } catch (error) {
            console.error('Error checking edit permission:', error);
            return false;
        }
    }
    
    /**
     * Enter edit mode for a poster.
     * 
     * @type posterId: string
     * @param posterId: Poster UUID
     * @type eventData: Object
     * @param eventData: Current event data
     */
    function enterEditMode(posterId, eventData) {
        currentPosterId = posterId;
        currentEventId = eventData?.event?.event_id || null;  // Store event_id for multi-day events
        originalData = JSON.parse(JSON.stringify(eventData)); // Deep copy
        editModeActive = true;
        
        // Find the expanded card container
        // Find container - check mobile overlay first (direct child of body)
        let container = document.querySelector('#mobile-event-overlay .mobile-overlay-content');
        
        // If not mobile, check desktop expansion
        if (!container) {
            const wrapper = document.querySelector(`[data-poster-id="${posterId}"]`);
            if (!wrapper) {
                console.error('Poster wrapper not found:', posterId);
                return;
            }
            container = wrapper.querySelector('.poster-expansion-content') || 
                       wrapper.querySelector('.poster-expansion-container');
        }
        
        if (!container) {
            console.error('Expansion container not found');
            return;
        }
        
        container.classList.add('edit-mode');
        
        // Hide share button in edit mode (replace with cancel)
        const shareBtn = container.querySelector('.expanded-share-btn');
        if (shareBtn) {
            shareBtn.style.display = 'none';
        }
        
        // Transform fields to inputs
        transformToEditMode(container, eventData);
        
        // Update edit button to save button
        const editBtn = container.querySelector('.edit-event-btn');
        if (editBtn) {
            editBtn.textContent = 'SAVE';
            editBtn.classList.add('save-btn');
            editBtn.classList.remove('edit-event-btn');
            editBtn.onclick = () => saveChanges(posterId);
        }
        
        // Add cancel button next to save button (replaces share button)
        addCancelButton(container);
        
        // Add escape key handler for canceling with confirmation
        // Store handler on container for cleanup
        const escapeHandler = (e) => {
            if (e.key === 'Escape' && editModeActive && currentPosterId === posterId) {
                // Don't handle escape if cancel confirmation modal is visible
                const cancelModal = document.getElementById('cancel-confirm-modal');
                if (cancelModal && cancelModal.classList.contains('is-visible')) {
                    return;
                }
                
                e.preventDefault();
                e.stopPropagation();
                
                // Check if there are any changes
                const hasChanges = checkForChanges(container);
                
                if (hasChanges) {
                    // Show confirmation modal (prefer styled modal over native confirm)
                    if (window.CancelConfirmModal && window.CancelConfirmModal.show) {
                        window.CancelConfirmModal.show().then(async (confirmed) => {
                            if (confirmed) {
                                document.removeEventListener('keydown', escapeHandler);
                                await exitEditMode(posterId, false);
                            }
                        });
                    } else {
                        // Fallback to native confirm if modal not loaded
                        if (confirm('You have unsaved changes. Are you sure you want to cancel? All changes will be lost.')) {
                            document.removeEventListener('keydown', escapeHandler);
                            exitEditMode(posterId, false).catch(() => {});
                        }
                    }
                } else {
                    // No changes, just exit
                    document.removeEventListener('keydown', escapeHandler);
                    exitEditMode(posterId, false).catch(() => {});
                }
            }
        };
        
        // Store handler reference on container for cleanup
        container._escapeHandler = escapeHandler;
        document.addEventListener('keydown', escapeHandler);
    }
    
    /**
     * Check if there are any unsaved changes in the container.
     * 
     * @type container: HTMLElement
     * @param container: Container element
     * @rtype: boolean
     * @return: True if there are changes, false otherwise
     */
    function checkForChanges(container) {
        if (!originalData) return false;
        
        // Check title
        const titleEl = container.querySelector('.expanded-event-title');
        if (titleEl && titleEl.contentEditable === 'true') {
            const newTitle = titleEl.textContent.trim();
            if (newTitle !== (originalData?.event?.title || '')) {
                return true;
            }
        }
        
        // Check description
        const descEl = container.querySelector('.expanded-event-description');
        if (descEl && descEl.contentEditable === 'true') {
            const newDesc = descEl.textContent.trim();
            if (newDesc !== (originalData?.event?.description || '')) {
                return true;
            }
        }
        
        // Check datetime
        const datetimeInput = container.querySelector('.edit-datetime-input');
        if (datetimeInput && datetimeInput.value) {
            const newDate = datetimeInput.value;
            const oldDate = originalData?.event?.event_datetime;
            if (newDate && (!oldDate || new Date(newDate).toISOString() !== new Date(oldDate).toISOString())) {
                return true;
            }
        }
        
        // Check venue
        const venueInput = container.querySelector('.edit-venue-autocomplete');
        if (venueInput) {
            const venueValue = venueInput.value.trim();
            const oldVenueName = originalData?.venue?.name || '';
            const oldVenueAddress = originalData?.venue?.google_places?.address || originalData?.event?.location || '';
            const oldVenueDisplay = oldVenueName && oldVenueAddress ? `${oldVenueName}, ${oldVenueAddress}` : (oldVenueName || oldVenueAddress);
            
            if (venueValue !== oldVenueDisplay) {
                return true;
            }
        }
        
        // Check performers
        const performersContainer = container.querySelector('.edit-performers-list');
        if (performersContainer) {
            const currentPerformerItems = Array.from(performersContainer.querySelectorAll('.edit-performer-item'));
            const originalPerformers = (originalData?.performers || []).map(p => p.name).sort();
            const currentPerformerNames = currentPerformerItems.map(item => {
                const performerDataStr = item.dataset.performerData;
                if (performerDataStr) {
                    try {
                        const performerData = JSON.parse(performerDataStr);
                        return performerData.name;
                    } catch (e) {
                        return item.dataset.performerName || '';
                    }
                }
                return item.dataset.performerName || '';
            }).filter(n => n).sort();
            
            if (originalPerformers.length !== currentPerformerNames.length ||
                !originalPerformers.every((name, idx) => name === currentPerformerNames[idx])) {
                return true;
            }
        }
        
        // Check pricing
        const priceMin = container.querySelector('.edit-price-min');
        const priceMax = container.querySelector('.edit-price-max');
        const priceFree = container.querySelector('.edit-free-checkbox');
        if (priceMin || priceMax || priceFree) {
            const newMin = priceMin && priceMin.value ? parseFloat(priceMin.value) : undefined;
            const newMax = priceMax && priceMax.value ? parseFloat(priceMax.value) : undefined;
            const newFree = priceFree ? priceFree.checked : false;
            const oldPricing = originalData?.event?.pricing || {};
            
            if (newMin !== oldPricing.min || newMax !== oldPricing.max || newFree !== (oldPricing.free || false)) {
                return true;
            }
        }
        
        // Check status flags
        const cancelledCheckbox = container.querySelector('.edit-cancelled-checkbox');
        if (cancelledCheckbox && cancelledCheckbox.checked !== (originalData?.event?.is_cancelled || false)) {
            return true;
        }
        const soldOutCheckbox = container.querySelector('.edit-soldout-checkbox');
        if (soldOutCheckbox && soldOutCheckbox.checked !== (originalData?.event?.is_sold_out || false)) {
            return true;
        }
        const postponedCheckbox = container.querySelector('.edit-postponed-checkbox');
        if (postponedCheckbox && postponedCheckbox.checked !== (originalData?.event?.is_postponed || false)) {
            return true;
        }
        
        // Check URLs
        const ticketingInput = container.querySelector('[data-field="ticketing-url"] input[type="url"]');
        if (ticketingInput) {
            const normalizedUrl = normalizeUrlForSave(ticketingInput.value);
            const oldUrl = normalizeUrlForSave(originalData?.event?.ticketing_url || '');
            if (normalizedUrl !== oldUrl) {
                return true;
            }
        }
        
        const eventPageInput = container.querySelector('[data-field="event-page-url"] input[type="url"]');
        if (eventPageInput) {
            const normalizedUrl = normalizeUrlForSave(eventPageInput.value);
            const oldUrl = normalizeUrlForSave(originalData?.event?.event_page_url || '');
            if (normalizedUrl !== oldUrl) {
                return true;
            }
        }
        
        return false;
    }
    
    /**
     * Exit edit mode.
     * 
     * @type posterId: string
     * @param posterId: Poster UUID
     * @type save: boolean
     * @param save: Whether to save changes
     */
    async function exitEditMode(posterId, save = false) {
        if (save) {
            await saveChanges(posterId);
        }
        
        editModeActive = false;
        currentPosterId = null;
        currentEventId = null;  // Clear event_id
        originalData = null;
        
        // Find container
        let container = document.querySelector('#mobile-event-overlay .mobile-overlay-content');
        if (!container) {
            const wrapper = document.querySelector(`[data-poster-id="${posterId}"]`);
            if (!wrapper) return;
            container = wrapper.querySelector('.poster-expansion-content') || 
                       wrapper.querySelector('.poster-expansion-container');
        }
        if (!container) return;
        
        container.classList.remove('edit-mode');
        
        // Restore share button
        const shareBtn = container.querySelector('.expanded-share-btn');
        if (shareBtn) {
            shareBtn.style.display = '';
        }
        
        // Restore hidden sections BEFORE removing edit containers
        // This prevents content from clearing out during refresh
        const artistsSection = container.querySelector('.expanded-artists-section');
        if (artistsSection) {
            artistsSection.style.display = '';
        }
        
        // Restore venue section if it was hidden
        const venueSection = container.querySelector('.expanded-venue-section');
        if (venueSection) {
            venueSection.style.display = '';
        }
        
        // Remove all edit-specific elements
        container.querySelectorAll('.new-field').forEach(el => el.remove());
        container.querySelectorAll('.cancel-edit-btn').forEach(el => el.remove());
        container.querySelectorAll('.edit-image-overlay').forEach(el => el.remove());
        container.querySelectorAll('.edit-status-container').forEach(el => el.remove());
        container.querySelectorAll('.edit-performers-container').forEach(el => el.remove());
        
        // Restore contenteditable elements
        container.querySelectorAll('[contenteditable="true"]').forEach(el => {
            el.contentEditable = 'false';
            el.classList.remove('editable-active');
        });
        
        // Restore input fields to display values
        container.querySelectorAll('.expanded-info-value.editing').forEach(el => {
            el.classList.remove('editing');
        });
        
        // Show hidden rows (like time field)
        container.querySelectorAll('.expanded-info-row').forEach(row => {
            row.style.display = '';
        });
        
        // Revert save button to edit button
        const saveBtn = container.querySelector('.save-btn');
        if (saveBtn) {
            saveBtn.textContent = 'EDIT';
            saveBtn.classList.remove('save-btn');
            saveBtn.classList.add('edit-event-btn');
        }
        
        // Remove escape key handler
        if (container._escapeHandler) {
            document.removeEventListener('keydown', container._escapeHandler);
            delete container._escapeHandler;
        }
        
        // If saved, refresh the card to show updated data
        // If cancelled, refresh to restore original display
        const eventExpander = window.EventExpander || window.eventExpander;
        if (eventExpander && eventExpander.refreshCard) {
            await eventExpander.refreshCard(posterId);
        }
    }
    
    /**
     * Format datetime for datetime-local input.
     * 
     * @type date: Date|string|null
     * @param date: Date object or ISO string
     * @rtype: string
     * @return: Formatted datetime string for input
     */
    function formatDateTimeForInput(date) {
        if (!date) return '';
        const d = date instanceof Date ? date : new Date(date);
        if (isNaN(d.getTime())) return '';
        const year = d.getFullYear();
        const month = String(d.getMonth() + 1).padStart(2, '0');
        const day = String(d.getDate()).padStart(2, '0');
        const hours = String(d.getHours()).padStart(2, '0');
        const minutes = String(d.getMinutes()).padStart(2, '0');
        return `${year}-${month}-${day}T${hours}:${minutes}`;
    }
    
    /**
     * Create input element for a field type.
     * 
     * @type type: string
     * @param type: Field type (datetime, price, url)
     * @type value: string
     * @param value: Initial value
     * @rtype: string
     * @return: HTML string for input element
     */
    function createInputForType(type, value) {
        switch(type) {
            case 'datetime':
                return `<input type="datetime-local" class="edit-input edit-datetime-input" value="${escapeHtml(value)}">`;
            case 'url':
                // Normalize URL for display (strip protocol for easier editing)
                const normalizedUrl = normalizeUrlForInput(value || '');
                return `<input type="url" class="edit-input" value="${escapeHtml(normalizedUrl)}" placeholder="example.com or https://example.com">`;
            case 'price':
                return `<div class="edit-price-container">
                    <input type="number" class="edit-input edit-price-min" placeholder="Min" value="${value?.min || ''}">
                    <input type="number" class="edit-input edit-price-max" placeholder="Max" value="${value?.max || ''}">
                    <label><input type="checkbox" class="edit-free-checkbox" ${value?.free ? 'checked' : ''}> Free entry</label>
                </div>`;
            default:
                return `<input type="text" class="edit-input" value="${escapeHtml(value)}">`;
        }
    }
    
    /**
     * Transform a single info row to editable.
     * 
     * @type row: HTMLElement
     * @param row: Row element
     * @type event: Object
     * @param event: Event data
     */
    function transformInfoRow(row, event) {
        const fieldType = row.dataset.field;
        const valueSpan = row.querySelector('.expanded-info-value');
        
        if (!valueSpan) return;
        
        // Remove field-empty placeholder if present
        const emptySpan = valueSpan.querySelector('.field-empty');
        if (emptySpan) {
            emptySpan.remove();
        }
        
        switch(fieldType) {
            case 'date':
            case 'time':
                // For date/time, combine into single datetime input
                if (fieldType === 'date') {
                    const dateInput = document.createElement('input');
                    dateInput.type = 'datetime-local';
                    dateInput.className = 'edit-input edit-datetime-input';
                    dateInput.value = formatDateTimeForInput(event.event_datetime);
                    valueSpan.innerHTML = '';
                    valueSpan.appendChild(dateInput);
                    valueSpan.classList.add('editing');
                } else {
                    // Time field - hide it, date field handles both
                    row.style.display = 'none';
                }
                break;
                
            case 'price':
                createPriceEditor(valueSpan, event.pricing);
                break;
                
            case 'ticketing-url':
            case 'event-page-url':
                const urlInput = document.createElement('input');
                urlInput.type = 'url';
                urlInput.className = 'edit-input';
                const currentValue = valueSpan.textContent.trim();
                // Normalize URL for display (validates before stripping protocol)
                urlInput.value = normalizeUrlForInput(currentValue);
                urlInput.placeholder = 'example.com or https://example.com';
                valueSpan.innerHTML = '';
                valueSpan.appendChild(urlInput);
                valueSpan.classList.add('editing');
                break;
                
            case 'event-type':
                // Extract event type tags - get all tag elements (now rendered as separate tags)
                const eventTypeTags = Array.from(valueSpan.querySelectorAll('.expanded-tag-event-type'))
                    .map(el => el.textContent.trim())
                    .filter(Boolean);
                createTagEditor(valueSpan, eventTypeTags, 'event-type');
                break;
                
            case 'genres':
                // Extract genre tags
                const genreTags = Array.from(valueSpan.querySelectorAll('.expanded-tag-genre'))
                    .map(el => el.textContent.trim())
                    .filter(Boolean);
                createTagEditor(valueSpan, genreTags, 'genres');
                break;
                
            case 'art-styles':
                // Extract art style tags
                const artTags = Array.from(valueSpan.querySelectorAll('.expanded-tag-art-style'))
                    .map(el => el.textContent.trim())
                    .filter(Boolean);
                createTagEditor(valueSpan, artTags, 'art-styles');
                break;
                
            default:
                // Text fields - use contenteditable
                valueSpan.contentEditable = 'true';
                valueSpan.classList.add('editable-active');
        }
    }
    
    /**
     * Create price editor inputs.
     * 
     * @type valueSpan: HTMLElement
     * @param valueSpan: Value span element
     * @type pricing: Object|null
     * @param pricing: Pricing data
     */
    function createPriceEditor(valueSpan, pricing) {
        const priceContainer = document.createElement('div');
        priceContainer.className = 'edit-price-container';
        
        const minInput = document.createElement('input');
        minInput.type = 'number';
        minInput.className = 'edit-input edit-price-min';
        minInput.placeholder = 'Min price';
        minInput.value = pricing?.min || '';
        priceContainer.appendChild(minInput);
        
        const maxInput = document.createElement('input');
        maxInput.type = 'number';
        maxInput.className = 'edit-input edit-price-max';
        maxInput.placeholder = 'Max price';
        maxInput.value = pricing?.max || '';
        priceContainer.appendChild(maxInput);
        
        const freeCheckbox = document.createElement('input');
        freeCheckbox.type = 'checkbox';
        freeCheckbox.className = 'edit-free-checkbox';
        freeCheckbox.checked = pricing?.free || false;
        const freeLabel = document.createElement('label');
        freeLabel.textContent = 'Free entry';
        freeLabel.insertBefore(freeCheckbox, freeLabel.firstChild);
        priceContainer.appendChild(freeLabel);
        
        valueSpan.innerHTML = '';
        valueSpan.appendChild(priceContainer);
        valueSpan.classList.add('editing');
    }
    
    /**
     * Create tag editor UI for event_type, genres, or art_styles.
     * 
     * @type valueSpan: HTMLElement
     * @param valueSpan: Value span element
     * @type tags: Array<string>
     * @param tags: Array of tag strings
     * @type fieldType: string
     * @param fieldType: Field type ('event-type', 'genres', 'art-styles')
     */
    function createTagEditor(valueSpan, tags, fieldType) {
        const container = document.createElement('div');
        container.className = 'edit-tag-container';
        container.dataset.fieldType = fieldType;
        
        // Create tag chips wrapper
        const tagsWrapper = document.createElement('div');
        tagsWrapper.className = 'edit-tags-wrapper';
        
        // Create chips for existing tags
        (tags || []).forEach(tag => {
            const chip = createTagChip(tag, tagsWrapper);
            tagsWrapper.appendChild(chip);
        });
        
        // Add input for new tags
        const addInput = document.createElement('input');
        addInput.type = 'text';
        addInput.className = 'edit-input edit-tag-input';
        addInput.placeholder = fieldType === 'event-type' ? 'Type event type...' : 'Add tag...';
        
        // For all tag types (event-type, genres, art-styles), show chips + input for adding
        container.appendChild(tagsWrapper);
        container.appendChild(addInput);
        
        addInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && addInput.value.trim()) {
                e.preventDefault();
                const chip = createTagChip(addInput.value.trim(), tagsWrapper);
                tagsWrapper.appendChild(chip);
                addInput.value = '';
            } else if (e.key === ',' && addInput.value.trim()) {
                e.preventDefault();
                // Split by comma and create tags for each part
                const parts = addInput.value.split(',').map(part => part.trim()).filter(Boolean);
                parts.forEach(part => {
                    const chip = createTagChip(part, tagsWrapper);
                    tagsWrapper.appendChild(chip);
                });
                addInput.value = '';
            }
        });
        
        valueSpan.innerHTML = '';
        valueSpan.appendChild(container);
        valueSpan.classList.add('editing');
    }
    
    /**
     * Create a single tag chip element.
     * 
     * @type text: string
     * @param text: Tag text
     * @type container: HTMLElement
     * @param container: Container element (for reference, not used)
     * @rtype: HTMLElement
     * @return: Tag chip element
     */
    function createTagChip(text, container) {
        const chip = document.createElement('span');
        chip.className = 'edit-tag-chip';
        chip.innerHTML = `${escapeHtml(text)} <button type="button" class="remove-tag">×</button>`;
        chip.querySelector('.remove-tag').onclick = () => chip.remove();
        return chip;
    }
    
    /**
     * Add missing field rows for data that doesn't exist yet.
     * 
     * @type container: HTMLElement
     * @param container: Container element
     * @type event: Object
     * @param event: Event data
     */
    function addMissingFieldRows(container, event) {
        const infoTable = container.querySelector('.expanded-info-table');
        if (!infoTable) return;
        
        const existingFields = new Set(
            Array.from(infoTable.querySelectorAll('[data-field]'))
                .map(el => el.dataset.field)
        );
        
        // Note: date and time are already rendered, so we don't need to add them
        // We only add fields that might be missing
        const fieldsToAdd = [
            { field: 'ticketing-url', label: 'TICKETING', type: 'url', value: event.ticketing_url || '' },
            { field: 'event-page-url', label: 'EVENT PAGE', type: 'url', value: event.event_page_url || '' }
        ];
        
        fieldsToAdd.forEach(({ field, label, type, value }) => {
            if (!existingFields.has(field)) {
                const row = document.createElement('div');
                row.className = 'expanded-info-row new-field';
                row.dataset.field = field;
                row.innerHTML = `
                    <span class="expanded-info-label">${label}</span>
                    <span class="expanded-info-value editing">
                        ${createInputForType(type, value)}
                    </span>
                `;
                infoTable.appendChild(row);
            }
        });
    }
    
    /**
     * Add status checkboxes.
     * 
     * @type container: HTMLElement
     * @param container: Container element
     * @type event: Object
     * @param event: Event data
     */
    function addStatusCheckboxes(container, event) {
        const infoTable = container.querySelector('.expanded-info-table');
        if (!infoTable) return;
        
        const statusContainer = document.createElement('div');
        statusContainer.className = 'edit-status-container status-checkboxes';
        
        const cancelledCheckbox = document.createElement('input');
        cancelledCheckbox.type = 'checkbox';
        cancelledCheckbox.className = 'edit-cancelled-checkbox';
        cancelledCheckbox.id = `edit-cancelled-${currentPosterId}`;
        cancelledCheckbox.checked = event.is_cancelled || false;
        const cancelledLabel = document.createElement('label');
        cancelledLabel.htmlFor = cancelledCheckbox.id;
        cancelledLabel.textContent = 'Cancelled';
        statusContainer.appendChild(cancelledCheckbox);
        statusContainer.appendChild(cancelledLabel);
        
        const soldOutCheckbox = document.createElement('input');
        soldOutCheckbox.type = 'checkbox';
        soldOutCheckbox.className = 'edit-soldout-checkbox';
        soldOutCheckbox.id = `edit-soldout-${currentPosterId}`;
        soldOutCheckbox.checked = event.is_sold_out || false;
        const soldOutLabel = document.createElement('label');
        soldOutLabel.htmlFor = soldOutCheckbox.id;
        soldOutLabel.textContent = 'Sold Out';
        statusContainer.appendChild(soldOutCheckbox);
        statusContainer.appendChild(soldOutLabel);
        
        const postponedCheckbox = document.createElement('input');
        postponedCheckbox.type = 'checkbox';
        postponedCheckbox.className = 'edit-postponed-checkbox';
        postponedCheckbox.id = `edit-postponed-${currentPosterId}`;
        postponedCheckbox.checked = event.is_postponed || false;
        const postponedLabel = document.createElement('label');
        postponedLabel.htmlFor = postponedCheckbox.id;
        postponedLabel.textContent = 'Postponed';
        statusContainer.appendChild(postponedCheckbox);
        statusContainer.appendChild(postponedLabel);
        
        infoTable.appendChild(statusContainer);
    }
    
    /**
     * Transform venue section to editable with Google Places autocomplete.
     * 
     * @type container: HTMLElement
     * @param container: Container element
     * @type venue: Object|null
     * @param venue: Venue data
     * @type event: Object
     * @param event: Event data
     */
    function transformVenueSection(container, venue, event) {
        const venueSection = container.querySelector('.expanded-venue-section');
        
        // Determine initial value
        // Avoid concatenating name + address if name already contains the address
        let initialValue = '';
        if (venue?.name && venue?.google_places?.address) {
            // Check if venue name already contains the address (common with Google Places data)
            const addressLower = venue.google_places.address.toLowerCase();
            const nameLower = venue.name.toLowerCase();
            // Extract street name from address (first part before comma) to check if it's in the name
            const addressStreet = addressLower.split(',')[0].trim();
            
            if (nameLower.includes(addressStreet) && addressStreet.length > 5) {
                // Name already contains address, just use the name
                initialValue = venue.name;
            } else {
                // Name doesn't contain address, concatenate them
                initialValue = `${venue.name}, ${venue.google_places.address}`;
            }
        } else if (venue?.name) {
            initialValue = venue.name;
        } else if (venue?.google_places?.address) {
            initialValue = venue.google_places.address;
        } else if (event.location) {
            initialValue = event.location;
        }
        
        if (!venueSection) {
            // Create venue section if it doesn't exist
            const infoTable = container.querySelector('.expanded-info-table');
            if (infoTable) {
                const newVenueSection = document.createElement('div');
                newVenueSection.className = 'expanded-venue-section new-field';
                newVenueSection.innerHTML = `
                    <span class="expanded-section-header">[ VENUE ]</span>
                    <div class="expanded-venue-info">
                        <input type="text" class="edit-input edit-venue-autocomplete" placeholder="Search for venue..." value="${escapeHtml(initialValue)}">
                    </div>
                `;
                infoTable.insertAdjacentElement('afterend', newVenueSection);
                
                // Initialize autocomplete on the new input - wait for DOM to settle
                const venueInput = newVenueSection.querySelector('.edit-venue-autocomplete');
                if (venueInput) {
                    // Use setTimeout to ensure DOM is ready and input is visible
                    setTimeout(() => {
                        initializeVenueAutocomplete(venueInput);
                    }, 100);
                }
            }
            return;
        }
        
        // Hide venue name display when editing (to avoid duplication)
        const venueName = venueSection.querySelector('.expanded-venue-name');
        if (venueName) {
            venueName.style.display = 'none';
        }
        
        // Hide venue description if present
        const venueDescription = venueSection.querySelector('.expanded-venue-description');
        if (venueDescription) {
            venueDescription.style.display = 'none';
        }
        
        // Replace venue section content with single autocomplete input
        const venueInfo = venueSection.querySelector('.expanded-venue-info');
        if (venueInfo) {
            const venueInput = document.createElement('input');
            venueInput.type = 'text';
            venueInput.className = 'edit-input edit-venue-autocomplete';
            venueInput.value = initialValue;
            venueInput.placeholder = 'Search for venue...';
            
            venueInfo.innerHTML = '';
            venueInfo.appendChild(venueInput);
            
            // Initialize Google Places Autocomplete - wait for DOM to settle
            setTimeout(() => {
                initializeVenueAutocomplete(venueInput);
            }, 100);
        }
    }
    
    /**
     * Wait for Google Places API to load with retry logic.
     * 
     * @type maxAttempts: number
     * @param maxAttempts: Maximum number of retry attempts (default: 10)
     * @type initialDelay: number
     * @param initialDelay: Initial delay in ms (default: 100)
     * @type maxDelay: number
     * @param maxDelay: Maximum delay between retries in ms (default: 1000)
     * @rtype: Promise<boolean>
     * @return: True if API is available, false if timeout exceeded
     */
    function waitForGooglePlacesAPI(maxAttempts = 10, initialDelay = 100, maxDelay = 1000) {
        return new Promise((resolve) => {
            let attempts = 0;
            let currentDelay = initialDelay;
            
            const checkAPI = () => {
                attempts++;
                
                if (window.google && window.google.maps && window.google.maps.places) {
                    resolve(true);
                    return;
                }
                
                if (attempts >= maxAttempts) {
                    console.error('Google Places API failed to load after', attempts, 'attempts');
                    resolve(false);
                    return;
                }
                
                // Exponential backoff with max cap
                currentDelay = Math.min(currentDelay * 1.5, maxDelay);
                setTimeout(checkAPI, currentDelay);
            };
            
            checkAPI();
        });
    }
    
    /**
     * Initialize Google Places Autocomplete on venue input with robust error handling.
     * 
     * @type input: HTMLInputElement
     * @param input: Input element
     */
    async function initializeVenueAutocomplete(input) {
        // Ensure input is in the DOM
        if (!input.isConnected) {
            console.warn('Venue input not in DOM, cannot initialize autocomplete');
            return;
        }
        
        // Wait for input to become visible (retry up to 10 times with 100ms delay)
        // This handles cases where the element is being rendered or is in a collapsible section
        let attempts = 0;
        const maxAttempts = 10;
        while (input.offsetParent === null && attempts < maxAttempts) {
            await new Promise(resolve => setTimeout(resolve, 100));
            attempts++;
        }
        
        // If still not visible after retries, log warning but continue
        // (element might be in a collapsible section that will be expanded later)
        if (input.offsetParent === null) {
            console.warn('Venue input not visible after retries, attempting to initialize autocomplete anyway');
        }
        
        // Wait for Google Places API to load
        const apiAvailable = await waitForGooglePlacesAPI();
        
        if (!apiAvailable) {
            console.error('Google Places API not available - autocomplete disabled');
            showVenueAutocompleteError(input, 'Venue autocomplete unavailable. You can still type the venue name manually.');
            return;
        }
        
        try {
            const autocomplete = new google.maps.places.Autocomplete(input, {
                types: ['establishment'],
                componentRestrictions: { country: 'nl' },
                fields: ['place_id', 'name', 'formatted_address', 'geometry']
            });
            
            autocomplete.addListener('place_changed', () => {
                const place = autocomplete.getPlace();
                if (place.place_id) {
                    input.dataset.placeId = place.place_id;
                    input.dataset.placeName = place.name || '';
                    input.dataset.placeAddress = place.formatted_address || '';
                    console.log('Place selected:', place.name, place.formatted_address);
                    
                    // Clear any error message on successful selection
                    clearVenueAutocompleteError(input);
                }
            });
            
            // Clear any error message on successful initialization
            clearVenueAutocompleteError(input);
            console.log('✅ Google Places Autocomplete initialized for venue input');
        } catch (error) {
            console.error('❌ Error initializing Google Places Autocomplete:', error);
            showVenueAutocompleteError(input, 'Failed to initialize venue autocomplete. You can still type the venue name manually.');
        }
    }
    
    /**
     * Show error message for venue autocomplete failure.
     * 
     * @type input: HTMLInputElement
     * @param input: Input element
     * @type message: string
     * @param message: Error message to display
     */
    function showVenueAutocompleteError(input, message) {
        // Remove any existing error message
        clearVenueAutocompleteError(input);
        
        // Create error message element
        const errorEl = document.createElement('div');
        errorEl.className = 'venue-autocomplete-error';
        errorEl.style.cssText = 'font-size: 0.85em; color: var(--accent-yellow, #ffd700); margin-top: 0.5em; padding: 0.5em; background: rgba(255, 215, 0, 0.1); border-left: 2px solid var(--accent-yellow, #ffd700);';
        errorEl.textContent = `⚠️ ${message}`;
        
        // Insert after input or its parent container
        const container = input.parentElement;
        if (container) {
            container.appendChild(errorEl);
        } else {
            input.insertAdjacentElement('afterend', errorEl);
        }
    }
    
    /**
     * Clear error message for venue autocomplete.
     * 
     * @type input: HTMLInputElement
     * @param input: Input element
     */
    function clearVenueAutocompleteError(input) {
        const container = input.parentElement;
        if (container) {
            const errorEl = container.querySelector('.venue-autocomplete-error');
            if (errorEl) {
                errorEl.remove();
            }
        }
    }
    
    /**
     * Show inline validation error for performer name field.
     * 
     * @type input: HTMLInputElement
     * @param input: Input element
     * @type message: string
     * @param message: Error message to display
     */
    function showPerformerNameError(input, message) {
        // Remove any existing error message
        clearPerformerNameError(input);
        
        // Create error message element
        const errorEl = document.createElement('div');
        errorEl.className = 'performer-name-error';
        errorEl.style.cssText = 'font-size: 0.85em; color: var(--accent-yellow, #ffd700); margin-top: 0.25em; padding: 0.25em 0.5em; background: rgba(255, 215, 0, 0.1); border-left: 2px solid var(--accent-yellow, #ffd700);';
        errorEl.textContent = `⚠️ ${message}`;
        
        // Insert after input's parent container
        const container = input.closest('.performer-editor-field');
        if (container) {
            container.appendChild(errorEl);
        } else {
            input.insertAdjacentElement('afterend', errorEl);
        }
    }
    
    /**
     * Clear inline validation error for performer name field.
     * 
     * @type input: HTMLInputElement
     * @param input: Input element
     */
    function clearPerformerNameError(input) {
        const container = input.closest('.performer-editor-field');
        if (container) {
            const errorEl = container.querySelector('.performer-name-error');
            if (errorEl) {
                errorEl.remove();
            }
        }
    }
    
    /**
     * Create performer editor component.
     * 
     * @type existingData: Object|null
     * @param existingData: Existing performer data
     * @rtype: HTMLElement
     * @return: Performer editor element
     */
    function createPerformerEditor(existingData = null) {
        const editor = document.createElement('div');
        editor.className = 'performer-editor';
        editor.dataset.isEditing = existingData ? 'true' : 'false';
        
        // Store entity_id if available to handle name changes correctly
        if (existingData?.entity_id) {
            editor.dataset.entityId = existingData.entity_id;
        }
        
        const nameValue = existingData?.name || '';
        const typeValue = existingData?.entity_type || 'Performer';
        const descValue = existingData?.description || '';
        const instagramValue = existingData?.social_media?.instagram?.url || existingData?.social_media?.instagram || '';
        const facebookValue = existingData?.social_media?.facebook?.url || existingData?.social_media?.facebook || '';
        const websiteValue = existingData?.social_media?.website?.url || existingData?.social_media?.website || '';
        // Normalize Spotify URL for display (convert embed URLs to regular URLs)
        const rawSpotifyValue = existingData?.spotify?.url || '';
        const spotifyValue = rawSpotifyValue ? normalizeSpotifyUrl(rawSpotifyValue) || rawSpotifyValue : '';
        
        editor.innerHTML = `
            <div class="performer-editor-header">
                <h4>${existingData ? 'Edit Performer' : 'Add Performer'}</h4>
                <button type="button" class="btn-close-performer-editor">×</button>
            </div>
            <div class="performer-editor-field">
                <label>Name *</label>
                <input type="text" class="edit-input performer-name" value="${escapeHtml(nameValue)}" required>
            </div>
            <div class="performer-editor-field">
                <label>Type</label>
                <select class="edit-input performer-type">
                    <option value="Musician" ${typeValue === 'Musician' ? 'selected' : ''}>Musician</option>
                    <option value="DJ" ${typeValue === 'DJ' ? 'selected' : ''}>DJ</option>
                    <option value="Band" ${typeValue === 'Band' ? 'selected' : ''}>Band</option>
                    <option value="Performer" ${typeValue === 'Performer' ? 'selected' : ''}>Performer</option>
                </select>
            </div>
            <div class="performer-editor-field">
                <label>Description</label>
                <textarea class="edit-input performer-description" rows="4">${escapeHtml(descValue)}</textarea>
            </div>
            <div class="performer-editor-section">
                <label>Social Media</label>
                <input type="url" class="edit-input performer-instagram" placeholder="Instagram URL" value="${escapeHtml(instagramValue)}">
                <input type="url" class="edit-input performer-facebook" placeholder="Facebook URL" value="${escapeHtml(facebookValue)}">
                <input type="url" class="edit-input performer-website" placeholder="Website URL" value="${escapeHtml(websiteValue)}">
            </div>
            <div class="performer-editor-field">
                <label>Spotify URL (for embed)</label>
                <input type="url" class="edit-input performer-spotify" placeholder="https://open.spotify.com/artist/... or embed URL" value="${escapeHtml(spotifyValue)}">
                <small class="spotify-url-hint field-hint" style="display: block; margin-top: 0.25em; color: #888; font-size: 0.85em;">Accepts regular or embed URLs - will be converted automatically</small>
            </div>
            <div class="performer-editor-actions">
                <button type="button" class="btn save-performer-btn">Save</button>
                <button type="button" class="btn cancel-performer-btn">Cancel</button>
            </div>
        `;
        
        // Add real-time feedback for Spotify URL input
        const spotifyInput = editor.querySelector('.performer-spotify');
        const spotifyHint = editor.querySelector('.spotify-url-hint');
        
        if (spotifyInput && spotifyHint) {
            spotifyInput.addEventListener('input', () => {
                const value = spotifyInput.value.trim();
                if (!value) {
                    spotifyHint.textContent = 'Accepts regular URL, embed URL, or iframe HTML - will be converted automatically';
                    spotifyHint.style.color = '#888';
                    return;
                }
                
                // Check if it's a valid Spotify URL (handles iframe HTML too)
                const normalized = normalizeSpotifyUrl(value);
                if (normalized) {
                    // Extract type from normalized URL
                    const typeMatch = normalized.match(/open\.spotify\.com\/(artist|track|album|playlist)\//);
                    const type = typeMatch ? typeMatch[1] : 'content';
                    const isIframe = value.includes('<iframe') || value.includes('src=');
                    const sourceHint = isIframe ? ' (extracted from iframe)' : '';
                    spotifyHint.textContent = `✓ Valid Spotify ${type} URL${sourceHint} - will be embedded`;
                    spotifyHint.style.color = '#4caf50';
                } else {
                    spotifyHint.textContent = '⚠ Invalid Spotify URL format - paste URL or iframe HTML';
                    spotifyHint.style.color = '#f44336';
                }
            });
            
            // Trigger on load if there's already a value
            if (spotifyValue) {
                spotifyInput.dispatchEvent(new Event('input'));
            }
        }
        
        return editor;
    }
    
    /**
     * Transform performers section to editable with rich editing.
     * 
     * @type container: HTMLElement
     * @param container: Container element
     * @type performers: Array
     * @param performers: Performers array
     */
    function transformPerformersSection(container, performers) {
        const performersSection = container.querySelector('.expanded-artists-section');
        const performersContainer = document.createElement('div');
        performersContainer.className = 'edit-performers-container';
        
        const performersList = document.createElement('div');
        performersList.className = 'edit-performers-list';
        
        // Show existing performers with edit/remove buttons
        (performers || []).forEach(p => {
            const performerItem = document.createElement('div');
            performerItem.className = 'edit-performer-item';
            performerItem.dataset.performerId = p.entity_id || '';
            performerItem.dataset.performerName = p.name || '';
            
            const performerTag = document.createElement('span');
            performerTag.className = 'edit-performer-tag';
            performerTag.innerHTML = `
                ${escapeHtml(p.name)}
                <button type="button" class="edit-performer-btn" data-performer-id="${p.entity_id || ''}">✎</button>
                <button type="button" class="remove-performer" data-name="${escapeHtml(p.name)}">×</button>
            `;
            performerItem.appendChild(performerTag);
            performersList.appendChild(performerItem);
        });
        
        // Add performer button
        const addContainer = document.createElement('div');
        addContainer.className = 'add-performer-container';
        const addBtn = document.createElement('button');
        addBtn.type = 'button';
        addBtn.className = 'btn add-performer-btn';
        addBtn.textContent = '+ Add Performer';
        
        addBtn.onclick = () => {
            const editor = createPerformerEditor();
            addContainer.replaceWith(editor);
            
            // Wire up editor buttons
            const saveBtn = editor.querySelector('.save-performer-btn');
            const cancelBtn = editor.querySelector('.cancel-performer-btn');
            const closeBtn = editor.querySelector('.btn-close-performer-editor');
            const nameInput = editor.querySelector('.performer-name');
            
            // Clear error when user starts typing
            nameInput.addEventListener('input', () => {
                nameInput.classList.remove('error');
                clearPerformerNameError(nameInput);
            });
            
            const closeEditor = () => {
                editor.replaceWith(addContainer);
            };
            
            saveBtn.onclick = () => {
                const nameInput = editor.querySelector('.performer-name');
                const name = nameInput.value.trim();
                if (!name) {
                    // Show inline validation error
                    nameInput.classList.add('error');
                    showPerformerNameError(nameInput, 'Performer name is required');
                    nameInput.focus();
                    return;
                }
                
                // Clear any existing error
                nameInput.classList.remove('error');
                clearPerformerNameError(nameInput);
                
                // Normalize Spotify URL (convert embed URLs to regular URLs)
                const spotifyInput = editor.querySelector('.performer-spotify').value.trim();
                const normalizedSpotifyUrl = spotifyInput ? normalizeSpotifyUrl(spotifyInput) : null;
                
                const performerData = {
                    name: name,
                    entity_id: editor.dataset.entityId || null,
                    entity_type: editor.querySelector('.performer-type').value,
                    description: editor.querySelector('.performer-description').value.trim() || null,
                    instagram_url: editor.querySelector('.performer-instagram').value.trim() || null,
                    facebook_url: editor.querySelector('.performer-facebook').value.trim() || null,
                    website_url: editor.querySelector('.performer-website').value.trim() || null,
                    spotify_url: normalizedSpotifyUrl
                };
                
                // Store performer data in a hidden element for later collection
                const performerItem = document.createElement('div');
                performerItem.className = 'edit-performer-item';
                performerItem.dataset.performerData = JSON.stringify(performerData);
                performerItem.innerHTML = `
                    <span class="edit-performer-tag">
                        ${escapeHtml(performerData.name)}
                        <button type="button" class="edit-performer-btn">✎</button>
                        <button type="button" class="remove-performer">×</button>
                    </span>
                `;
                
                // Wire up edit and remove buttons
                performerItem.querySelector('.edit-performer-btn').onclick = () => {
                    const editor = createPerformerEditor(performerData);
                    performerItem.replaceWith(editor);
                    wireUpPerformerEditor(editor, performerItem);
                };
                performerItem.querySelector('.remove-performer').onclick = () => {
                    performerItem.remove();
                };
                
                performersList.appendChild(performerItem);
                editor.replaceWith(addContainer);
            };
            
            cancelBtn.onclick = closeEditor;
            closeBtn.onclick = closeEditor;
        };
        
        addContainer.appendChild(addBtn);
        performersContainer.appendChild(performersList);
        performersContainer.appendChild(addContainer);
        
        // Insert before artists section or at end of info table
        if (performersSection) {
            performersSection.parentNode.insertBefore(performersContainer, performersSection);
            performersSection.style.display = 'none';
        } else {
            const infoTable = container.querySelector('.expanded-info-table');
            if (infoTable) {
                infoTable.appendChild(performersContainer);
            }
        }
        
        // Wire up existing edit and remove buttons
        performersList.querySelectorAll('.edit-performer-btn').forEach(btn => {
            btn.onclick = () => {
                const performerItem = btn.closest('.edit-performer-item');
                const performerName = performerItem.dataset.performerName;
                // Find performer data from original performers array
                const performerData = (performers || []).find(p => p.name === performerName);
                if (performerData) {
                    const editor = createPerformerEditor(performerData);
                    performerItem.replaceWith(editor);
                    wireUpPerformerEditor(editor, performerItem);
                }
            };
        });
        
        performersList.querySelectorAll('.remove-performer').forEach(btn => {
            btn.onclick = () => {
                btn.closest('.edit-performer-item').remove();
            };
        });
    }
    
    /**
     * Wire up performer editor buttons.
     * 
     * @type editor: HTMLElement
     * @param editor: Editor element
     * @type originalItem: HTMLElement
     * @param originalItem: Original performer item to replace
     */
    function wireUpPerformerEditor(editor, originalItem) {
        const saveBtn = editor.querySelector('.save-performer-btn');
        const cancelBtn = editor.querySelector('.cancel-performer-btn');
        const closeBtn = editor.querySelector('.btn-close-performer-editor');
        const nameInput = editor.querySelector('.performer-name');
        
        // Clear error when user starts typing
        nameInput.addEventListener('input', () => {
            nameInput.classList.remove('error');
            clearPerformerNameError(nameInput);
        });
        
        const closeEditor = () => {
            editor.replaceWith(originalItem);
        };
        
        saveBtn.onclick = () => {
            const nameInput = editor.querySelector('.performer-name');
            const name = nameInput.value.trim();
            if (!name) {
                // Show inline validation error
                nameInput.classList.add('error');
                showPerformerNameError(nameInput, 'Performer name is required');
                nameInput.focus();
                return;
            }
            
            // Clear any existing error
            nameInput.classList.remove('error');
            clearPerformerNameError(nameInput);
            
            // Normalize Spotify URL (convert embed URLs to regular URLs)
            const spotifyInput = editor.querySelector('.performer-spotify').value.trim();
            const normalizedSpotifyUrl = spotifyInput ? normalizeSpotifyUrl(spotifyInput) : null;
            
            const performerData = {
                name: name,
                entity_id: editor.dataset.entityId || null,
                entity_type: editor.querySelector('.performer-type').value,
                description: editor.querySelector('.performer-description').value.trim() || null,
                instagram_url: editor.querySelector('.performer-instagram').value.trim() || null,
                facebook_url: editor.querySelector('.performer-facebook').value.trim() || null,
                website_url: editor.querySelector('.performer-website').value.trim() || null,
                spotify_url: normalizedSpotifyUrl
            };
            
            originalItem.dataset.performerData = JSON.stringify(performerData);
            originalItem.querySelector('.edit-performer-tag').innerHTML = `
                ${escapeHtml(performerData.name)}
                <button type="button" class="edit-performer-btn">✎</button>
                <button type="button" class="remove-performer">×</button>
            `;
            
            // Re-wire buttons
            originalItem.querySelector('.edit-performer-btn').onclick = () => {
                const editor = createPerformerEditor(performerData);
                originalItem.replaceWith(editor);
                wireUpPerformerEditor(editor, originalItem);
            };
            originalItem.querySelector('.remove-performer').onclick = () => {
                originalItem.remove();
            };
            
            editor.replaceWith(originalItem);
        };
        
        cancelBtn.onclick = closeEditor;
        closeBtn.onclick = closeEditor;
    }
    
    /**
     * Add cancel button next to save button.
     * 
     * @type container: HTMLElement
     * @param container: Container element
     */
    function addCancelButton(container) {
        const saveBtn = container.querySelector('.save-btn');
        if (saveBtn && !container.querySelector('.cancel-edit-btn')) {
            const cancelBtn = document.createElement('button');
            cancelBtn.className = 'btn btn--secondary cancel-edit-btn';
            cancelBtn.textContent = 'CANCEL';
            cancelBtn.onclick = async (e) => {
                e.stopPropagation();
                e.preventDefault();
                
                // Check if there are changes before canceling
                const hasChanges = checkForChanges(container);
                
                if (hasChanges) {
                    // Show confirmation modal
                    if (window.CancelConfirmModal && window.CancelConfirmModal.show) {
                        if (await window.CancelConfirmModal.show()) {
                            await exitEditMode(currentPosterId, false); // false = don't save
                        }
                    } else {
                        // Fallback to confirm if modal not loaded
                        if (confirm('You have unsaved changes. Are you sure you want to cancel? All changes will be lost.')) {
                            await exitEditMode(currentPosterId, false);
                        }
                    }
                } else {
                    // No changes, just exit
                    await exitEditMode(currentPosterId, false);
                }
            };
            saveBtn.insertAdjacentElement('afterend', cancelBtn);
        }
    }
    
    /**
     * Transform container to edit mode with input fields.
     * 
     * @type container: HTMLElement
     * @param container: Container element
     * @type eventData: Object
     * @param eventData: Event data
     */
    function transformToEditMode(container, eventData) {
        const { event, venue, performers } = eventData;
        
        // Title - use contenteditable for inline editing
        const titleEl = container.querySelector('.expanded-event-title');
        if (titleEl) {
            titleEl.contentEditable = 'true';
            titleEl.classList.add('editable-active');
            titleEl.dataset.originalValue = titleEl.textContent;
        }
        
        // Description - use contenteditable
        const descEl = container.querySelector('.expanded-event-description');
        if (descEl) {
            descEl.contentEditable = 'true';
            descEl.classList.add('editable-active');
        } else {
            // Create placeholder for missing description
            const titleContainer = container.querySelector('.expanded-event-title');
            if (titleContainer) {
                const descPlaceholder = document.createElement('div');
                descPlaceholder.className = 'expanded-event-description editable-active new-field';
                descPlaceholder.contentEditable = 'true';
                descPlaceholder.dataset.placeholder = 'Add description...';
                titleContainer.insertAdjacentElement('afterend', descPlaceholder);
            }
        }
        
        // Transform ALL info rows - use querySelectorAll, not querySelector!
        const allRows = container.querySelectorAll('.expanded-info-row[data-field]');
        allRows.forEach(row => {
            transformInfoRow(row, event);
        });
        
        // Add missing field rows (for data that doesn't exist yet)
        addMissingFieldRows(container, event);
        
        // Status checkboxes (cancelled, sold out, postponed)
        addStatusCheckboxes(container, event);
        
        // Venue editing
        transformVenueSection(container, venue, event);
        
        // Performers editing
        transformPerformersSection(container, performers);
        
        // Image replacement overlay
        const posterWrapper = container.closest('[data-poster-id]');
        const posterImg = posterWrapper?.querySelector('.poster-image img, .poster-thumbnail img');
        if (posterImg) {
            const imageOverlay = document.createElement('div');
            imageOverlay.className = 'edit-image-overlay';
            imageOverlay.innerHTML = `
                <button type="button" class="btn replace-image-btn">REPLACE IMAGE</button>
                <input type="file" class="replace-image-input" accept="image/*" style="display: none;">
            `;
            posterImg.parentNode.style.position = 'relative';
            posterImg.parentNode.appendChild(imageOverlay);
            
            const fileInput = imageOverlay.querySelector('.replace-image-input');
            const replaceBtn = imageOverlay.querySelector('.replace-image-btn');
            replaceBtn.onclick = () => fileInput.click();
            fileInput.onchange = (e) => {
                if (e.target.files && e.target.files[0]) {
                    replaceImage(currentPosterId, e.target.files[0]);
                }
            };
        }
        
        // Cancel button is added in enterEditMode after save button is created
    }
    
    /**
     * Transform container back to display mode.
     * 
     * @type container: HTMLElement
     * @param container: Container element
     */
    function transformToDisplayMode(container) {
        // Hide edit inputs, show display elements
        container.querySelectorAll('.edit-input').forEach(input => {
            input.style.display = 'none';
        });
        container.querySelectorAll('.expanded-info-value, .expanded-event-title, .expanded-event-description, .expanded-venue-name, .expanded-venue-description, .expanded-venue-info').forEach(el => {
            el.style.display = '';
        });
        
        // Remove edit overlays
        container.querySelectorAll('.edit-image-overlay, .edit-status-container, .edit-price-container, .edit-performers-container').forEach(el => {
            el.remove();
        });
        
        // Revert save button to edit button
        const saveBtn = container.querySelector('.save-btn');
        if (saveBtn) {
            saveBtn.textContent = 'EDIT';
            saveBtn.classList.remove('save-btn');
            saveBtn.classList.add('edit-event-btn');
        }
    }
    
    /**
     * Save changes to the server.
     * 
     * @type posterId: string
     * @param posterId: Poster UUID
     */
    async function saveChanges(posterId) {
        // Find container - check mobile overlay first
        let container = document.querySelector('#mobile-event-overlay .mobile-overlay-content');
        
        if (!container) {
            const wrapper = document.querySelector(`[data-poster-id="${posterId}"]`);
            if (!wrapper) return;
            container = wrapper.querySelector('.poster-expansion-content') || 
                       wrapper.querySelector('.poster-expansion-container');
        }
        
        if (!container) return;
        
        // Collect all edited values
        const updates = {};
        
        // Title - from contenteditable
        const titleEl = container.querySelector('.expanded-event-title');
        if (titleEl && titleEl.contentEditable === 'true') {
            const newTitle = titleEl.textContent.trim();
            if (newTitle !== (originalData?.event?.title || '')) {
                updates.title = newTitle;
            }
        }
        
        // Description - from contenteditable
        const descEl = container.querySelector('.expanded-event-description');
        if (descEl && descEl.contentEditable === 'true') {
            const newDesc = descEl.textContent.trim();
            if (newDesc !== (originalData?.event?.description || '')) {
                updates.description = newDesc || null;
            }
        }
        
        // Date/Time - from datetime-local input
        const datetimeInput = container.querySelector('.edit-datetime-input');
        if (datetimeInput && datetimeInput.value) {
            const newDate = datetimeInput.value;
            const oldDate = originalData?.event?.event_datetime;
            if (newDate && (!oldDate || new Date(newDate).toISOString() !== new Date(oldDate).toISOString())) {
                updates.event_datetime = new Date(newDate).toISOString();
            }
        }
        
        // Price - from price inputs (only if changed)
        const priceMin = container.querySelector('.edit-price-min');
        const priceMax = container.querySelector('.edit-price-max');
        const priceFree = container.querySelector('.edit-free-checkbox');
        if (priceMin || priceMax || priceFree) {
            const oldPricing = originalData?.event?.pricing || {};
            const newMin = priceMin && priceMin.value ? parseFloat(priceMin.value) : undefined;
            const newMax = priceMax && priceMax.value ? parseFloat(priceMax.value) : undefined;
            const newFree = priceFree ? priceFree.checked : false;
            
            // Compare with original values
            const minChanged = newMin !== (oldPricing.min ?? undefined);
            const maxChanged = newMax !== (oldPricing.max ?? undefined);
            const freeChanged = newFree !== (oldPricing.free || false);
            
            if (minChanged || maxChanged || freeChanged) {
                updates.pricing = {
                    min: newMin,
                    max: newMax,
                    free: newFree,
                    currency: oldPricing.currency || 'EUR'
                };
            }
        }
        
        // Event Type - from tag editor (comma-separated tags)
        const eventTypeRow = container.querySelector('[data-field="event-type"]');
        if (eventTypeRow) {
            const chips = Array.from(eventTypeRow.querySelectorAll('.edit-tag-chip'))
                .map(chip => chip.textContent.replace('×', '').trim())
                .filter(Boolean);
            const oldEventTypes = (originalData?.vision_context?.event_type || '')
                .split(',')
                .map(t => t.trim().toLowerCase())
                .filter(Boolean);
            const newEventTypes = chips.map(t => t.toLowerCase());
            // Compare sorted arrays
            if (JSON.stringify(newEventTypes.sort()) !== JSON.stringify([...oldEventTypes].sort())) {
                // Join tags with comma and space for display
                updates.event_type = chips.join(', ');
            }
        }
        
        // Genres - from tag editor
        const genresRow = container.querySelector('[data-field="genres"]');
        if (genresRow) {
            const chips = Array.from(genresRow.querySelectorAll('.edit-tag-chip'))
                .map(chip => chip.textContent.replace('×', '').trim())
                .filter(Boolean);
            const oldGenres = originalData?.vision_context?.genre_hints || [];
            // Compare sorted arrays
            if (JSON.stringify(chips.sort()) !== JSON.stringify([...oldGenres].sort())) {
                updates.genres = chips;
            }
        }
        
        // Art Styles - from tag editor
        const artStylesRow = container.querySelector('[data-field="art-styles"]');
        if (artStylesRow) {
            const chips = Array.from(artStylesRow.querySelectorAll('.edit-tag-chip'))
                .map(chip => chip.textContent.replace('×', '').trim())
                .filter(Boolean);
            const oldStyles = originalData?.vision_context?.art_style_tags || [];
            // Compare sorted arrays
            if (JSON.stringify(chips.sort()) !== JSON.stringify([...oldStyles].sort())) {
                updates.art_styles = chips;
            }
        }
        
        // Venue - from autocomplete input
        // Only send venue updates if user explicitly selected from autocomplete (has placeId)
        // This prevents false positives from formatting differences in the display string
        // If user types manually without selecting from autocomplete, we require placeId to be set
        // to ensure we have proper venue data (name + address separated)
        const venueInput = container.querySelector('.edit-venue-autocomplete');
        if (venueInput && venueInput.dataset.placeId) {
            // User selected a venue from autocomplete - this is a real change
            // placeId ensures we have proper separated name and address
            updates.venue_place_id = venueInput.dataset.placeId;
            updates.venue_name = venueInput.dataset.placeName || venueInput.value.trim();
            updates.venue_address = venueInput.dataset.placeAddress || '';
        }
        // If no placeId, user didn't change the venue (or autocomplete selection wasn't made)
        // Don't send venue update to avoid duplicate key errors from formatting differences
        // The display string (name + address) should not be sent as venue_name
        
        // Status checkboxes
        const cancelledCheckbox = container.querySelector('.edit-cancelled-checkbox');
        if (cancelledCheckbox && cancelledCheckbox.checked !== (originalData?.event?.is_cancelled || false)) {
            updates.is_cancelled = cancelledCheckbox.checked;
        }
        
        const soldOutCheckbox = container.querySelector('.edit-soldout-checkbox');
        if (soldOutCheckbox && soldOutCheckbox.checked !== (originalData?.event?.is_sold_out || false)) {
            updates.is_sold_out = soldOutCheckbox.checked;
        }
        
        const postponedCheckbox = container.querySelector('.edit-postponed-checkbox');
        if (postponedCheckbox && postponedCheckbox.checked !== (originalData?.event?.is_postponed || false)) {
            updates.is_postponed = postponedCheckbox.checked;
        }
        
        // Ticketing URL - from URL input in ticketing-url row
        const ticketingRow = container.querySelector('[data-field="ticketing-url"]');
        if (ticketingRow) {
            const ticketingInput = ticketingRow.querySelector('input[type="url"]');
            if (ticketingInput) {
                const normalizedUrl = normalizeUrlForSave(ticketingInput.value);
                const oldUrl = originalData?.event?.ticketing_url || '';
                // Compare normalized URLs (handle both with/without protocol)
                const oldNormalized = normalizeUrlForSave(oldUrl);
                if (normalizedUrl !== oldNormalized) {
                    updates.ticketing_url = normalizedUrl;
                }
            }
        }
        
        // Event page URL - from URL input in event-page-url row
        const eventPageRow = container.querySelector('[data-field="event-page-url"]');
        if (eventPageRow) {
            const eventPageInput = eventPageRow.querySelector('input[type="url"]');
            if (eventPageInput) {
                const normalizedUrl = normalizeUrlForSave(eventPageInput.value);
                const oldUrl = originalData?.event?.event_page_url || '';
                // Compare normalized URLs (handle both with/without protocol)
                const oldNormalized = normalizeUrlForSave(oldUrl);
                if (normalizedUrl !== oldNormalized) {
                    updates.event_page_url = normalizedUrl;
                }
            }
        }
        
        // Collect performer changes - now supports rich performer data
        const performersContainer = container.querySelector('.edit-performers-list');
        if (performersContainer) {
            const currentPerformerItems = Array.from(performersContainer.querySelectorAll('.edit-performer-item'));
            const currentPerformers = [];
            
            currentPerformerItems.forEach(item => {
                const performerDataStr = item.dataset.performerData;
                if (performerDataStr) {
                    // New or edited performer with full data
                    try {
                        const performerData = JSON.parse(performerDataStr);
                        currentPerformers.push(performerData);
                    } catch (e) {
                        console.error('Error parsing performer data:', e);
                        // Fallback to name only
                        const name = item.dataset.performerName || item.textContent.trim().replace(/[✎×]/g, '').trim();
                        if (name) {
                            currentPerformers.push({ name: name });
                        }
                    }
                } else {
                    // Existing performer (not edited) - use name from dataset
                    const name = item.dataset.performerName || item.textContent.trim().replace(/[✎×]/g, '').trim();
                    if (name) {
                        currentPerformers.push({ name: name });
                    }
                }
            });
            
            // Find added/edited and removed performers
            // performers_add should include any performer that was newly added or explicitly edited
            const performersAdd = [];
            currentPerformerItems.forEach(item => {
                if (item.dataset.performerData) {
                    try {
                        performersAdd.push(JSON.parse(item.dataset.performerData));
                    } catch (e) {
                        console.error('Error parsing performer data:', e);
                    }
                }
            });
            
            const originalPerformers = (originalData?.performers || []).map(p => p.name);
            const currentPerformerNames = currentPerformers.map(p => p.name);
            const performersRemove = originalPerformers.filter(name => !currentPerformerNames.includes(name));
            
            if (performersAdd.length > 0) {
                updates.performers_add = performersAdd;
            }
            if (performersRemove.length > 0) {
                updates.performers_remove = performersRemove;
            }
        }
        
        // Filter out unchanged/empty values
        const payload = Object.fromEntries(
            Object.entries(updates).filter(([k, v]) => {
                if (v === null || v === undefined || v === '') return false;
                if (Array.isArray(v) && v.length === 0) return false;
                return true;
            })
        );
        
        // Add event_id to payload if available (for multi-day events)
        if (currentEventId) {
            payload.event_id = currentEventId;
        }
        
        if (Object.keys(payload).length === 0) {
            // No changes, just exit edit mode
            exitEditMode(posterId, false);
            return;
        }
        
        try {
            const token = await window.Auth.getAccessToken();
            if (!token) {
                alert('You must be signed in to save changes');
                return;
            }
            
            const response = await window.Auth.authFetch(`/api/poster/${posterId}`, {
                method: 'PATCH',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(payload)
            });
            
            if (!response.ok) {
                const error = await response.json();
                throw new Error(error.detail || 'Failed to save changes');
            }
            
            // Success - refresh the card
            // exitEditMode handles UI cleanup and calls refreshCard internally
            await exitEditMode(posterId, false);
            
        } catch (error) {
            console.error('Error saving changes:', error);
            
            // Extract user-friendly error message
            let errorMessage = 'Failed to save changes. Please try again.';
            if (error.message) {
                // Check for specific error types
                if (error.message.includes('duplicate key')) {
                    errorMessage = 'A venue with this name already exists. Please select a different venue or refresh the page.';
                } else if (error.message.includes('Failed to update poster')) {
                    errorMessage = error.message.replace('Failed to update poster: ', '');
                } else {
                    errorMessage = error.message;
                }
            }
            
            alert(errorMessage);
            
            // Don't exit edit mode on error - keep user's changes visible
            // User can fix the issue and try again, or cancel to discard changes
            // The card display should remain intact (not cleared) so user can see what went wrong
        }
    }
    
    /**
     * Replace poster image.
     * 
     * @type posterId: string
     * @param posterId: Poster UUID
     * @type file: File
     * @param file: Image file
     */
    async function replaceImage(posterId, file) {
        try {
            const formData = new FormData();
            formData.append('file', file);
            
            const token = await window.Auth.getAccessToken();
            if (!token) {
                alert('You must be signed in to replace image');
                return;
            }
            
            const response = await fetch(`/api/poster/${posterId}/replace-image`, {
                method: 'POST',
                headers: {
                    'Authorization': `Bearer ${token}`
                },
                body: formData
            });
            
            if (!response.ok) {
                const error = await response.json();
                throw new Error(error.detail || 'Failed to replace image');
            }
            
            const data = await response.json();
            
            // Update image src
            const wrapper = document.querySelector(`[data-poster-id="${posterId}"]`);
            if (wrapper) {
                const img = wrapper.querySelector('.poster-image img, .poster-thumbnail img');
                if (img && data.poster_url) {
                    img.src = data.poster_url;
                }
            }
            
        } catch (error) {
            console.error('Error replacing image:', error);
            alert('Failed to replace image. Please try again.');
        }
    }
    
    /**
     * Escape HTML to prevent XSS.
     * 
     * @type text: string
     * @param text: Text to escape
     * @rtype: string
     * @return: Escaped HTML
     */
    function escapeHtml(text) {
        if (!text) return '';
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
    
    // Export for use in event-expander.js
    window.EditMode = {
        checkCanEdit,
        enterEditMode,
        exitEditMode,
        replaceImage
    };
    
})();

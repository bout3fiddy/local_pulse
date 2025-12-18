/**
 * Edit Mode functionality for event editing.
 * 
 * Handles inline editing of event data, image replacement, and saving changes.
 */

(function() {
    'use strict';
    
    let editModeActive = false;
    let currentPosterId = null;
    let originalData = null;
    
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
        
        // If saved, refresh the card to show updated data
        // If cancelled, refresh to restore original display
        const eventExpander = window.EventExpander || window.eventExpander;
        if (eventExpander && eventExpander.refreshCard) {
            await eventExpander.refreshCard(posterId);
        }
        
        originalData = null;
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
                return `<input type="url" class="edit-input" value="${escapeHtml(value)}" placeholder="https://...">`;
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
                urlInput.value = currentValue.replace(/^https?:\/\//, '').replace(/\/$/, '');
                urlInput.placeholder = 'https://...';
                valueSpan.innerHTML = '';
                valueSpan.appendChild(urlInput);
                valueSpan.classList.add('editing');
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
        let initialValue = '';
        if (venue?.name && venue?.google_places?.address) {
            initialValue = `${venue.name}, ${venue.google_places.address}`;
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
                        if (window.google && window.google.maps && window.google.maps.places) {
                            initializeVenueAutocomplete(venueInput);
                        } else {
                            console.warn('Google Places API not loaded yet, retrying...');
                            // Retry after a delay if Google Maps isn't loaded yet
                            setTimeout(() => {
                                if (window.google && window.google.maps && window.google.maps.places) {
                                    initializeVenueAutocomplete(venueInput);
                                }
                            }, 500);
                        }
                    }, 100);
                }
            }
            return;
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
                if (window.google && window.google.maps && window.google.maps.places) {
                    initializeVenueAutocomplete(venueInput);
                } else {
                    console.warn('Google Places API not loaded yet, retrying...');
                    // Retry after a delay if Google Maps isn't loaded yet
                    setTimeout(() => {
                        if (window.google && window.google.maps && window.google.maps.places) {
                            initializeVenueAutocomplete(venueInput);
                        }
                    }, 500);
                }
            }, 100);
        }
    }
    
    /**
     * Initialize Google Places Autocomplete on venue input.
     * 
     * @type input: HTMLInputElement
     * @param input: Input element
     */
    function initializeVenueAutocomplete(input) {
        try {
            // Ensure input is visible
            if (input.offsetParent === null) {
                console.warn('Venue input not visible, cannot initialize autocomplete');
                return;
            }
            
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
                }
            });
            
            console.log('Google Places Autocomplete initialized for venue input');
        } catch (error) {
            console.error('Error initializing Google Places Autocomplete:', error);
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
        
        const nameValue = existingData?.name || '';
        const typeValue = existingData?.entity_type || 'Performer';
        const descValue = existingData?.description || '';
        const instagramValue = existingData?.social_media?.instagram?.url || existingData?.social_media?.instagram || '';
        const facebookValue = existingData?.social_media?.facebook?.url || existingData?.social_media?.facebook || '';
        const websiteValue = existingData?.social_media?.website?.url || existingData?.social_media?.website || '';
        const spotifyValue = existingData?.spotify?.url || '';
        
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
                <label>Spotify Artist URL</label>
                <input type="url" class="edit-input performer-spotify" placeholder="https://open.spotify.com/artist/..." value="${escapeHtml(spotifyValue)}">
            </div>
            <div class="performer-editor-actions">
                <button type="button" class="btn save-performer-btn">Save</button>
                <button type="button" class="btn cancel-performer-btn">Cancel</button>
            </div>
        `;
        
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
            
            const closeEditor = () => {
                editor.replaceWith(addContainer);
            };
            
            saveBtn.onclick = () => {
                const name = editor.querySelector('.performer-name').value.trim();
                if (!name) {
                    alert('Performer name is required');
                    return;
                }
                
                const performerData = {
                    name: name,
                    entity_type: editor.querySelector('.performer-type').value,
                    description: editor.querySelector('.performer-description').value.trim() || null,
                    instagram_url: editor.querySelector('.performer-instagram').value.trim() || null,
                    facebook_url: editor.querySelector('.performer-facebook').value.trim() || null,
                    website_url: editor.querySelector('.performer-website').value.trim() || null,
                    spotify_url: editor.querySelector('.performer-spotify').value.trim() || null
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
        
        const closeEditor = () => {
            editor.replaceWith(originalItem);
        };
        
        saveBtn.onclick = () => {
            const name = editor.querySelector('.performer-name').value.trim();
            if (!name) {
                alert('Performer name is required');
                return;
            }
            
            const performerData = {
                name: name,
                entity_type: editor.querySelector('.performer-type').value,
                description: editor.querySelector('.performer-description').value.trim() || null,
                instagram_url: editor.querySelector('.performer-instagram').value.trim() || null,
                facebook_url: editor.querySelector('.performer-facebook').value.trim() || null,
                website_url: editor.querySelector('.performer-website').value.trim() || null,
                spotify_url: editor.querySelector('.performer-spotify').value.trim() || null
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
            cancelBtn.className = 'btn cancel-edit-btn';
            cancelBtn.textContent = 'CANCEL';
            cancelBtn.onclick = (e) => {
                e.stopPropagation();
                exitEditMode(currentPosterId, false); // false = don't save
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
        
        // Add Cancel button next to Save
        addCancelButton(container);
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
        container.querySelectorAll('.expanded-info-value, .expanded-event-title, .expanded-event-description, .expanded-venue-name, .expanded-venue-info').forEach(el => {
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
        
        // Price - from price inputs
        const priceMin = container.querySelector('.edit-price-min');
        const priceMax = container.querySelector('.edit-price-max');
        const priceFree = container.querySelector('.edit-free-checkbox');
        if (priceMin || priceMax || priceFree) {
            const pricing = {
                min: priceMin && priceMin.value ? parseFloat(priceMin.value) : undefined,
                max: priceMax && priceMax.value ? parseFloat(priceMax.value) : undefined,
                free: priceFree ? priceFree.checked : false,
                currency: originalData?.event?.pricing?.currency || 'EUR'
            };
            // Only include pricing if at least one field has a value
            if (pricing.min !== undefined || pricing.max !== undefined || pricing.free) {
                updates.pricing = pricing;
            }
        }
        
        // Venue - from autocomplete input
        const venueInput = container.querySelector('.edit-venue-autocomplete');
        if (venueInput) {
            const venueValue = venueInput.value.trim();
            const oldVenueName = originalData?.venue?.name || '';
            const oldVenueAddress = originalData?.venue?.google_places?.address || originalData?.event?.location || '';
            const oldVenueDisplay = oldVenueName && oldVenueAddress ? `${oldVenueName}, ${oldVenueAddress}` : (oldVenueName || oldVenueAddress);
            
            if (venueValue !== oldVenueDisplay) {
                // If place_id is available, use it for lookup
                if (venueInput.dataset.placeId) {
                    updates.venue_place_id = venueInput.dataset.placeId;
                    updates.venue_name = venueInput.dataset.placeName || venueValue;
                    updates.venue_address = venueInput.dataset.placeAddress || venueValue;
                } else {
                    // Fallback: send as venue_name and let backend search
                    updates.venue_name = venueValue || null;
                    updates.venue_address = null;
                }
            }
        }
        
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
                const newUrl = ticketingInput.value.trim();
                const oldUrl = originalData?.event?.ticketing_url || '';
                if (newUrl !== oldUrl) {
                    updates.ticketing_url = newUrl || null;
                }
            }
        }
        
        // Event page URL - from URL input in event-page-url row
        const eventPageRow = container.querySelector('[data-field="event-page-url"]');
        if (eventPageRow) {
            const eventPageInput = eventPageRow.querySelector('input[type="url"]');
            if (eventPageInput) {
                const newUrl = eventPageInput.value.trim();
                const oldUrl = originalData?.event?.event_page_url || '';
                if (newUrl !== oldUrl) {
                    updates.event_page_url = newUrl || null;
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
            
            const originalPerformers = (originalData?.performers || []).map(p => p.name);
            const currentPerformerNames = currentPerformers.map(p => p.name);
            
            // Find added and removed performers
            const performersAdd = currentPerformers.filter(p => !originalPerformers.includes(p.name));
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
            exitEditMode(posterId, false); // Don't save again, we already saved
            
            // Refresh card data
            const eventExpander = window.EventExpander || window.eventExpander;
            if (eventExpander && eventExpander.refreshCard) {
                await eventExpander.refreshCard(posterId);
            } else {
                // Fallback: reload page
                window.location.reload();
            }
            
        } catch (error) {
            console.error('Error saving changes:', error);
            alert(`Failed to save changes: ${error.message}`);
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
            alert(`Failed to replace image: ${error.message}`);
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

/**
 * Landing Page Initialization
 * 
 * Handles:
 * - Hero title glitch effect setup
 * - Past event indicators
 * - Client-side event filter system
 * 
 * Reads configuration from JSON data block (#filter-config)
 */

(function() {
    'use strict';
    
    // Read filter configuration from JSON data block
    const configElement = document.getElementById('filter-config');
    let filterConfig = {
        cities: [],
        cityColors: {}
    };
    
    if (configElement) {
        try {
            filterConfig = JSON.parse(configElement.textContent);
        } catch (e) {
            console.error('❌ Failed to parse filter-config:', e);
        }
    }
    
    const allCities = filterConfig.cities || [];
    const cityColors = filterConfig.cityColors || {};
    
    /**
     * Get the color for a city (matches poster venue badge colors).
     * Uses uppercase to match how poster cards determine colors.
     * 
     * @param {string} city - City name (any case)
     * @returns {string} CSS hex color value
     */
    function cityToColor(city) {
        if (!city) return '#64748b';  // Default gray
        return cityColors[city.toUpperCase()] || '#64748b';
    }
    
    // ============================================================================
    // Hero Title Glitch Effect Setup
    // ============================================================================
    
    document.addEventListener('DOMContentLoaded', function() {
        const heroTitle = document.querySelector('.hero-title.hover-effect');
        if (heroTitle) {
            heroTitle.style.cursor = 'pointer';
            console.log('✅ Hero title ready for glitch effect');
        }
    });
    
    // ============================================================================
    // Past Event Indicator
    // ============================================================================
    
    /**
     * Mark past events with visual indicators
     * 
     * @description Iterates through all poster cards and checks event dates.
     *              Adds "PAST EVENT" tape and applies grayscale filter to expired events.
     */
    function markPastEvents() {
        const today = new Date();
        today.setHours(0, 0, 0, 0);
        
        const posterCards = document.querySelectorAll('.poster-card');
        let pastEventCount = 0;
        
        console.log(`🔍 Checking ${posterCards.length} poster cards for past events...`);
        console.log(`📅 Today: ${today.toISOString().split('T')[0]}`);
        
        posterCards.forEach(card => {
            const eventDateStr = card.dataset.eventDate;
            
            // Skip if no date or if it's a recurring event (recurring events don't expire)
            const isRecurring = card.dataset.isRecurring === 'true';
            if (!eventDateStr || isRecurring) {
                return;
            }
            
            // Parse event date and compare with today
            const eventDate = new Date(eventDateStr + 'T00:00:00');
            
            if (eventDate < today) {
                pastEventCount++;
                console.log(`⏰ Past event found: ${eventDateStr} < ${today.toISOString().split('T')[0]}`);
                
                // Add class to wrapper for grayscale effect
                const wrapper = card.closest('.poster-card-wrapper');
                if (wrapper) {
                    wrapper.classList.add('is-past-event');
                    console.log(`✅ Added is-past-event class to wrapper`);
                }
                
                // Create and add the "PAST EVENT" badge
                const imageContainer = card.querySelector('.poster-image-container');
                if (imageContainer && !imageContainer.querySelector('.poster-past-event-tape')) {
                    const tape = document.createElement('div');
                    tape.className = 'poster-past-event-tape';
                    tape.innerHTML = '<span class="past-event-text">PAST EVENT</span>';
                    imageContainer.appendChild(tape);
                    console.log(`🏷️ Added PAST EVENT badge to image container`);
                } else if (imageContainer) {
                    console.log(`⚠️ Badge already exists or imageContainer not found`);
                }
            }
        });
        
        if (pastEventCount > 0) {
            console.log(`🕰️  Marked ${pastEventCount} past event${pastEventCount !== 1 ? 's' : ''}`);
        } else {
            console.log(`ℹ️ No past events found`);
        }
    }
    
    // Run on page load
    document.addEventListener('DOMContentLoaded', markPastEvents);
    
    // Re-run when filters change (in case new cards become visible)
    // Listen for custom event dispatched by filter system
    document.addEventListener('filtersApplied', markPastEvents);
    
    // ============================================================================
    // Client-Side Event Filter System
    // ============================================================================
    
    /**
     * Client-Side Event Filter System
     * 
     * Filters events by showing/hiding DOM elements - works on static sites.
     * Supports multi-select cities, dropdowns, and date filtering.
     * Uses URL hash for shareable filter state.
     */
    
    // Current filter state
    const activeFilters = {
        city: [],  // Multi-select cities
        event_type: [],  // Multi-select event types
        date_bucket: null,
        date_month: null,
        dates: [],  // Multi-select specific dates (YYYY-MM-DD format)
        is_recurring: null,  // Recurring events filter
        is_multi_day: null  // Multi-day events filter
    };
    
    // DOM references
    const filterBox = document.getElementById('filters');
    const posterWall = document.getElementById('poster-wall');
    const noResults = document.getElementById('filter-no-results');
    const clearAllBtn = document.getElementById('filter-clear-all');
    const noResultsClearBtn = document.getElementById('filter-no-results-clear');
    
    /**
     * Parse filters from URL hash.
     * Format: #city=amsterdam&event_type=music&date_month=2025-01
     */
    function parseHashFilters() {
        const hash = window.location.hash.slice(1);
        if (!hash) return;
        
        const params = new URLSearchParams(hash);
        
        if (params.has('city')) {
            activeFilters.city = params.get('city').toLowerCase().split(',').filter(c => c.trim());
        }
        if (params.has('event_type')) {
            const eventTypeParam = params.get('event_type').toLowerCase();
            // Handle both single value (backward compatibility) and comma-separated values
            const eventTypes = eventTypeParam.includes(',') 
                ? eventTypeParam.split(',').filter(t => t.trim())
                : [eventTypeParam.trim()].filter(t => t);
            activeFilters.event_type = eventTypes;
        }
        if (params.has('date_bucket')) activeFilters.date_bucket = params.get('date_bucket').toLowerCase();
        if (params.has('date_month')) activeFilters.date_month = params.get('date_month');
        if (params.has('is_recurring')) activeFilters.is_recurring = params.get('is_recurring') === 'true';
        if (params.has('is_multi_day')) activeFilters.is_multi_day = params.get('is_multi_day') === 'true';
    }

    // Custom Calendar Picker
    const monthToggle = document.getElementById('filter-month-toggle');
    const calendarPicker = document.getElementById('calendar-picker');
    const calendarBackdrop = document.getElementById('calendar-picker-backdrop');
    
    // Custom Event Type Picker
    const eventTypeToggle = document.getElementById('filter-event-toggle');
    const eventTypePicker = document.getElementById('event-type-picker');
    const eventTypeBackdrop = document.getElementById('event-type-picker-backdrop');
    const calendarDays = document.getElementById('calendar-days');
    const calendarMonthName = document.getElementById('calendar-month-name');
    const calendarYear = document.getElementById('calendar-year');
    const calendarPrev = document.getElementById('calendar-prev');
    const calendarNext = document.getElementById('calendar-next');
    const selectedDateDisplay = document.getElementById('selected-date-display');
    const calendarSelectMonth = document.getElementById('calendar-select-month');
    const cityTypeahead = document.querySelector('.filter-typeahead');
    
    let calendarViewDate = new Date();
    const monthNames = ['January', 'February', 'March', 'April', 'May', 'June', 
                        'July', 'August', 'September', 'October', 'November', 'December'];
    const shortMonthNames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 
                             'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    
    function getEventDatesForMonth(year, month) {
        const dates = new Set();
        eventsData.forEach(evt => {
            if (evt.event_date) {
                const evtDate = new Date(evt.event_date);
                if (evtDate.getFullYear() === year && evtDate.getMonth() === month) {
                    dates.add(evtDate.getDate());
                }
            }
        });
        return dates;
    }
    
    function formatDateStr(dateStr) {
        const [year, month, day] = dateStr.split('-').map(Number);
        return `${shortMonthNames[month - 1]} ${day}`;
    }
    
    let currentFiltersState = null; // Store applied state to compare against

    function checkDirty() {
        if (!currentFiltersState) return false;
        
        const isDirty =
            JSON.stringify(activeFilters.city.sort()) !== JSON.stringify(currentFiltersState.city.sort()) ||
            JSON.stringify(activeFilters.event_type.sort()) !== JSON.stringify(currentFiltersState.event_type.sort()) ||
            activeFilters.date_bucket !== currentFiltersState.date_bucket ||
            activeFilters.date_month !== currentFiltersState.date_month ||
            JSON.stringify(activeFilters.dates.sort()) !== JSON.stringify(currentFiltersState.dates.sort()) ||
            activeFilters.is_recurring !== currentFiltersState.is_recurring ||
            activeFilters.is_multi_day !== currentFiltersState.is_multi_day;
            
        return isDirty;
    }

    function saveCurrentState() {
        currentFiltersState = JSON.parse(JSON.stringify(activeFilters));
        checkDirty();
    }

    function updateDateDisplay() {
        const dateContainer = document.getElementById('date-container');
        if (!dateContainer || !monthToggle) return;

        const hasMonth = !!activeFilters.date_month;
        const hasSpecificDates = activeFilters.dates.length > 0;
        const hasDateBucket = !!activeFilters.date_bucket;
        const hasDateSelection = hasMonth || hasSpecificDates || hasDateBucket;

        // Remove existing date display tags
        dateContainer.querySelectorAll('.filter-date-display-tag').forEach(tag => tag.remove());

        if (hasDateSelection) {
            // Hide the toggle button
            monthToggle.style.display = 'none';

            let labelText = "";
            
            if (hasMonth) {
                const [year, month] = activeFilters.date_month.split('-').map(Number);
                labelText = `${monthNames[month - 1]} ${year}`.toUpperCase();
            } else if (hasSpecificDates) {
                if (activeFilters.dates.length === 1) {
                    labelText = formatDateStr(activeFilters.dates[0]).toUpperCase();
                } else if (activeFilters.dates.length === 2) {
                    labelText = activeFilters.dates.map(formatDateStr).join(', ').toUpperCase();
                } else {
                    labelText = `${activeFilters.dates.length} DATES`;
                }
            } else if (hasDateBucket) {
                const bucketLabels = {
                    'today': 'TODAY',
                    'this_week': 'THIS WEEK',
                    'next_week': 'NEXT WEEK',
                    'this_month': 'THIS MONTH'
                };
                labelText = bucketLabels[activeFilters.date_bucket];
            }

            const tag = document.createElement('span');
            tag.className = 'filter-tag filter-tag-date filter-tag-active filter-date-display-tag';
            tag.innerHTML = `${labelText}`;
            
            // Clicking tag opens calendar (like toggle)
            tag.addEventListener('click', (e) => {
                e.preventDefault();
                e.stopPropagation();
                // Open calendar picker logic
                if (calendarPicker) {
                    const rect = tag.getBoundingClientRect();
                    const scrollTop = window.pageYOffset || document.documentElement.scrollTop;
                    
                    calendarPicker.style.top = (rect.bottom + scrollTop + 10) + 'px';
                    
                    // Center horizontally
                    const leftPos = rect.left + (rect.width / 2);
                    calendarPicker.style.left = leftPos + 'px';
                    calendarPicker.style.transform = 'translateX(-50%)';
                    
                    calendarPicker.style.display = 'block';
                    calendarBackdrop.style.display = 'block';
                    void calendarBackdrop.offsetWidth;
                    calendarBackdrop.classList.add('is-visible');
                    
                    setTimeout(() => {
                        calendarPicker.classList.add('is-visible');
                    }, 10);
                    
                    renderCalendar();
                }
            });

            dateContainer.appendChild(tag);
        } else {
            // Show the toggle button
            monthToggle.style.display = '';
            monthToggle.textContent = "PICK A DATE";
            monthToggle.classList.remove('filter-tag-active', 'filter-tag-hidden');
        }

        if (filterBox) {
            filterBox.classList.toggle('filter-box-summary', hasDateSelection);
        }
        
        checkDirty();
    }
    
    /**
     * Update event type display - show single tag or summary count.
     */
    function updateEventTypeDisplay() {
        const eventTypeContainer = document.getElementById('event-type-container');
        if (!eventTypeContainer || !eventTypeToggle) return;
        
        const hasEventTypes = activeFilters.event_type && activeFilters.event_type.length > 0;
        
        // Remove existing event type tags
        eventTypeContainer.querySelectorAll('.filter-event-type-tag').forEach(tag => tag.remove());
        
        if (hasEventTypes) {
            // Hide the toggle button
            eventTypeToggle.style.display = 'none';
            
            const count = activeFilters.event_type.length;
            const tag = document.createElement('span');
            tag.className = 'filter-event-type-tag filter-tag';
            tag.setAttribute('data-filter-type', 'event_type');
            
            if (count === 1) {
                // Single selection: show type name with color
                const eventType = activeFilters.event_type[0];
                tag.setAttribute('data-filter-value', eventType);
                
                // Get color for this event type
                let color = '#64748b';
                if (window.getEventTypeColor) {
                    color = window.getEventTypeColor(eventType);
                } else {
                    const testEl = document.querySelector(`.event-type-option[data-filter-value="${eventType}"]`);
                    if (testEl) {
                        const computedStyle = window.getComputedStyle(testEl);
                        color = computedStyle.borderColor || computedStyle.color || color;
                    }
                }
                
                tag.style.borderColor = color;
                tag.style.color = color;
                tag.dataset.typeColor = color;
                tag.innerHTML = `${eventType.toUpperCase()}`;
                
                // Add hover styles
                tag.addEventListener('mouseenter', function() {
                    const tagColor = this.dataset.typeColor || color;
                    this.style.background = tagColor;
                    this.style.color = 'white';
                    this.style.boxShadow = `0 0 15px ${tagColor}40`;
                });
                tag.addEventListener('mouseleave', function() {
                    const tagColor = this.dataset.typeColor || color;
                    this.style.background = '';
                    this.style.color = tagColor;
                    this.style.boxShadow = '';
                });
                
                // Clicking tag opens picker
                tag.addEventListener('click', (e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    // Open event type picker
                    if (eventTypePicker) {
                        eventTypePicker.style.display = 'block';
                        if (eventTypeBackdrop) {
                            eventTypeBackdrop.style.display = 'block';
                            void eventTypeBackdrop.offsetWidth;
                            eventTypeBackdrop.classList.add('is-visible');
                        }
                        const originalTransition = eventTypePicker.style.transition;
                        eventTypePicker.style.setProperty('transition', 'none', 'important');
                        void eventTypePicker.offsetWidth;
                        eventTypePicker.classList.add('is-visible');
                        eventTypePicker.style.setProperty('opacity', '1', 'important');
                        eventTypePicker.style.setProperty('transform', 'translate(-50%, -50%) scale(1)', 'important');
                        eventTypePicker.style.setProperty('pointer-events', 'auto', 'important');
                        eventTypePicker.style.setProperty('z-index', '10000', 'important');
                        requestAnimationFrame(() => {
                            eventTypePicker.style.setProperty('transition', originalTransition || '', 'important');
                        });
                    }
                });
            } else {
                // Multiple selections: show summary count
                tag.className += ' filter-summary-tag';
                tag.innerHTML = `${count} EVENT TYPES`;
                
                // Clicking summary opens picker
                tag.addEventListener('click', (e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    // Open event type picker
                    if (eventTypePicker) {
                        eventTypePicker.style.display = 'block';
                        if (eventTypeBackdrop) {
                            eventTypeBackdrop.style.display = 'block';
                            void eventTypeBackdrop.offsetWidth;
                            eventTypeBackdrop.classList.add('is-visible');
                        }
                        const originalTransition = eventTypePicker.style.transition;
                        eventTypePicker.style.setProperty('transition', 'none', 'important');
                        void eventTypePicker.offsetWidth;
                        eventTypePicker.classList.add('is-visible');
                        eventTypePicker.style.setProperty('opacity', '1', 'important');
                        eventTypePicker.style.setProperty('transform', 'translate(-50%, -50%) scale(1)', 'important');
                        eventTypePicker.style.setProperty('pointer-events', 'auto', 'important');
                        eventTypePicker.style.setProperty('z-index', '10000', 'important');
                        requestAnimationFrame(() => {
                            eventTypePicker.style.setProperty('transition', originalTransition || '', 'important');
                        });
                    }
                });
            }
            
            eventTypeContainer.appendChild(tag);
            
            // Add class to filter bar to apply expanded styles
            const filterBar = document.querySelector('.glass-filter-bar');
            if (filterBar) {
                filterBar.classList.add('has-event-selection');
            }
        } else {
            // Show the toggle button
            eventTypeToggle.style.display = '';
            eventTypeToggle.textContent = "PICK EVENT";
            eventTypeToggle.classList.remove('filter-tag-active');
            
            // Remove expanded class
            const filterBar = document.querySelector('.glass-filter-bar');
            if (filterBar) {
                filterBar.classList.remove('has-event-selection');
            }
        }
    }
    
    function renderCalendar() {
        if (!calendarDays) return;
        
        const year = calendarViewDate.getFullYear();
        const month = calendarViewDate.getMonth();
        const today = new Date();
        today.setHours(0, 0, 0, 0);
        
        calendarMonthName.textContent = monthNames[month];
        calendarYear.textContent = year;
        
        // Get first day of month (0 = Sunday, we want Monday = 0)
        const firstDay = new Date(year, month, 1);
        let startDay = firstDay.getDay() - 1;
        if (startDay < 0) startDay = 6; // Sunday becomes 6
        
        const daysInMonth = new Date(year, month + 1, 0).getDate();
        const eventDates = getEventDatesForMonth(year, month);
        
        // Selected month for comparison
        const selectedMonth = activeFilters.date_month;
        const [selYear, selMonth] = selectedMonth ? selectedMonth.split('-').map(Number) : [null, null];
        
        calendarDays.innerHTML = '';
        
        // Empty cells before first day
        for (let i = 0; i < startDay; i++) {
            const empty = document.createElement('div');
            empty.className = 'calendar-day empty';
            calendarDays.appendChild(empty);
        }
        
        // Day cells
        for (let day = 1; day <= daysInMonth; day++) {
            const dayEl = document.createElement('button');
            dayEl.className = 'calendar-day';
            dayEl.textContent = day;
            
            const cellDate = new Date(year, month, day);
            const dateStr = `${year}-${String(month + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
            
            // Check if past
            if (cellDate < today) {
                dayEl.classList.add('past');
            } else {
                // Check if has events
                if (eventDates.has(day)) {
                    dayEl.classList.add('has-events');
                }
                
                // Click to toggle date selection
                dayEl.addEventListener('click', () => toggleDateSelection(dateStr));
            }
            
            // Check if today
            if (cellDate.toDateString() === today.toDateString()) {
                dayEl.classList.add('today');
            }
            
            // Check if selected (month or specific date)
            if (selYear === year && selMonth === month + 1) {
                dayEl.classList.add('selected');
            } else if (activeFilters.dates.includes(dateStr)) {
                dayEl.classList.add('selected');
            }
            
            calendarDays.appendChild(dayEl);
        }
    }
    
    function toggleDateSelection(dateStr) {
        // Clear month selection if picking individual dates
        activeFilters.date_month = null;
        activeFilters.date_bucket = null;
        
        const index = activeFilters.dates.indexOf(dateStr);
        if (index > -1) {
            activeFilters.dates.splice(index, 1);
        } else {
            activeFilters.dates.push(dateStr);
            activeFilters.dates.sort(); // Keep dates sorted
        }
        
        // Re-render calendar to show selection
        renderCalendar();
        updateDateDisplay();
        
        // Clear other date selections
        document.querySelectorAll('.filter-tag-date[data-filter-type="date_bucket"]').forEach(tag => {
            tag.classList.remove('filter-tag-active', 'filter-tag-selected', 'filter-tag-hidden');
        });
        
        // If dates are selected, hide bucket filters
        if (activeFilters.dates.length > 0) {
            document.querySelectorAll('.filter-tag-date[data-filter-type="date_bucket"]').forEach(tag => {
                tag.classList.add('filter-tag-hidden');
            });
        }
        
        // Apply filters immediately
        applyFilters();
        updateFilterTagStates();
        checkDirty();
    }
    
    function selectMonth(year, month) {
        const monthStr = `${year}-${String(month + 1).padStart(2, '0')}`;
        activeFilters.date_month = monthStr;
        activeFilters.date_bucket = null;
        activeFilters.dates = []; // Clear individual dates
        
        updateDateDisplay();
        if (calendarPicker) {
            calendarPicker.classList.remove('is-visible');
            setTimeout(() => { calendarPicker.style.display = 'none'; }, 300);
        }
        if (calendarBackdrop) {
            calendarBackdrop.classList.remove('is-visible');
            setTimeout(() => { calendarBackdrop.style.display = 'none'; }, 300);
        }
        
        // Clear other date selections but keep chips visible for switching
        document.querySelectorAll('.filter-tag-date[data-filter-type="date_bucket"]').forEach(tag => {
            tag.classList.remove('filter-tag-active', 'filter-tag-selected', 'filter-tag-hidden');
        });
        
        // Apply filters immediately
        applyFilters();
        updateFilterTagStates();
        checkDirty();
    }
    
    function clearDateSelection() {
        activeFilters.date_month = null;
        activeFilters.dates = [];
        updateDateDisplay();
        if (calendarPicker) {
            calendarPicker.classList.remove('is-visible');
            setTimeout(() => { calendarPicker.style.display = 'none'; }, 300);
        }
        
        // Show bucket filters again
        document.querySelectorAll('.filter-tag-date[data-filter-type="date_bucket"]').forEach(tag => {
            tag.classList.remove('filter-tag-hidden');
        });
        
        // Apply filters immediately
        applyFilters();
        updateFilterTagStates();
    }
    
    /**
     * Update URL hash from current filter state.
     */
    function updateHash() {
        const params = new URLSearchParams();
        
        if (activeFilters.city && activeFilters.city.length > 0) params.set('city', activeFilters.city.join(','));
        if (activeFilters.event_type && activeFilters.event_type.length > 0) params.set('event_type', activeFilters.event_type.join(','));
        if (activeFilters.date_bucket) params.set('date_bucket', activeFilters.date_bucket);
        if (activeFilters.date_month) params.set('date_month', activeFilters.date_month);
        if (activeFilters.is_recurring !== null) params.set('is_recurring', activeFilters.is_recurring.toString());
        if (activeFilters.is_multi_day !== null) params.set('is_multi_day', activeFilters.is_multi_day.toString());
        
        const hashString = params.toString();
        if (hashString) {
            history.replaceState(null, '', '#' + hashString);
        } else {
            history.replaceState(null, '', window.location.pathname);
        }
    }
    
    /**
     * Check if any filters are active.
     */
    function hasActiveFilters() {
        return (activeFilters.city && activeFilters.city.length > 0) || 
               (activeFilters.event_type && activeFilters.event_type.length > 0) || 
               activeFilters.date_bucket ||
               activeFilters.date_month ||
               (activeFilters.dates && activeFilters.dates.length > 0) ||
               activeFilters.is_recurring !== null ||
               activeFilters.is_multi_day !== null;
    }
    
    /**
     * Compute date bucket for an event date.
     * Mirrors backend logic: weeks run Mon-Sun, "this_week" is Monday-Sunday
     * of the current week, "next_week" is the Mon-Sun of the week after this week.
     * Uses the user's browser timezone for date calculations.
     * @param {string} dateStr - ISO date string (YYYY-MM-DD)
     * @returns {string} Date bucket: 'past', 'today', 'this_week', 'next_week', or ''
     */
    function computeDateBucket(dateStr) {
        if (!dateStr) return '';
        
        const eventDate = new Date(dateStr + 'T00:00:00');
        const now = new Date();
        const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
        const eventDay = new Date(eventDate.getFullYear(), eventDate.getMonth(), eventDate.getDate());
        
        // Past events - event date is before today
        if (eventDay < today) return 'past';
        
        // Today
        if (eventDay.getTime() === today.getTime()) return 'today';
        
        // Normalize JS weekday to match Python's: Monday=0 ... Sunday=6
        const jsDay = today.getDay(); // 0=Sunday ... 6=Saturday
        const weekday = (jsDay + 6) % 7; // Monday=0 ... Sunday=6
        
        // Determine this week (Monday-Sunday of current week)
        const daysSinceMonday = weekday;
        const monday = new Date(today.getTime() - daysSinceMonday * 24 * 60 * 60 * 1000);
        const sunday = new Date(monday.getTime() + 6 * 24 * 60 * 60 * 1000); // Sunday is 6 days after Monday
        const eventTime = eventDay.getTime();
        
        // Check if event is in this week (Monday-Sunday)
        if (eventTime >= monday.getTime() && eventTime <= sunday.getTime()) {
            return 'this_week';
        }
        
        // Next week: Monday through Sunday of the week after this week
        const weekStart = new Date(monday.getTime() + 7 * 24 * 60 * 60 * 1000); // Monday of next week
        const weekEnd = new Date(weekStart.getTime() + 6 * 24 * 60 * 60 * 1000); // Sunday of next week
        if (eventTime >= weekStart.getTime() && eventTime <= weekEnd.getTime()) {
            return 'next_week';
        }
        
        return '';
    }
    
    // Precompute all event data for interdependent filtering
    const eventsData = posterWall ? Array.from(posterWall.querySelectorAll('.poster-card')).map(card => {
        const city = (card.dataset.city || '').toLowerCase();
        const eventType = (card.dataset.eventType || '').toLowerCase();
        const genres = (card.dataset.genres || '').split(',').filter(g => g);
        const eventDate = card.dataset.eventDate || '';
        const eventDatesStr = card.dataset.eventDates || '';
        const eventDates = eventDatesStr ? eventDatesStr.split(',').filter(d => d.trim()) : [];
        const isRecurring = card.dataset.isRecurring === 'true';
        const recurrencePattern = card.dataset.recurrencePattern || '';
        const isMultiDay = card.dataset.isMultiDay === 'true';
        
        return {
            node: card,
            city,
            event_type: eventType,
            genres,
            event_date: eventDate,
            event_dates: eventDates,
            date_bucket: computeDateBucket(eventDate),
            is_recurring: isRecurring,
            recurrence_pattern: recurrencePattern,
            is_multi_day: isMultiDay
        };
    }) : [];
    
    /**
     * Check if a recurring event pattern matches a given month.
     * Weekly patterns (every_monday, every_tuesday, etc.) always have occurrences in any month.
     * @param {string} pattern - Recurrence pattern (e.g., "every_tuesday", "weekly", "monthly")
     * @param {string} monthStr - Month string in YYYY-MM format
     * @returns {boolean} Whether the recurring event would have occurrences in that month
     */
    function recurringMatchesMonth(pattern, monthStr) {
        if (!pattern || !monthStr) return false;
        
        const patternLower = pattern.toLowerCase();
        
        // Weekly patterns always match any month (there's always a Monday, Tuesday, etc. in every month)
        const weekdayPatterns = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday', 'weekly'];
        if (weekdayPatterns.some(day => patternLower.includes(day))) {
            return true;
        }
        
        // Monthly patterns match any month
        if (patternLower.includes('monthly')) {
            return true;
        }
        
        // Biweekly patterns also match any month (at least 2 occurrences per month)
        if (patternLower.includes('biweekly') || patternLower.includes('bi-weekly')) {
            return true;
        }
        
        return false;
    }
    
    /**
     * Check if a recurring event pattern matches a specific date.
     * @param {string} pattern - Recurrence pattern (e.g., "every_tuesday")
     * @param {string} dateStr - Date string in YYYY-MM-DD format
     * @returns {boolean} Whether the recurring event would occur on that date
     */
    function recurringMatchesDate(pattern, dateStr) {
        if (!pattern || !dateStr) return false;
        
        const patternLower = pattern.toLowerCase();
        const date = new Date(dateStr + 'T12:00:00'); // Noon to avoid timezone issues
        const dayOfWeek = date.getDay(); // 0=Sunday, 6=Saturday
        
        const dayNames = ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday'];
        const targetDay = dayNames[dayOfWeek];
        
        // Check if pattern matches the day of week
        if (patternLower.includes(targetDay)) {
            return true;
        }
        
        // "weekly" matches any day (for the original event day)
        // For this, we'd need to know the original event day, but for simplicity, treat as always matching
        if (patternLower === 'weekly') {
            return true;
        }
        
        return false;
    }
    
    /**
     * Check if a recurring event pattern matches a date bucket (today, this_week, next_week).
     * @param {string} pattern - Recurrence pattern (e.g., "every_tuesday")
     * @param {string} dateBucket - Date bucket: 'today', 'this_week', 'next_week'
     * @returns {boolean} Whether the recurring event would have occurrences in that bucket
     */
    function recurringMatchesDateBucket(pattern, dateBucket) {
        if (!pattern || !dateBucket) return false;
        
        const patternLower = pattern.toLowerCase();
        const now = new Date();
        const todayWeekday = now.getDay(); // 0=Sunday, 6=Saturday
        
        const dayNames = ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday'];
        
        if (dateBucket === 'today') {
            // Check if pattern matches today's day of week
            const todayName = dayNames[todayWeekday];
            if (patternLower.includes(todayName)) {
                return true;
            }
            // "weekly" matches if we don't know the original day, be permissive
            if (patternLower === 'weekly') {
                return true;
            }
        } else if (dateBucket === 'this_week' || dateBucket === 'next_week') {
            // Weekly patterns (every_X, weekly) always have at least one occurrence per week
            const weeklyPatterns = ['weekly', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'];
            if (weeklyPatterns.some(day => patternLower.includes(day))) {
                return true;
            }
        }
        
        return false;
    }
    
    function eventMatchesFilters(eventData, filters) {
        // City filter: if any cities selected, event must be in one of them
        if (filters.city && filters.city.length > 0) {
            if (!filters.city.includes(eventData.city)) return false;
        }
        // Event type filter: if any types selected, event must match one of them
        if (filters.event_type && filters.event_type.length > 0) {
            if (!filters.event_type.includes(eventData.event_type)) return false;
        }
        
        // Date bucket filter - special handling for recurring events and multi-day events
        if (filters.date_bucket && filters.date_bucket !== 'this_month') {
            // 'this_month' is handled by date_month filter below
            if (eventData.is_recurring && eventData.recurrence_pattern) {
                // Recurring events: check if pattern matches the bucket
                if (!recurringMatchesDateBucket(eventData.recurrence_pattern, filters.date_bucket)) {
                    return false;
                }
            } else {
                // Non-recurring: check if date(s) match the bucket
                // For 'past': ALL dates must be in the past (multi-day events with future dates shouldn't appear)
                // For other buckets: ANY date matching is sufficient
                const datesToCheck = eventData.event_dates && eventData.event_dates.length > 0 
                    ? eventData.event_dates 
                    : (eventData.event_date ? [eventData.event_date] : []);
                
                if (datesToCheck.length === 0) return false;
                
                let matchesBucket;
                if (filters.date_bucket === 'past') {
                    // Past bucket: ALL dates must be in the past
                    matchesBucket = datesToCheck.every(dateStr => {
                        const bucket = computeDateBucket(dateStr);
                        return bucket === 'past';
                    });
                } else {
                    // Other buckets: ANY date matching is sufficient
                    matchesBucket = datesToCheck.some(dateStr => {
                        const bucket = computeDateBucket(dateStr);
                        return bucket === filters.date_bucket;
                    });
                }
                
                if (!matchesBucket) return false;
            }
        }
        
        // Month filter - special handling for recurring events and multi-day events
        if (filters.date_month) {
            // If it's a recurring event, check if it would have occurrences in the selected month
            if (eventData.is_recurring && eventData.recurrence_pattern) {
                if (!recurringMatchesMonth(eventData.recurrence_pattern, filters.date_month)) {
                    return false;
                }
                // Recurring event matches the month - include it
            } else {
                // Non-recurring: check if ANY date matches the selected month
                const datesToCheck = eventData.event_dates && eventData.event_dates.length > 0 
                    ? eventData.event_dates 
                    : (eventData.event_date ? [eventData.event_date] : []);
                
                if (datesToCheck.length === 0) return false;
                
                const matchesMonth = datesToCheck.some(dateStr => {
                    const monthStr = dateStr.slice(0, 7); // YYYY-MM
                    return monthStr === filters.date_month;
                });
                
                if (!matchesMonth) return false;
            }
        }
        
        // Specific dates filter - special handling for recurring events and multi-day events
        if (filters.dates && filters.dates.length > 0) {
            if (eventData.is_recurring && eventData.recurrence_pattern) {
                // Check if any of the selected dates match the recurrence pattern
                const matchesAnyDate = filters.dates.some(dateStr => 
                    recurringMatchesDate(eventData.recurrence_pattern, dateStr)
                );
                if (!matchesAnyDate) return false;
            } else {
                // Non-recurring: check if ANY event date matches any of the selected dates
                const datesToCheck = eventData.event_dates && eventData.event_dates.length > 0 
                    ? eventData.event_dates 
                    : (eventData.event_date ? [eventData.event_date] : []);
                
                if (datesToCheck.length === 0) return false;
                
                const matchesAnyDate = datesToCheck.some(eventDate => 
                    filters.dates.includes(eventDate)
                );
                
                if (!matchesAnyDate) return false;
            }
        }
        
        if (filters.is_recurring !== null && filters.is_recurring !== undefined) {
            // Filter by recurring status
            if (filters.is_recurring && !eventData.is_recurring) return false;
            if (!filters.is_recurring && eventData.is_recurring) return false;
        }
        
        if (filters.is_multi_day !== null && filters.is_multi_day !== undefined) {
            // Filter by multi-day status
            if (filters.is_multi_day && !eventData.is_multi_day) return false;
            if (!filters.is_multi_day && eventData.is_multi_day) return false;
        }
        
        return true;
    }
    
    /**
     * Compute available option sets from a filtered event list.
     * @param {Array} filteredEvents - Events that match current filters
     * @returns {Object} Sets of allowed values per filter type
     */
    function computeAvailableOptions(filteredEvents) {
        const available = {
            cities: new Set(),
            event_types: new Set()
        };
        
        filteredEvents.forEach(evt => {
            if (evt.city) available.cities.add(evt.city);
            if (evt.event_type) available.event_types.add((evt.event_type || '').toLowerCase());
        });
        
        return available;
    }
    
    /**
     * Show/hide filter options based on availability while keeping active selections visible.
     * @param {string} filterType - Filter category (city, event_type)
     * @param {Set} allowedSet - Allowed values for the category
     */
    function updateOptionVisibility(filterType, allowedSet) {
        document.querySelectorAll(`[data-filter-type="${filterType}"]`).forEach(item => {
            const value = (item.dataset.filterValue || '').toLowerCase();
            const searchHidden = item.dataset.searchHidden === 'true';
            const hasAvailability = allowedSet.size === 0 || allowedSet.has(value);
            
            item.style.display = searchHidden ? 'none' : '';
            item.classList.toggle('filter-option-dim', !hasAvailability && !searchHidden);
        });
    }
    
    /**
     * Update option visibility for all dependent filters.
     * @param {Array} matchingEvents - Events currently matching filters
     */
    function updateAvailableOptions(matchingEvents) {
        const available = computeAvailableOptions(matchingEvents);
        updateOptionVisibility('city', available.cities);
        updateOptionVisibility('event_type', available.event_types);
    }
    
    /**
     * Toggle panel visibility with animation classes.
     * @param {Element} panel - Panel element
     * @param {boolean} show - Whether to show the panel
     */
    function togglePanel(panel, show) {
        panel.classList.toggle('is-hidden', !show);
        panel.classList.toggle('is-visible', show);
    }
    
    /**
     * Control panel visibility based on selection dependencies.
     */
    function updateSectionVisibility() {
        const typePanel = document.querySelector('[data-filter-panel="type"]');
        if (typePanel) togglePanel(typePanel, true);
    }
    
    /**
     * Apply filters to all event cards and update dependent UI.
     */
    function applyFilters() {
        if (!posterWall) return;
        
        // Update visibility of filter options (hide unselected when one is selected)
        updateFilterVisibility();
        
        let visibleCount = 0;
        const matchingEvents = [];
        
        eventsData.forEach(evt => {
            const matches = eventMatchesFilters(evt, activeFilters);
            // The node is the .poster-card element, we need to find its wrapper
            const cardWrapper = evt.node.closest('.poster-card-wrapper');
            
            if (matches) {
                if (cardWrapper) cardWrapper.style.display = '';
                visibleCount++;
                matchingEvents.push(evt);
            } else {
                if (cardWrapper) cardWrapper.style.display = 'none';
            }
        });
        
        updateAvailableOptions(matchingEvents);
        // Update filter tag visibility based on available options in filtered results
        const available = computeAvailableOptions(matchingEvents);
        updateFilterTagAvailability(available.event_types);
        updateSectionVisibility();
        
        // Show/hide no results message
        if (noResults) {
            noResults.style.display = (visibleCount === 0 && hasActiveFilters()) ? 'block' : 'none';
        }
        
        // Show/hide clear all button
        if (clearAllBtn) {
            clearAllBtn.style.display = hasActiveFilters() ? 'inline' : 'none';
        }
        
        // Show/hide "or ADD EVENT" - only visible when filters are at baseline state
        const orSeparator = document.querySelector('.filter-or-separator');
        const addEventBtn = document.getElementById('nav-add-event');
        const isBaseline = !hasActiveFilters();
        if (orSeparator) {
            orSeparator.style.display = isBaseline ? '' : 'none';
        }
        if (addEventBtn) {
            addEventBtn.style.display = isBaseline ? '' : 'none';
        }
        
        // Update filter tag active states
        updateFilterTagStates();
        
        // Update URL hash
        updateHash();
        
        // Dispatch custom event for past events marker
        window.dispatchEvent(new CustomEvent('filtersApplied'));
    }
    
    /**
     * Update filter tag visibility based on available event types in filtered results.
     * Hides event type filter tags that don't appear in any of the filtered events.
     * 
     * @param {Set} availableEventTypes - Set of event types available in filtered results
     */
    function updateFilterTagAvailability(availableEventTypes) {
        const typeTags = document.querySelectorAll('.filter-tag-type');
        const hasActiveFilters = (activeFilters.event_type && activeFilters.event_type.length > 0) ||
                                activeFilters.city.length > 0 ||
                                activeFilters.date_bucket !== null || 
                                activeFilters.date_month !== null || 
                                activeFilters.dates.length > 0;
        
        // Only hide unavailable tags when filters are active
        if (hasActiveFilters && availableEventTypes.size > 0) {
            typeTags.forEach(tag => {
                const tagValue = (tag.dataset.filterValue || '').toLowerCase();
                const isSelected = tag.classList.contains('filter-tag-selected');
                const isAvailable = availableEventTypes.has(tagValue);
                
                // Hide if not available in filtered results, unless it's the currently selected filter
                tag.classList.toggle('filter-tag-hidden', !isAvailable && !isSelected);
            });
        } else {
            // No filters active or no events - show all tags
            typeTags.forEach(tag => {
                // Only remove hidden class if it was hidden due to availability
                // Don't remove if hidden due to selection logic (handled by updateFilterVisibility)
                if (!tag.classList.contains('filter-tag-selected')) {
                    tag.classList.remove('filter-tag-hidden');
                }
            });
        }
    }
    
    /**
     * Update active state of all filter tags.
     */
    function updateFilterTagStates() {
        document.querySelectorAll('.filter-tag').forEach(tag => {
            const filterType = tag.dataset.filterType;
            const filterValue = (tag.dataset.filterValue || '').toLowerCase();
            let isActive = false;
            
            if (filterType === 'city') {
                isActive = activeFilters.city && activeFilters.city.includes(filterValue);
            } else if (filterType === 'event_type') {
                isActive = activeFilters.event_type && activeFilters.event_type.includes(filterValue);
            } else if (filterType === 'date_bucket') {
                isActive = activeFilters.date_bucket === filterValue;
            } else if (filterType === 'is_recurring') {
                isActive = activeFilters.is_recurring === (filterValue === 'true');
            } else if (filterType === 'is_multi_day') {
                isActive = activeFilters.is_multi_day === (filterValue === 'true');
            }
            
            tag.classList.toggle('filter-tag-active', isActive);
        });
        
        // Update dropdown items too
        document.querySelectorAll('.filter-dropdown-item').forEach(item => {
            const filterType = item.dataset.filterType;
            const filterValue = (item.dataset.filterValue || '').toLowerCase();
            let isActive = false;
            
            if (filterType === 'city') {
                isActive = activeFilters.city === filterValue;
            }
            
            item.classList.toggle('filter-dropdown-item-active', isActive);
        });
    }
    
    /**
     * Toggle a filter value.
     */
    function toggleFilter(filterType, filterValue, isMultiSelect = false) {
        // Handle boolean filters (is_recurring, is_multi_day)
        if (filterType === 'is_recurring') {
            const boolValue = filterValue === 'true';
            if (activeFilters[filterType] === boolValue) {
                activeFilters[filterType] = null;
            } else {
                activeFilters[filterType] = boolValue;
            }
            updateFilterTagStates();
            checkDirty();
            return;
        }
        
        filterValue = filterValue.toLowerCase();
        
        // Multi-select for event_type: add/remove from array
        if (filterType === 'event_type') {
            const index = activeFilters.event_type.indexOf(filterValue);
            if (index > -1) {
                // Remove from array
                activeFilters.event_type.splice(index, 1);
            } else {
                // Add to array
                activeFilters.event_type.push(filterValue);
            }
            updateEventTypeDisplay();
            updateFilterTagStates();
            updateFilterVisibility();
            applyFilters();
            checkDirty();
            return;
        }
        
        // Single-select: toggle off if same value
        if (activeFilters[filterType] === filterValue) {
            activeFilters[filterType] = null;
        } else {
            activeFilters[filterType] = filterValue;
        }
        
        // If date bucket selected, clear month and vice versa
        if (filterType === 'date_bucket' && activeFilters[filterType]) {
            activeFilters.date_month = null;
            activeFilters.dates = [];
            if (selectedDateDisplay) selectedDateDisplay.style.display = 'none';
            if (monthToggle) monthToggle.classList.remove('filter-tag-hidden');
            if (calendarPicker) {
                calendarPicker.classList.remove('is-visible');
                setTimeout(() => { calendarPicker.style.display = 'none'; }, 300);
            }
        }
        
        // Apply filters immediately
        applyFilters();
        updateFilterTagStates();
        updateFilterVisibility(); // Ensure dependent UI updates (like hiding other buckets)
        checkDirty();
    }

    /**
     * City Picker Modal System
     */
    const cityToggle = document.getElementById('filter-city-toggle');
    const cityPicker = document.getElementById('city-picker');
    const cityPickerBackdrop = document.getElementById('city-picker-backdrop');
    const cityPickerInput = document.getElementById('city-picker-input');
    const cityPickerOptions = document.getElementById('city-picker-options');
    const cityPickerDone = document.getElementById('city-picker-done');
    const cityContainer = document.getElementById('city-container');

    function renderCityOptions(filterText = '') {
        if (!cityPickerOptions) return;
        
        cityPickerOptions.innerHTML = '';
        const normalizedFilter = filterText.toLowerCase().trim();
        
        // Filter cities
        const matches = allCities.filter(city => 
            !normalizedFilter || city.toLowerCase().includes(normalizedFilter)
        );
        
        if (matches.length === 0) {
            const noMatch = document.createElement('div');
            noMatch.className = 'filter-no-results-text';
            noMatch.textContent = 'No cities found';
            noMatch.style.padding = '1em';
            noMatch.style.color = 'var(--fg-tertiary)';
            noMatch.style.textAlign = 'center';
            cityPickerOptions.appendChild(noMatch);
            return;
        }
        
        matches.forEach(city => {
            const isSelected = activeFilters.city.includes(city.toLowerCase());
            const option = document.createElement('a');
            option.href = '#';
            option.className = `event-type-option${isSelected ? ' event-type-option-active' : ''}`;
            option.dataset.filterValue = city;
            option.textContent = city.toUpperCase();
            
            // Apply consistent city color (matches poster city colors)
            const cityColor = cityToColor(city);
            option.style.setProperty('--city-color', cityColor);
            
            option.addEventListener('click', (e) => {
                e.preventDefault();
                toggleCitySelection(city);
                // Update active state immediately
                option.classList.toggle('event-type-option-active');
            });
            
            cityPickerOptions.appendChild(option);
        });
    }

    function toggleCitySelection(city) {
        const normalized = city.toLowerCase().trim();
        const index = activeFilters.city.indexOf(normalized);
        
        if (index > -1) {
            activeFilters.city.splice(index, 1);
        } else {
            activeFilters.city.push(normalized);
        }
        
        renderCityTags();
        applyFilters();
        checkDirty();
    }

    function renderCityTags() {
        if (!cityContainer || !cityToggle) return;
        
        // Remove existing city tags
        cityContainer.querySelectorAll('.filter-city-tag').forEach(t => t.remove());
        
        const count = activeFilters.city.length;
        
        if (count === 0) {
            // No cities selected - show toggle
            cityToggle.style.display = '';
            cityToggle.textContent = "PICK CITY";
            cityToggle.classList.remove('filter-tag-active');
            
            // Remove expanded class from filter bar
            const filterBar = document.querySelector('.glass-filter-bar');
            if (filterBar) {
                // Check if other filters are active before removing class
                const hasEventTypes = activeFilters.event_type && activeFilters.event_type.length > 0;
                if (!hasEventTypes) {
                    // We might need separate classes for city vs event type expansion?
                    // For now, let's assume 'has-event-selection' covers both or we need a new one.
                    // The CSS uses 'has-event-selection' to remove background image/gradient.
                    // If we want consistent behavior, we should use it for cities too?
                    // Actually, let's leave it as is for now, user didn't ask for expanded style for cities specifically, 
                    // but consistency suggests it.
                }
            }
            return;
        }
        
        // Hide toggle
        cityToggle.style.display = 'none';
        
        if (count === 1) {
            // Single city: show city name with consistent color
            const city = activeFilters.city[0];
            const tag = document.createElement('span');
            tag.className = 'filter-city-tag filter-tag'; // Use filter-tag base class
            
            // Use consistent city color (matches poster city colors)
            const cityColor = cityToColor(city);
            tag.style.borderColor = cityColor;
            tag.style.color = cityColor;
            tag.style.background = 'rgba(0, 0, 0, 0.3)';
            
            tag.innerHTML = `${city.toUpperCase()}`;
            
            // Add click handler to reopen picker
            tag.addEventListener('click', (e) => {
                e.preventDefault();
                e.stopPropagation();
                openCityPicker();
            });
            
            cityContainer.appendChild(tag);
        } else {
            // Multiple cities: show summary count
            const tag = document.createElement('span');
            tag.className = 'filter-city-tag filter-tag filter-summary-tag';
            tag.innerHTML = `${count} CITIES`;
            
            // Clicking summary opens picker
            tag.addEventListener('click', (e) => {
                e.preventDefault();
                e.stopPropagation();
                openCityPicker();
            });
            
            cityContainer.appendChild(tag);
        }
    }

    function removeCity(city) {
        const normalized = city.toLowerCase().trim();
        activeFilters.city = activeFilters.city.filter(c => c !== normalized);
        renderCityTags();
        applyFilters();
        checkDirty();
    }

    function openCityPicker() {
        if (!cityPicker) return;
        
        // Populate options (reset search)
        if (cityPickerInput) cityPickerInput.value = '';
        renderCityOptions();
        
        cityPicker.style.display = 'block';
        if (cityPickerBackdrop) {
            cityPickerBackdrop.style.display = 'block';
            void cityPickerBackdrop.offsetWidth;
            cityPickerBackdrop.classList.add('is-visible');
        }
        
        // Animation
        const originalTransition = cityPicker.style.transition;
        cityPicker.style.setProperty('transition', 'none', 'important');
        void cityPicker.offsetWidth;
        cityPicker.classList.add('is-visible');
        cityPicker.style.setProperty('opacity', '1', 'important');
        cityPicker.style.setProperty('transform', 'translate(-50%, -50%) scale(1)', 'important');
        cityPicker.style.setProperty('pointer-events', 'auto', 'important');
        cityPicker.style.setProperty('z-index', '10000', 'important');
        
        requestAnimationFrame(() => {
            cityPicker.style.setProperty('transition', originalTransition || '', 'important');
        });
        
        // Focus search input
        if (cityPickerInput) {
            setTimeout(() => cityPickerInput.focus(), 100);
        }
    }

    function closeCityPicker() {
        if (!cityPicker) return;
        
        cityPicker.classList.remove('is-visible');
        if (cityPickerBackdrop) cityPickerBackdrop.classList.remove('is-visible');
        
        setTimeout(() => {
            if (!cityPicker.classList.contains('is-visible')) {
                cityPicker.style.display = 'none';
                if (cityPickerBackdrop) cityPickerBackdrop.style.display = 'none';
            }
        }, 300);
    }

    /**
     * Hide/show filter options based on active selections.
     */
    function updateFilterVisibility() {
        const cityText = document.querySelector('.filter-sentence-text');
        const cityContainer = document.getElementById('city-container');
        const recurringTag = document.querySelector('.filter-tag-recurring');
        const multiDayTag = document.querySelector('.filter-tag-multi-day');
        
        const hasSelectedCities = activeFilters.city && activeFilters.city.length > 0;
        const hasTypeSelected = activeFilters.event_type && activeFilters.event_type.length > 0;
        const hasDateSelected = activeFilters.date_bucket !== null || activeFilters.date_month !== null || activeFilters.dates.length > 0;
        const hasDateSelection = !!activeFilters.date_month || activeFilters.dates.length > 0;
        
        // Always hide "in" text
        if (cityText) {
            cityText.style.display = 'none';
        }
        
        // Event type tags: show all, mark selected (multi-select)
        const typeTags = document.querySelectorAll('.filter-tag-type');
        typeTags.forEach(tag => {
            const tagValue = (tag.dataset.filterValue || '').toLowerCase();
            const isSelected = activeFilters.event_type && activeFilters.event_type.includes(tagValue);
            tag.classList.toggle('filter-tag-selected', isSelected);
            tag.classList.remove('filter-tag-hidden');
        });
        
        // Date bucket tags: show all, mark selected
        const dateTags = document.querySelectorAll('.filter-tag-date[data-filter-type="date_bucket"]');
        dateTags.forEach(tag => {
            const isSelected = tag.dataset.filterValue === activeFilters.date_bucket;
            tag.classList.toggle('filter-tag-selected', isSelected);
            tag.classList.remove('filter-tag-hidden');
        });
        
        // Month toggle: show
        if (monthToggle) {
            monthToggle.classList.remove('filter-tag-hidden');
        }
        
        // Recurring/Multi-day: show all
        if (recurringTag) {
            recurringTag.classList.remove('filter-tag-hidden');
        }
        if (multiDayTag) {
            multiDayTag.classList.remove('filter-tag-hidden');
        }
        
        // City: show container
        if (cityContainer) {
            cityContainer.style.display = '';
        }
    }

    
    /**
     * Clear all filters and reset to editing mode.
     */
    function clearAllFilters() {
        activeFilters.city = [];
        activeFilters.event_type = [];
        activeFilters.date_bucket = null;
        activeFilters.date_month = null;
        activeFilters.dates = [];
        activeFilters.is_recurring = null;
        activeFilters.is_multi_day = null;
        renderCityTags();
        updateDateDisplay();
        
        // Clear month selection UI
        if (selectedDateDisplay) selectedDateDisplay.style.display = 'none';
        if (monthToggle) monthToggle.classList.remove('filter-tag-hidden');
        if (calendarPicker) {
            calendarPicker.classList.remove('is-visible');
            setTimeout(() => { calendarPicker.style.display = 'none'; }, 300);
        }
        // Close event type picker if open
        if (eventTypePicker) {
            eventTypePicker.classList.remove('is-visible');
            setTimeout(() => { eventTypePicker.style.display = 'none'; }, 300);
        }
        if (eventTypeBackdrop) {
            eventTypeBackdrop.classList.remove('is-visible');
            setTimeout(() => { eventTypeBackdrop.style.display = 'none'; }, 300);
        }
        
        // Immediately apply cleared filters to show all posters
        applyFilters();
        saveCurrentState();
        updateFilterTagStates();
        updateFilterVisibility();
        updateEventTypeDisplay();
        // checkDirty() not needed after saveCurrentState() since state is clean
    }
    
    /**
     * Initialize filter tag click handlers.
     */
    function initFilterTags() {
        document.querySelectorAll('.filter-tag').forEach(tag => {
            tag.addEventListener('click', function(e) {
                e.preventDefault();
                
                const filterType = this.dataset.filterType;
                const filterValue = this.dataset.filterValue;
                const isMultiSelect = this.classList.contains('filter-tag-multiselect');
                
                if (filterType && filterValue) {
                    toggleFilter(filterType, filterValue, isMultiSelect);
                }
            });
        });
        
        // Dropdown items
        document.querySelectorAll('.filter-dropdown-item').forEach(item => {
            item.addEventListener('click', function(e) {
                e.preventDefault();
                
                const filterType = this.dataset.filterType;
                const filterValue = this.dataset.filterValue;
                
                if (filterType && filterValue) {
                    toggleFilter(filterType, filterValue, false);
                    
                    // Close dropdown after selection
                    const dropdown = this.closest('.filter-dropdown');
                    if (dropdown) dropdown.style.display = 'none';
                }
            });
        });

        // Render initial city tags
        renderCityTags();
    }
    
    /**
     * Initialize clear buttons.
     */
    function initClearButtons() {
        if (clearAllBtn) {
            clearAllBtn.addEventListener('click', function(e) {
                e.preventDefault();
                clearAllFilters();
            });
        }
        
        if (noResultsClearBtn) {
            noResultsClearBtn.addEventListener('click', function(e) {
                e.preventDefault();
                clearAllFilters();
            });
        }
    }
    
    /**
     * Initialize dropdown toggles.
     */
    function initDropdowns() {
        document.querySelectorAll('.filter-dropdown-toggle').forEach(toggle => {
            toggle.addEventListener('click', function(e) {
                e.preventDefault();
                e.stopPropagation();
                
                const dropdownId = this.dataset.dropdown;
                const dropdown = document.getElementById(`dropdown-${dropdownId}`);
                
                if (dropdown) {
                    // Close all other dropdowns
                    document.querySelectorAll('.filter-dropdown').forEach(d => {
                        if (d !== dropdown) d.style.display = 'none';
                    });
                    
                    dropdown.style.display = dropdown.style.display === 'none' ? 'block' : 'none';
                }
            });
        });
        
        // Close dropdowns when clicking outside
        document.addEventListener('click', function(e) {
            if (!e.target.closest('.filter-dropdown') && !e.target.closest('.filter-dropdown-toggle')) {
                document.querySelectorAll('.filter-dropdown').forEach(d => d.style.display = 'none');
            }
        });
    }
    
    /**
     * Initialize expandable sections (genres).
     */
    function initExpandables() {
        document.querySelectorAll('.filter-expand-toggle').forEach(toggle => {
            toggle.addEventListener('click', function(e) {
                e.preventDefault();
                e.stopPropagation();
                
                const expandId = this.dataset.expand;
                const expandable = document.getElementById(`expand-${expandId}`);
                
                if (expandable) {
                    expandable.style.display = expandable.style.display === 'none' ? 'block' : 'none';
                }
            });
        });
    }
    
    /**
     * Initialize search inputs for filtering dropdown/expandable content.
     */
    function initSearchInputs() {
        document.querySelectorAll('.filter-search-input').forEach(input => {
            input.addEventListener('input', function() {
                const searchTerm = this.value.toLowerCase().trim();
                const targetList = this.dataset.searchTarget;
                const content = document.querySelector(`[data-search-list="${targetList}"]`);
                
                if (content) {
                    content.querySelectorAll('.filter-dropdown-item, .filter-tag').forEach(item => {
                        const text = item.textContent.toLowerCase();
                        const matches = text.includes(searchTerm);
                        item.dataset.searchHidden = matches ? 'false' : 'true';
                        item.style.display = matches ? '' : 'none';
                        if (!matches) {
                            item.classList.remove('filter-option-dim');
                        }
                    });
                }
            });
        });
    }
    
    /**
     * Initialize all filter functionality.
     */
    function initFilters() {
        // Parse filters from URL hash first
        parseHashFilters();
        
        // Initialize UI handlers
        initFilterTags();
        initClearButtons();
        initDropdowns();
        initExpandables();
        initSearchInputs();

        // Initialize calendar event listeners
        if (monthToggle && calendarPicker) {
            monthToggle.addEventListener('click', (e) => {
                e.preventDefault();
                // Use class for visibility to trigger CSS transitions
                const isVisible = calendarPicker.classList.contains('is-visible');
                
                if (isVisible) {
                    // Close calendar
                    calendarPicker.classList.remove('is-visible');
                    if (calendarBackdrop) calendarBackdrop.classList.remove('is-visible');
                    setTimeout(() => {
                        if (!calendarPicker.classList.contains('is-visible')) {
                            calendarPicker.style.display = 'none';
                        }
                    }, 300); // Match CSS transition duration
                } else {
                    // Open calendar
                    calendarPicker.style.display = 'block';
                    if (calendarBackdrop) {
                        calendarBackdrop.style.display = 'block';
                        void calendarBackdrop.offsetWidth; // Force reflow
                        calendarBackdrop.classList.add('is-visible');
                    }
                    // Temporarily disable transition to ensure immediate application
                    const originalTransition = calendarPicker.style.transition;
                    calendarPicker.style.setProperty('transition', 'none', 'important');
                    // Force reflow
                    void calendarPicker.offsetWidth;
                    calendarPicker.classList.add('is-visible');
                    // Force styles directly via JavaScript to ensure they apply
                    // Use !important via setProperty to override any CSS rules
                    calendarPicker.style.setProperty('opacity', '1', 'important');
                    calendarPicker.style.setProperty('transform', 'translate(-50%, -50%) scale(1)', 'important');
                    calendarPicker.style.setProperty('pointer-events', 'auto', 'important');
                    calendarPicker.style.setProperty('z-index', '10000', 'important'); // Ensure above all posters
                    // Re-enable transition after a frame
                    requestAnimationFrame(() => {
                        calendarPicker.style.setProperty('transition', originalTransition || '', 'important');
                    });
                    
                    // Update calendar bucket button active states based on current filters
                    document.querySelectorAll('.calendar-bucket-btn').forEach(btn => {
                        const filterValue = btn.dataset.filterValue;
                        btn.classList.remove('calendar-bucket-active');
                        
                        // Check if this button matches the active filter
                        if (activeFilters.date_bucket === filterValue) {
                            btn.classList.add('calendar-bucket-active');
                        } else if (filterValue === 'this_month' && activeFilters.date_month) {
                            // Also check for date_month for backward compatibility
                            const currentMonthStr = `${calendarViewDate.getFullYear()}-${String(calendarViewDate.getMonth() + 1).padStart(2, '0')}`;
                            if (activeFilters.date_month === currentMonthStr) {
                                btn.classList.add('calendar-bucket-active');
                            }
                        }
                    });
                    
                    // Reset to current month and render calendar
                    calendarViewDate = new Date();
                    renderCalendar();
                }
                
                // Toggle active state on the button itself for visual feedback
                monthToggle.classList.toggle('filter-tag-active', !isVisible);
            });
        }

        // calendar-select-month button removed - functionality moved to "THIS MONTH" button

        // Initialize event type picker event listeners
        if (eventTypeToggle && eventTypePicker) {
            eventTypeToggle.addEventListener('click', (e) => {
                e.preventDefault();
                // Use class for visibility to trigger CSS transitions
                const isVisible = eventTypePicker.classList.contains('is-visible');
                
                if (isVisible) {
                    // Close event type picker
                    eventTypePicker.classList.remove('is-visible');
                    if (eventTypeBackdrop) eventTypeBackdrop.classList.remove('is-visible');
                    setTimeout(() => {
                        if (!eventTypePicker.classList.contains('is-visible')) {
                            eventTypePicker.style.display = 'none';
                        }
                    }, 300); // Match CSS transition duration
                } else {
                    // Open event type picker
                    eventTypePicker.style.display = 'block';
                    if (eventTypeBackdrop) {
                        eventTypeBackdrop.style.display = 'block';
                        void eventTypeBackdrop.offsetWidth; // Force reflow
                        eventTypeBackdrop.classList.add('is-visible');
                    }
                    // Temporarily disable transition to ensure immediate application
                    const originalTransition = eventTypePicker.style.transition;
                    eventTypePicker.style.setProperty('transition', 'none', 'important');
                    // Force reflow
                    void eventTypePicker.offsetWidth;
                    eventTypePicker.classList.add('is-visible');
                    // Force styles directly via JavaScript to ensure they apply
                    eventTypePicker.style.setProperty('opacity', '1', 'important');
                    eventTypePicker.style.setProperty('transform', 'translate(-50%, -50%) scale(1)', 'important');
                    eventTypePicker.style.setProperty('pointer-events', 'auto', 'important');
                    eventTypePicker.style.setProperty('z-index', '10000', 'important');
                    // Re-enable transition after a frame
                    requestAnimationFrame(() => {
                        eventTypePicker.style.setProperty('transition', originalTransition || '', 'important');
                    });
                    
                    // Update event type option active states based on current filters
                    document.querySelectorAll('.event-type-option').forEach(option => {
                        const filterValue = (option.dataset.filterValue || '').toLowerCase();
                        option.classList.toggle('event-type-option-active', activeFilters.event_type && activeFilters.event_type.includes(filterValue));
                    });
                }
                
                // Toggle active state on the button itself for visual feedback
                eventTypeToggle.classList.toggle('filter-tag-active', !isVisible);
            });
        }

        // Close event type picker when clicking backdrop
        if (eventTypeBackdrop && eventTypePicker) {
            eventTypeBackdrop.addEventListener('click', (e) => {
                if (e.target === eventTypeBackdrop) {
                    eventTypePicker.classList.remove('is-visible');
                    eventTypeBackdrop.classList.remove('is-visible');
                    setTimeout(() => {
                        if (!eventTypePicker.classList.contains('is-visible')) {
                            eventTypePicker.style.display = 'none';
                            eventTypeBackdrop.style.display = 'none';
                        }
                    }, 300);
                }
            });
        }
        
        // Close event type picker when clicking Done button
        const eventTypePickerDone = document.getElementById('event-type-picker-done');
        if (eventTypePickerDone && eventTypePicker) {
            eventTypePickerDone.addEventListener('click', (e) => {
                e.preventDefault();
                e.stopPropagation();
                eventTypePicker.classList.remove('is-visible');
                if (eventTypeBackdrop) {
                    eventTypeBackdrop.classList.remove('is-visible');
                }
                setTimeout(() => {
                    if (!eventTypePicker.classList.contains('is-visible')) {
                        eventTypePicker.style.display = 'none';
                        if (eventTypeBackdrop) eventTypeBackdrop.style.display = 'none';
                    }
                }, 300);
            });
        }

        // Initialize city picker listeners
        if (cityToggle) {
            cityToggle.addEventListener('click', (e) => {
                e.preventDefault();
                if (cityPicker.classList.contains('is-visible')) {
                    closeCityPicker();
                } else {
                    openCityPicker();
                }
            });
        }

        if (cityPickerBackdrop) {
            cityPickerBackdrop.addEventListener('click', (e) => {
                if (e.target === cityPickerBackdrop) {
                    closeCityPicker();
                }
            });
        }

        if (cityPickerDone) {
            cityPickerDone.addEventListener('click', (e) => {
                e.preventDefault();
                e.stopPropagation();
                closeCityPicker();
            });
        }

        if (cityPickerInput) {
            cityPickerInput.addEventListener('input', (e) => {
                renderCityOptions(e.target.value);
            });
        }

        // Handle event type option clicks - multi-select behavior
        document.querySelectorAll('.event-type-option').forEach(option => {
            option.addEventListener('click', function(e) {
                e.preventDefault();
                e.stopPropagation();
                
                const filterType = this.dataset.filterType;
                const filterValue = this.dataset.filterValue;
                
                if (filterType === 'event_type') {
                    // Toggle event type (add/remove from array)
                    const normalizedValue = filterValue.toLowerCase();
                    const index = activeFilters.event_type.indexOf(normalizedValue);
                    
                    if (index > -1) {
                        // Remove from array
                        activeFilters.event_type.splice(index, 1);
                    } else {
                        // Add to array
                        activeFilters.event_type.push(normalizedValue);
                    }
                    
                    // Update display
                    updateEventTypeDisplay();
                    updateFilterTagStates();
                    
                    // Update active state in picker (don't close - allow multiple selections)
                    this.classList.toggle('event-type-option-active', activeFilters.event_type.includes(normalizedValue));
                    
                    checkDirty();
                }
            });
        });

        // Close calendar when clicking backdrop
        if (calendarBackdrop && calendarPicker) {
            calendarBackdrop.addEventListener('click', (e) => {
                if (e.target === calendarBackdrop) {
                    calendarPicker.classList.remove('is-visible');
                    calendarBackdrop.classList.remove('is-visible');
                    setTimeout(() => {
                        if (!calendarPicker.classList.contains('is-visible')) {
                            calendarPicker.style.display = 'none';
                            calendarBackdrop.style.display = 'none';
                        }
                    }, 300);
                }
            });
        }

        // Handle calendar bucket button clicks
        document.querySelectorAll('.calendar-bucket-btn').forEach(btn => {
            btn.addEventListener('click', function(e) {
                e.preventDefault();
                e.stopPropagation();
                
                const filterType = this.dataset.filterType;
                const filterValue = this.dataset.filterValue;
                
                if (filterType === 'date_bucket') {
                    // Handle "THIS MONTH" the same way as other buckets for consistency
                    if (filterValue === 'this_month') {
                        // Clear other date filters
                        activeFilters.date_month = null;
                        activeFilters.dates = [];
                        
                        // Toggle date bucket
                        if (activeFilters.date_bucket === filterValue) {
                            activeFilters.date_bucket = null;
                        } else {
                            activeFilters.date_bucket = filterValue;
                            // Also set date_month for backward compatibility with selectMonth logic
                            activeFilters.date_month = `${calendarViewDate.getFullYear()}-${String(calendarViewDate.getMonth() + 1).padStart(2, '0')}`;
                        }
                        
                        // Update active states
                        document.querySelectorAll('.calendar-bucket-btn').forEach(b => {
                            b.classList.remove('calendar-bucket-active');
                        });
                        if (activeFilters.date_bucket === filterValue) {
                            this.classList.add('calendar-bucket-active');
                        }
                        
                        // Apply filters immediately
                        applyFilters();
                        updateDateDisplay();
                        
                        // Close calendar after a brief delay so user can see the selection
                        setTimeout(() => {
                            if (calendarPicker) {
                                calendarPicker.classList.remove('is-visible');
                            }
                            if (calendarBackdrop) {
                                calendarBackdrop.classList.remove('is-visible');
                            }
                            setTimeout(() => {
                                if (calendarPicker && !calendarPicker.classList.contains('is-visible')) {
                                    calendarPicker.style.display = 'none';
                                }
                                if (calendarBackdrop && !calendarBackdrop.classList.contains('is-visible')) {
                                    calendarBackdrop.style.display = 'none';
                                }
                            }, 300);
                        }, 200); // Brief delay to show active state
                        return;
                    }
                    
                    // Handle other date buckets (today, this_week, next_week)
                    // Clear other date filters
                    activeFilters.date_month = null;
                    activeFilters.dates = [];
                    
                    // Toggle date bucket
                    if (activeFilters.date_bucket === filterValue) {
                        activeFilters.date_bucket = null;
                    } else {
                        activeFilters.date_bucket = filterValue;
                    }
                    
                    // Update active states
                    document.querySelectorAll('.calendar-bucket-btn').forEach(b => {
                        b.classList.remove('calendar-bucket-active');
                    });
                    if (activeFilters.date_bucket === filterValue) {
                        this.classList.add('calendar-bucket-active');
                    }
                    
                    // Apply filters immediately
                    applyFilters();
                    updateDateDisplay();
                    
                    // Close calendar after a brief delay so user can see the selection
                    setTimeout(() => {
                        calendarPicker.classList.remove('is-visible');
                        if (calendarBackdrop) {
                            calendarBackdrop.classList.remove('is-visible');
                        }
                        setTimeout(() => {
                            if (!calendarPicker.classList.contains('is-visible')) {
                                calendarPicker.style.display = 'none';
                                if (calendarBackdrop) calendarBackdrop.style.display = 'none';
                            }
                        }, 300);
                    }, 200); // Brief delay to show active state
                }
            });
        });

        // Click on selected date display to reopen calendar
        if (selectedDateDisplay && calendarPicker) {
            selectedDateDisplay.addEventListener('click', (e) => {
                e.preventDefault();
                const isVisible = calendarPicker.classList.contains('is-visible');
                
                if (isVisible) {
                    calendarPicker.classList.remove('is-visible');
                    setTimeout(() => {
                        if (!calendarPicker.classList.contains('is-visible')) {
                            calendarPicker.style.display = 'none';
                        }
                    }, 300);
                } else {
                    calendarPicker.style.display = 'block';
                    void calendarPicker.offsetWidth; // Force reflow
                    calendarPicker.classList.add('is-visible');
                    renderCalendar();
                }
            });
        }
        
        if (calendarPrev) {
            calendarPrev.addEventListener('click', () => {
                calendarViewDate.setMonth(calendarViewDate.getMonth() - 1);
                renderCalendar();
            });
        }
        
        if (calendarNext) {
            calendarNext.addEventListener('click', () => {
                calendarViewDate.setMonth(calendarViewDate.getMonth() + 1);
                renderCalendar();
            });
        }

        // Set initial field values from filters
        // City tags are rendered by renderCityTags() in initFilterTags
        const monthInput = document.getElementById('filter-month');
        if (monthInput && activeFilters.date_month) {
            monthInput.value = activeFilters.date_month;
            // Mark toggle as active if month is set
            if (monthToggle) monthToggle.classList.add('filter-tag-active');
        }

        if (monthInput) {
            monthInput.addEventListener('change', () => {
                const val = monthInput.value;
                activeFilters.date_month = val || null;
                // Update toggle active state
                if (monthToggle) {
                    monthToggle.classList.toggle('filter-tag-active', !!val);
                }
                applyFilters();
            });
        }
        
        // Apply initial filters
        applyFilters();
        saveCurrentState();
        updateDateDisplay();
        updateEventTypeDisplay();
        
        
        // Initialize month display if set
        if (activeFilters.date_month && selectedDateDisplay) {
            const [year, month] = activeFilters.date_month.split('-').map(Number);
            selectedDateDisplay.textContent = `${monthNames[month - 1]} ${year}`;
            selectedDateDisplay.style.display = 'inline-flex';
            monthToggle.classList.remove('filter-tag-hidden');
        }
        
        // Listen for hash changes (browser back/forward)
        window.addEventListener('hashchange', function() {
            // Reset filters and reparse from hash
            activeFilters.city = [];
            activeFilters.event_type = [];
            activeFilters.date_bucket = null;
            activeFilters.date_month = null;
            activeFilters.dates = []; // Reset specific dates array
            activeFilters.is_recurring = null;
            activeFilters.is_multi_day = null;
            if (selectedDateDisplay) selectedDateDisplay.style.display = 'none';
            if (monthToggle) monthToggle.classList.remove('filter-tag-hidden');
            if (calendarPicker) {
                calendarPicker.classList.remove('is-visible');
                setTimeout(() => { calendarPicker.style.display = 'none'; }, 300);
            }
            
            parseHashFilters();
            applyFilters();
            saveCurrentState();
            renderCityTags();
            updateDateDisplay(); // Update date display after hash change
            updateEventTypeDisplay(); // Update event type display after hash change
        });
    }
    
    // Initialize when DOM is ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initFilters);
    } else {
        initFilters();
    }
})();


/**
 * Upload Modal JavaScript with Supabase Auth
 * 
 * Handles the multi-step upload flow:
 * 1. Authentication via Supabase Auth
 * 2. File selection & cropping (combined)
 * 3. Upload progress (sends auth token to backend)
 * 4. Success/Error states
 */

(function() {
    'use strict';
    
    // State
    let selectedFile = null;
    let cropper = null;
    let currentUser = null;
    let authInitialized = false;
    
    // Ingestion API URL (configurable, defaults to production)
    const INGESTION_API_URL = window.INGESTION_API_URL || 'https://ingestion-api-940133235587.europe-west1.run.app';
    
    // Log API URL for debugging
    console.log('🌐 Ingestion API URL:', INGESTION_API_URL);
    
    // DOM Elements
    const modal = document.getElementById('upload-modal');
    const modalClose = document.getElementById('upload-modal-close');
    const navAddEvent = document.getElementById('nav-add-event');
    
    // Steps
    const stepAuth = document.getElementById('upload-step-auth');
    const stepUpload = document.getElementById('upload-step-upload');
    const stepUploading = document.getElementById('upload-step-uploading');
    const stepSuccess = document.getElementById('upload-step-success');
    const stepError = document.getElementById('upload-step-error');
    
    // Upload step elements
    const uploadStepTitle = document.getElementById('upload-step-title');
    const uploadStepDesc = document.getElementById('upload-step-desc');
    const dropzone = document.getElementById('upload-dropzone');
    const fileInput = document.getElementById('upload-file-input');
    const cropArea = document.getElementById('upload-crop-area');
    const cropImage = document.getElementById('upload-crop-image');
    const fileName = document.getElementById('upload-file-name');
    const btnRemoveFile = document.getElementById('btn-remove-file');
    const btnUploadSubmit = document.getElementById('btn-upload-submit');
    
    // Metadata fields elements
    const metadataFields = document.getElementById('upload-metadata-fields');
    const urlsContainer = document.getElementById('upload-urls-container');
    const btnAddUrl = document.getElementById('btn-add-url');
    const locationInput = document.getElementById('upload-location');
    const contextInput = document.getElementById('upload-context');
    
    // Auth elements
    const btnGoogleAuth = document.getElementById('btn-google-auth');
    
    // Progress elements
    const progressFill = document.getElementById('upload-progress-fill');
    const progressText = document.getElementById('upload-progress-text');
    
    // Success elements
    const successUrl = document.getElementById('upload-success-url');
    const btnCloseSuccess = document.getElementById('btn-upload-close-success');
    
    // Error elements
    const errorMessage = document.getElementById('upload-error-message');
    const btnRetry = document.getElementById('btn-upload-retry');
    const btnCloseError = document.getElementById('btn-upload-close-error');
    
    /**
     * Initialize auth using Supabase Auth.
     */
    async function initializeAuth() {
        if (authInitialized) return;
        
        // Wait for Auth module to be available
        if (!window.Auth) {
            console.warn('Auth module not loaded yet, waiting...');
            setTimeout(initializeAuth, 100);
            return;
        }
        
        try {
            await window.Auth.init();
            authInitialized = true;
            console.log(`🔐 Auth initialized: ${window.Auth.getProvider()}`);
            
            // Listen for auth state changes
            window.Auth.onAuthStateChanged(function(user) {
                currentUser = user;
                console.log('Auth state changed:', user ? user.email : 'not signed in');
                
                // If modal is open, update the displayed step
                if (modal && modal.classList.contains('modal-open')) {
                    if (user) {
                        showStep('upload');
                    } else {
                        showStep('auth');
                    }
                }
            });
        } catch (error) {
            console.error('Failed to initialize auth:', error);
        }
    }
    
    // Start auth initialization
    initializeAuth();
    
    /**
     * Sign in with Google using Supabase Auth.
     */
    async function signInWithGoogle() {
        try {
            // Update button to show loading state
            if (btnGoogleAuth) {
                btnGoogleAuth.disabled = true;
                btnGoogleAuth.innerHTML = '<span class="btn-google-icon">⏳</span> Signing in...';
            }
            
            await window.Auth.signInWithGoogle();
            currentUser = window.Auth.getCurrentUser();
            console.log('Signed in:', currentUser?.email);
            
            // Move to upload step (Supabase OAuth redirects back after authentication)
            if (currentUser) {
                showStep('upload');
            }
            
        } catch (error) {
            console.error('Sign in error:', error);
            
            // Show user-friendly error
            let message = 'Failed to sign in. Please try again.';
            if (error.code === 'auth/popup-closed-by-user') {
                message = 'Sign-in was cancelled.';
            } else if (error.code === 'auth/popup-blocked') {
                message = 'Pop-up was blocked. Please allow pop-ups for this site.';
            } else if (error.code === 'auth/network-request-failed' || error.message?.includes('network')) {
                message = 'Network error. Please check your connection.';
            }
            
            alert(message);
        } finally {
            // Reset button
            if (btnGoogleAuth) {
                btnGoogleAuth.disabled = false;
                btnGoogleAuth.innerHTML = '<span class="btn-google-icon">G</span> Sign in with Google';
            }
        }
    }
    
    /**
     * Sign out using Auth abstraction.
     */
    async function signOut() {
        try {
            await window.Auth.signOut();
            currentUser = null;
            console.log('Signed out');
        } catch (error) {
            console.error('Sign out error:', error);
        }
    }
    
    /**
     * Get access token for API calls using Auth abstraction.
     * 
     * @returns {Promise<string|null>} Access token or null if not signed in
     */
    async function getIdToken() {
        if (!window.Auth) {
            return null;
        }
        
        try {
            return await window.Auth.getAccessToken();
        } catch (error) {
            console.error('Failed to get access token:', error);
            return null;
        }
    }
    
    /**
     * Show a specific step and hide others.
     */
    function showStep(stepName) {
        // Hide all steps
        [stepAuth, stepUpload, stepUploading, stepSuccess, stepError].forEach(step => {
            if (step) step.style.display = 'none';
        });
        
        // Show requested step
        const stepMap = {
            'auth': stepAuth,
            'upload': stepUpload,
            'uploading': stepUploading,
            'success': stepSuccess,
            'error': stepError
        };
        
        const step = stepMap[stepName];
        if (step) {
            step.style.display = 'block';
        }
    }
    
    /**
     * Add a new URL input row.
     */
    function addUrlInput() {
        if (!urlsContainer) return;
        
        const urlRow = document.createElement('div');
        urlRow.className = 'upload-url-row';
        
        const urlInput = document.createElement('input');
        urlInput.type = 'url';
        urlInput.className = 'upload-url-input';
        urlInput.placeholder = 'https://...';
        
        const removeBtn = document.createElement('button');
        removeBtn.type = 'button';
        removeBtn.className = 'btn-remove-url';
        removeBtn.textContent = '✕';
        removeBtn.addEventListener('click', function() {
            urlRow.remove();
            updateRemoveButtons();
        });
        
        urlRow.appendChild(urlInput);
        urlRow.appendChild(removeBtn);
        urlsContainer.appendChild(urlRow);
        
        updateRemoveButtons();
        urlInput.focus();
    }
    
    /**
     * Update remove button visibility (hide if only one URL input).
     */
    function updateRemoveButtons() {
        if (!urlsContainer) return;
        const urlRows = urlsContainer.querySelectorAll('.upload-url-row');
        const removeButtons = urlsContainer.querySelectorAll('.btn-remove-url');
        
        removeButtons.forEach((btn, index) => {
            btn.style.display = urlRows.length > 1 ? 'block' : 'none';
        });
    }
    
    /**
     * Save image file to localStorage as data URL.
     * @type file: File
     * @param file: Image file to cache
     */
    function saveCachedImage(file) {
        try {
            const reader = new FileReader();
            reader.onload = function(e) {
                try {
                    const dataUrl = e.target.result;
                    // Check size - localStorage has ~5-10MB limit, so limit to 4MB
                    if (dataUrl.length > 4 * 1024 * 1024) {
                        console.warn('Image too large to cache, skipping localStorage');
                        return;
                    }
                    localStorage.setItem('upload_cached_image', dataUrl);
                    localStorage.setItem('upload_cached_filename', file.name);
                    localStorage.setItem('upload_cached_filetype', file.type);
                    console.log('✅ Cached image:', file.name);
                } catch (e) {
                    console.warn('Failed to save cached image:', e);
                }
            };
            reader.onerror = function() {
                console.warn('Failed to read file for caching');
            };
            reader.readAsDataURL(file);
        } catch (e) {
            console.warn('Failed to cache image:', e);
        }
    }
    
    /**
     * Clear cached image from localStorage.
     */
    function clearCachedImage() {
        try {
            localStorage.removeItem('upload_cached_image');
            localStorage.removeItem('upload_cached_filename');
            localStorage.removeItem('upload_cached_filetype');
            console.log('🗑️ Cleared cached image');
        } catch (e) {
            console.warn('Failed to clear cached image:', e);
        }
    }
    
    /**
     * Restore cached image from localStorage.
     * @rtype: File|null
     * @return: Restored File object or null if not found/invalid
     */
    function restoreCachedImage() {
        try {
            const cachedDataUrl = localStorage.getItem('upload_cached_image');
            const cachedFilename = localStorage.getItem('upload_cached_filename');
            const cachedFiletype = localStorage.getItem('upload_cached_filetype');
            
            if (!cachedDataUrl || !cachedFilename) {
                return null;
            }
            
            // Convert data URL to blob, then to File
            const byteString = atob(cachedDataUrl.split(',')[1]);
            const mimeString = cachedDataUrl.split(',')[0].split(':')[1].split(';')[0];
            const ab = new ArrayBuffer(byteString.length);
            const ia = new Uint8Array(ab);
            for (let i = 0; i < byteString.length; i++) {
                ia[i] = byteString.charCodeAt(i);
            }
            const blob = new Blob([ab], { type: cachedFiletype || mimeString });
            const file = new File([blob], cachedFilename, {
                type: cachedFiletype || mimeString,
                lastModified: Date.now()
            });
            
            console.log('✅ Restored cached image:', cachedFilename);
            return file;
        } catch (e) {
            console.warn('Failed to restore cached image:', e);
            // Clear corrupted cache
            clearCachedImage();
            return null;
        }
    }
    
    /**
     * Save form inputs to localStorage.
     */
    function saveFormInputs() {
        try {
            const urls = Array.from(document.querySelectorAll('.upload-url-input'))
                .map(input => input.value.trim())
                .filter(url => url.length > 0);
            const location = locationInput ? locationInput.value.trim() : '';
            const context = contextInput ? contextInput.value.trim() : '';
            
            localStorage.setItem('upload_urls', JSON.stringify(urls));
            localStorage.setItem('upload_location', location);
            localStorage.setItem('upload_context', context);
        } catch (e) {
            // localStorage might not be available, ignore
            console.warn('Failed to save form inputs:', e);
        }
    }
    
    /**
     * Restore form inputs from localStorage.
     */
    function restoreFormInputs() {
        try {
            // Restore URLs
            const savedUrls = localStorage.getItem('upload_urls');
            if (savedUrls && urlsContainer) {
                const urls = JSON.parse(savedUrls);
                if (urls && urls.length > 0) {
                    // Clear existing inputs
                    const urlRows = urlsContainer.querySelectorAll('.upload-url-row');
                    urlRows.forEach(row => row.remove());
                    
                    // Restore URLs
                    urls.forEach((url, index) => {
                        if (index === 0) {
                            // Use existing first input if available, otherwise create new row
                            const firstRow = urlsContainer.querySelector('.upload-url-row');
                            if (firstRow) {
                                const input = firstRow.querySelector('.upload-url-input');
                                if (input) input.value = url;
                            } else {
                                addUrlInput();
                                const input = urlsContainer.querySelector('.upload-url-input');
                                if (input) input.value = url;
                            }
                        } else {
                            addUrlInput();
                            const inputs = urlsContainer.querySelectorAll('.upload-url-input');
                            if (inputs[index]) inputs[index].value = url;
                        }
                    });
                    updateRemoveButtons();
                }
            }
            
            // Restore location
            const savedLocation = localStorage.getItem('upload_location');
            if (savedLocation && locationInput) {
                locationInput.value = savedLocation;
            }
            
            // Restore context
            const savedContext = localStorage.getItem('upload_context');
            if (savedContext && contextInput) {
                contextInput.value = savedContext;
            }
        } catch (e) {
            // localStorage might not be available or corrupted, ignore
            console.warn('Failed to restore form inputs:', e);
        }
    }
    
    /**
     * Reset the upload step to initial state.
     * Note: Does NOT clear saved form inputs or cached image - they persist across uploads.
     * @type clearCache: boolean
     * @param clearCache: If true, also clear the cached image
     */
    function resetUploadStep(clearCache = false) {
        // If clearing cache, remove cached image
        if (clearCache) {
            clearCachedImage();
        }
        
        // Show dropzone, hide crop area
        if (dropzone) dropzone.style.display = 'block';
        if (cropArea) cropArea.style.display = 'none';
        if (metadataFields) metadataFields.style.display = 'none';
        
        // Reset title and description
        if (uploadStepTitle) uploadStepTitle.textContent = '[ SELECT POSTER ]';
        if (uploadStepDesc) uploadStepDesc.textContent = 'Select an image file from your device.';
        
        // Disable upload button
        if (btnUploadSubmit) btnUploadSubmit.disabled = true;
        
        // Clear file input
        if (fileInput) fileInput.value = '';
        
        // Restore saved metadata fields (don't clear them)
        restoreFormInputs();
        
        // Destroy cropper
        if (cropper) {
            cropper.destroy();
            cropper = null;
        }
        
        // Clear state
        selectedFile = null;
    }
    
    /**
     * Open the modal.
     */
    function openModal() {
        // Reset upload step first (but don't clear cache)
        resetUploadStep(false);
        
        modal.classList.add('modal-open');
        
        // Restore saved form inputs when opening modal
        restoreFormInputs();
        
        // Try to restore cached image
        const cachedFile = restoreCachedImage();
        if (cachedFile) {
            // Restore the cached image
            handleFileSelect(cachedFile);
        }
        
        // Check if user is authenticated
        if (currentUser) {
            showStep('upload');
        } else {
            showStep('auth');
        }
    }
    
    /**
     * Close the modal.
     */
    function closeModal() {
        modal.classList.remove('modal-open');
        resetUploadStep();
    }
    
    /**
     * Handle file selection - shows crop area with cropper.
     */
    function handleFileSelect(file) {
        if (!file) return;
        
        // Validate file type
        if (!file.type.startsWith('image/')) {
            alert('Please select an image file (PNG, JPG, etc.)');
            return;
        }
        
        // Validate file size (20MB max)
        if (file.size > 20 * 1024 * 1024) {
            alert('File size must be less than 20MB');
            return;
        }
        
        selectedFile = file;
        
        // Cache the image for future use
        saveCachedImage(file);
        
        // Update title and description
        if (uploadStepTitle) uploadStepTitle.textContent = '[ CROP IMAGE ]';
        if (uploadStepDesc) uploadStepDesc.textContent = 'Drag to reposition, resize the crop area, then upload.';
        
        // Hide dropzone, show crop area and metadata fields
        if (dropzone) dropzone.style.display = 'none';
        if (cropArea) cropArea.style.display = 'block';
        if (metadataFields) metadataFields.style.display = 'block';
        
        // Update file name
        if (fileName) fileName.textContent = file.name;
        
        // Read file and initialize cropper
        const reader = new FileReader();
        reader.onload = function(e) {
            // Destroy existing cropper if any BEFORE setting new image
            if (cropper) {
                cropper.destroy();
                cropper = null;
            }
            
            // Set onload BEFORE setting src to avoid race condition
            cropImage.onload = function() {
                // Small delay to ensure DOM is ready
                setTimeout(function() {
                    // Check if Cropper is available
                    if (typeof Cropper === 'undefined') {
                        console.error('Cropper.js not loaded!');
                        alert('Image cropper failed to load. Please refresh the page and try again.');
                        return;
                    }
                    
                    // Initialize cropper
                    try {
                        cropper = new Cropper(cropImage, {
                            aspectRatio: NaN, // Free aspect ratio
                            viewMode: 1, // Restrict crop box to stay within the image
                            dragMode: 'none', // Don't allow dragging the image
                            autoCropArea: 0.8,
                            restore: false,
                            guides: true,
                            center: true,
                            highlight: true,
                            cropBoxMovable: true,
                            cropBoxResizable: true,
                            toggleable: false,
                            responsive: true,
                            minCropBoxWidth: 50,
                            minCropBoxHeight: 50,
                            background: false, // No checkered background
                            modal: true,
                            // Disable zoom and image movement
                            zoomable: false,
                            zoomOnWheel: false,
                            zoomOnTouch: false,
                            movable: false,
                            scalable: false,
                            rotatable: false,
                            // Fit image to container
                            minContainerWidth: 100,
                            minContainerHeight: 100,
                            ready: function() {
                                console.log('Cropper is ready');
                            }
                        });
                        console.log('Cropper initialized successfully');
                    } catch (err) {
                        console.error('Failed to initialize cropper:', err);
                    }
                }, 100);
            };
            
            // Now set the src
            cropImage.src = e.target.result;
        };
        reader.readAsDataURL(file);
        
        // Enable upload button
        if (btnUploadSubmit) btnUploadSubmit.disabled = false;
    }
    
    /**
     * Remove selected file and go back to selection.
     * Also clears the cached image.
     */
    function removeFile() {
        resetUploadStep(true); // Clear cache when user explicitly removes file
    }
    
    /**
     * Get cropped image as blob.
     */
    function getCroppedBlob() {
        return new Promise((resolve, reject) => {
            if (!cropper) {
                // No cropper, use original file
                resolve(selectedFile);
                return;
            }
            
            // Get cropped canvas
            const canvas = cropper.getCroppedCanvas({
                maxWidth: 4096,
                maxHeight: 4096,
                imageSmoothingEnabled: true,
                imageSmoothingQuality: 'high',
            });
            
            if (!canvas) {
                // Fallback to original file
                resolve(selectedFile);
                return;
            }
            
            // Convert to blob
            canvas.toBlob(function(blob) {
                if (blob) {
                    resolve(blob);
                } else {
                    // Fallback to original file
                    resolve(selectedFile);
                }
            }, selectedFile.type || 'image/jpeg', 0.95);
        });
    }
    
    /**
     * Show a toast notification.
     * 
     * @param {string} type - 'success', 'error', or 'info'
     * @param {string} title - Toast title
     * @param {string} message - Toast message
     * @param {Object} options - Optional: linkUrl, linkText, duration
     */
    function showToast(type, title, message, options = {}) {
        const container = document.getElementById('toast-container');
        if (!container) return;
        
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;
        
        const closeBtn = document.createElement('button');
        closeBtn.className = 'toast-close';
        closeBtn.textContent = '✕';
        closeBtn.setAttribute('aria-label', 'Close');
        closeBtn.addEventListener('click', () => {
            toast.remove();
        });
        
        const titleEl = document.createElement('div');
        titleEl.className = 'toast-title';
        titleEl.textContent = `[ ${title} ]`;
        
        const messageEl = document.createElement('div');
        messageEl.className = 'toast-message';
        messageEl.textContent = message;
        
        toast.appendChild(closeBtn);
        toast.appendChild(titleEl);
        toast.appendChild(messageEl);
        
        // Add link if provided
        if (options.linkUrl && options.linkText) {
            const linkEl = document.createElement('a');
            linkEl.className = 'toast-link';
            linkEl.href = options.linkUrl;
            linkEl.target = '_blank';
            linkEl.textContent = options.linkText;
            messageEl.appendChild(document.createElement('br'));
            messageEl.appendChild(linkEl);
        }
        
        // Add progress bar
        const progressBar = document.createElement('div');
        progressBar.className = 'toast-progress';
        progressBar.style.animationDuration = `${options.duration || 5000}ms`;
        toast.appendChild(progressBar);
        
        container.appendChild(toast);
        
        // Auto-remove after duration
        const duration = options.duration || 5000;
        setTimeout(() => {
            toast.style.animation = 'toast-slide-in 0.3s ease-out reverse';
            setTimeout(() => toast.remove(), 300);
        }, duration);
        
        return toast;
    }
    
    /**
     * Upload the file (with cropped image) to Ingestion API in the background.
     * Closes modal immediately and shows toast notifications for progress/result.
     */
    async function uploadFile() {
        if (!selectedFile) return;
        
        // Check authentication
        if (!currentUser) {
            showStep('auth');
            return;
        }
        
        // Capture file reference and cropper before closing modal
        const fileToProcess = selectedFile;
        const cropperInstance = cropper;
        const fileName = fileToProcess.name;
        const fileType = fileToProcess.type || 'image/jpeg';
        
        // Capture metadata values before closing
        const urls = Array.from(document.querySelectorAll('.upload-url-input'))
            .map(input => input.value.trim())
            .filter(url => url.length > 0);
        const locationValue = locationInput ? locationInput.value.trim() : '';
        const contextValue = contextInput ? contextInput.value.trim() : '';
        
        // Close modal immediately - don't block user experience
        closeModal();
        
        // Show initial toast
        const uploadingToast = showToast('info', 'UPLOADING', 'Your poster is being uploaded...', { duration: 10000 });
        
        // Upload in background
        (async () => {
            try {
                // Get Supabase access token
                const idToken = await getIdToken();
                if (!idToken) {
                    if (uploadingToast) uploadingToast.remove();
                    showToast('error', 'AUTHENTICATION FAILED', 'Failed to get access token. Please sign in again.', { duration: 8000 });
                    console.error('❌ No access token available. User:', currentUser);
                    return;
                }
                
                console.log('🔑 Got access token, length:', idToken.length);
                
                // Get cropped blob using captured references
                let blob;
                if (cropperInstance) {
                    try {
                        // Get cropped canvas
                        const canvas = cropperInstance.getCroppedCanvas({
                            maxWidth: 4096,
                            maxHeight: 4096,
                            imageSmoothingEnabled: true,
                            imageSmoothingQuality: 'high',
                        });
                        
                        if (canvas) {
                            blob = await new Promise((resolve) => {
                                canvas.toBlob(function(blob) {
                                    resolve(blob || fileToProcess);
                                }, fileType, 0.95);
                            });
                        } else {
                            blob = fileToProcess;
                        }
                    } catch (e) {
                        // If cropper fails, use original file
                        console.warn('Cropper failed, using original file:', e);
                        blob = fileToProcess;
                    }
                } else {
                    blob = fileToProcess;
                }
                
                // Create a File object from the blob with original filename
                const fileToUpload = new File([blob], fileName, {
                    type: fileType,
                    lastModified: Date.now()
                });
                
                const formData = new FormData();
                formData.append('file', fileToUpload);
                
                // Use captured metadata values
                if (urls.length > 0) {
                    formData.append('user_provided_urls', JSON.stringify(urls));
                }
                
                if (locationValue) {
                    formData.append('location_hint', locationValue);
                }
                
                if (contextValue) {
                    formData.append('extra_context', contextValue);
                }
                
                // Save inputs to localStorage for next time (even if upload fails)
                try {
                    localStorage.setItem('upload_urls', JSON.stringify(urls));
                    localStorage.setItem('upload_location', locationValue);
                    localStorage.setItem('upload_context', contextValue);
                } catch (e) {
                    // Ignore localStorage errors
                }
                
                // Build headers with auth token
                const headers = {
                    'Authorization': `Bearer ${idToken}`
                };
                
                console.log('📤 Uploading to:', `${INGESTION_API_URL}/api/v1/upload`);
                console.log('🔑 Token present:', !!idToken, 'Token length:', idToken ? idToken.length : 0);
                
                // Send to Ingestion API with auth token
                let response;
                try {
                    response = await fetch(`${INGESTION_API_URL}/api/v1/upload`, {
                        method: 'POST',
                        headers: headers,
                        body: formData
                    });
                    
                    console.log('📥 Response status:', response.status, response.statusText);
                } catch (fetchError) {
                    // Network error - API might not be running or wrong URL
                    if (uploadingToast) uploadingToast.remove();
                    const errorMsg = fetchError.message || 'Failed to connect to ingestion API';
                    const detailMsg = `Cannot reach ${INGESTION_API_URL}. Make sure the ingestion API is running.`;
                    showToast('error', 'UPLOAD FAILED', `${errorMsg}. ${detailMsg}`, { duration: 10000 });
                    console.error('❌ Network error:', fetchError);
                    return;
                }
                
                // Remove uploading toast
                if (uploadingToast) uploadingToast.remove();
                
                // Check if response is OK before parsing JSON
                let result;
                try {
                    result = await response.json();
                } catch (jsonError) {
                    // Response is not JSON - might be HTML error page or empty response
                    const statusText = response.statusText || 'Unknown error';
                    showToast('error', 'UPLOAD FAILED', `Server error (${response.status}): ${statusText}. Check if ingestion API is running at ${INGESTION_API_URL}`, { duration: 10000 });
                    return;
                }
                
                if (!response.ok) {
                    // Handle different error codes
                    let errorMsg = 'Upload failed';
                    if (response.status === 401) {
                        errorMsg = result.detail || 'Authentication failed. Please sign in again.';
                        console.error('❌ Auth failed (401):', result);
                        // Try to refresh the session
                        if (window.Auth && window.Auth.signOut) {
                            console.log('🔄 Attempting to refresh auth...');
                            // Don't auto-sign-out, just show error
                        }
                    } else if (response.status === 403) {
                        errorMsg = result.detail || 'Access denied. Your email is not authorized to upload posters.';
                        console.error('❌ Access denied (403):', result);
                    } else {
                        errorMsg = result.detail || result.message || `Upload failed (${response.status})`;
                        console.error('❌ Upload error:', response.status, result);
                    }
                    showToast('error', 'UPLOAD FAILED', errorMsg, { duration: 8000 });
                    return;
                }
                
                if (result.success) {
                    // Success! Clear cached image since upload succeeded
                    clearCachedImage();
                    
                    // Success!
                    const eventUrl = result.event_url || `https://www.localpulse.nl/event/${result.poster_id}/`;
                    let successMessage = 'Your poster has been uploaded and is being processed.';
                    
                    if (result.event_title) {
                        successMessage = `"${result.event_title}"`;
                        if (result.venue_name) {
                            successMessage += ` at ${result.venue_name}`;
                        }
                        successMessage += ' has been uploaded.';
                    }
                    
                    showToast('success', 'UPLOAD SUCCESS', successMessage, {
                        linkUrl: eventUrl,
                        linkText: 'View event →',
                        duration: 10000
                    });
                } else {
                    // Upload rejected
                    const rejectionReason = result.rejection_reason || result.detail || 'Upload was rejected';
                    showToast('error', 'UPLOAD REJECTED', rejectionReason, { duration: 8000 });
                }
            } catch (error) {
                console.error('Upload error:', error);
                // Remove uploading toast if still showing
                if (uploadingToast) uploadingToast.remove();
                
                // Provide more helpful error messages
                let errorMessage = error.message || 'An error occurred while uploading your poster.';
                if (error.message && error.message.includes('fetch')) {
                    errorMessage = `Failed to connect to ingestion API at ${INGESTION_API_URL}. Please check your connection or try again later.`;
                }
                
                showToast('error', 'UPLOAD FAILED', errorMessage, { duration: 10000 });
            }
        })();
    }
    
    /**
     * Initialize event listeners.
     */
    function init() {
        // Prevent default drag/drop behavior on document to avoid browser opening files
        document.addEventListener('dragover', function(e) {
            // Only prevent if we're not over the modal
            if (!modal || !modal.classList.contains('modal-open')) {
                return;
            }
            e.preventDefault();
        });
        
        document.addEventListener('drop', function(e) {
            // Only prevent if we're not over the modal
            if (!modal || !modal.classList.contains('modal-open')) {
                return;
            }
            e.preventDefault();
        });
        
        // Nav link click
        if (navAddEvent) {
            navAddEvent.addEventListener('click', function(e) {
                e.preventDefault();
                openModal();
            });
        }
        
        // Modal close
        if (modalClose) {
            modalClose.addEventListener('click', closeModal);
        }
        
        // Click overlay to close
        if (modal) {
            modal.addEventListener('click', function(e) {
                if (e.target.classList.contains('upload-modal-overlay')) {
                    closeModal();
                }
            });
        }
        
        // Escape key to close
        document.addEventListener('keydown', function(e) {
            if (e.key === 'Escape' && modal && modal.classList.contains('modal-open')) {
                closeModal();
            }
        });
        
        // Google auth button - always add event listener (auth abstraction handles provider)
        if (btnGoogleAuth) {
            btnGoogleAuth.addEventListener('click', signInWithGoogle);
        }
        
        // File input change
        if (fileInput) {
            fileInput.addEventListener('change', function(e) {
                const file = e.target.files[0];
                handleFileSelect(file);
            });
        }
        
        // Save inputs on change (debounced)
        let saveTimeout;
        function debouncedSave() {
            clearTimeout(saveTimeout);
            saveTimeout = setTimeout(saveFormInputs, 500);
        }
        
        // Add input listeners to save on change
        if (locationInput) {
            locationInput.addEventListener('input', debouncedSave);
            locationInput.addEventListener('blur', saveFormInputs);
        }
        
        if (contextInput) {
            contextInput.addEventListener('input', debouncedSave);
            contextInput.addEventListener('blur', saveFormInputs);
        }
        
        // Save URLs when they change (delegate to container)
        if (urlsContainer) {
            urlsContainer.addEventListener('input', function(e) {
                if (e.target.classList.contains('upload-url-input')) {
                    debouncedSave();
                }
            });
            urlsContainer.addEventListener('blur', saveFormInputs, true);
        }
        
        // Dropzone click - allow replacing image if one is already selected
        if (dropzone) {
            dropzone.addEventListener('click', function() {
                // If an image is already selected, allow replacing it
                if (selectedFile) {
                    // Clear current selection and cache, then allow new selection
                    resetUploadStep(true);
                }
                fileInput.click();
            });
        }
        
        // Drag and drop - handle on modal content when dropzone is visible
        const modalContent = document.querySelector('.upload-modal-content');
        if (modalContent) {
            // Prevent default drag behavior on the document
            modalContent.addEventListener('dragover', function(e) {
                e.preventDefault();
                e.stopPropagation();
                // Only show drag-over if dropzone is visible
                if (dropzone && dropzone.style.display !== 'none') {
                    dropzone.classList.add('drag-over');
                }
            });
            
            modalContent.addEventListener('dragleave', function(e) {
                e.preventDefault();
                e.stopPropagation();
                if (dropzone) {
                    dropzone.classList.remove('drag-over');
                }
            });
            
            modalContent.addEventListener('drop', function(e) {
                e.preventDefault();
                e.stopPropagation();
                
                // Only handle drop if dropzone is visible
                if (dropzone && dropzone.style.display !== 'none') {
                    dropzone.classList.remove('drag-over');
                    
                    const files = e.dataTransfer.files;
                    if (files && files.length > 0) {
                        const file = files[0];
                        // Validate file type
                        if (file.type.startsWith('image/')) {
                            // If an image is already selected, replace it (clear cache)
                            if (selectedFile) {
                                resetUploadStep(true);
                            }
                            handleFileSelect(file);
                        } else {
                            alert('Please select an image file (PNG, JPG, etc.)');
                        }
                    }
                }
            });
        }
        
        // Also handle directly on dropzone for better UX
        if (dropzone) {
            dropzone.addEventListener('dragover', function(e) {
                e.preventDefault();
                e.stopPropagation();
                dropzone.classList.add('drag-over');
            });
            
            dropzone.addEventListener('dragleave', function(e) {
                e.preventDefault();
                e.stopPropagation();
                // Only remove if we're actually leaving the dropzone
                if (!dropzone.contains(e.relatedTarget)) {
                    dropzone.classList.remove('drag-over');
                }
            });
            
            dropzone.addEventListener('drop', function(e) {
                e.preventDefault();
                e.stopPropagation();
                dropzone.classList.remove('drag-over');
                
                const files = e.dataTransfer.files;
                if (files && files.length > 0) {
                    const file = files[0];
                    // Validate file type
                    if (file.type.startsWith('image/')) {
                        // If an image is already selected, replace it (clear cache)
                        if (selectedFile) {
                            resetUploadStep(true);
                        }
                        handleFileSelect(file);
                    } else {
                        alert('Please select an image file (PNG, JPG, etc.)');
                    }
                }
            });
        }
        
        // Handle clipboard paste - listen on document when modal is open
        function handlePaste(e) {
            // Only handle paste when upload modal is open
            if (!modal || !modal.classList.contains('modal-open')) {
                return;
            }
            
            // Allow paste even if dropzone is hidden (when image is already selected, replace it)
            // This allows replacing a cached image by pasting a new one
            
            const items = e.clipboardData?.items;
            if (!items) {
                return;
            }
            
            // Look for image in clipboard
            for (let i = 0; i < items.length; i++) {
                const item = items[i];
                
                // Check if clipboard item is an image
                if (item.type.indexOf('image') !== -1) {
                    e.preventDefault();
                    e.stopPropagation();
                    
                    const blob = item.getAsFile();
                    if (blob) {
                        // Create a File object from the blob with a default name
                        const file = new File([blob], `pasted-image-${Date.now()}.png`, {
                            type: blob.type || 'image/png',
                            lastModified: Date.now()
                        });
                        
                        // Validate file type
                        if (file.type.startsWith('image/')) {
                            // If an image is already selected, replace it (clear cache)
                            if (selectedFile) {
                                resetUploadStep(true);
                            }
                            handleFileSelect(file);
                        } else {
                            alert('Pasted content is not a valid image file');
                        }
                    }
                    return;
                }
            }
        }
        
        // Add paste event listener to document
        document.addEventListener('paste', handlePaste);
        
        // Remove file button
        if (btnRemoveFile) {
            btnRemoveFile.addEventListener('click', function(e) {
                e.preventDefault();
                e.stopPropagation();
                removeFile();
            });
        }
        
        // Upload submit button
        if (btnUploadSubmit) {
            btnUploadSubmit.addEventListener('click', uploadFile);
        }
        
        // Add URL button
        if (btnAddUrl) {
            btnAddUrl.addEventListener('click', addUrlInput);
        }
        
        // Initialize remove button visibility
        updateRemoveButtons();
        
        // Success close button
        if (btnCloseSuccess) {
            btnCloseSuccess.addEventListener('click', closeModal);
        }
        
        // Error retry button
        if (btnRetry) {
            btnRetry.addEventListener('click', function() {
                resetUploadStep();
                showStep('upload');
            });
        }
        
        // Error close button
        if (btnCloseError) {
            btnCloseError.addEventListener('click', closeModal);
        }
    }
    
    // Initialize when DOM is ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
    
    // Expose openModal for landing page button
    window.openUploadModal = openModal;
    
    // Expose signOut for potential use
    window.authSignOut = signOut;
})();

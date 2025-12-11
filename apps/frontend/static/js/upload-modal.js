/**
 * Upload Modal JavaScript with Firebase Authentication
 * 
 * Handles the multi-step upload flow:
 * 1. Authentication via Firebase (Google sign-in)
 * 2. File selection & cropping (combined)
 * 3. Upload progress (sends Firebase ID token to backend)
 * 4. Success/Error states
 */

(function() {
    'use strict';
    
    // State
    let selectedFile = null;
    let cropper = null;
    let currentUser = null;
    
    // Check if LOCAL_MODE is enabled
    const LOCAL_MODE = window.LOCAL_MODE === true || window.LOCAL_MODE === 'true';
    
    // Firebase Auth (only initialized if not in LOCAL_MODE)
    let auth = null;
    let googleProvider = null;
    if (!LOCAL_MODE && typeof firebase !== 'undefined') {
        auth = firebase.auth();
        googleProvider = new firebase.auth.GoogleAuthProvider();
    }
    
    // Ingestion API URL (configurable, defaults to production)
    const INGESTION_API_URL = window.INGESTION_API_URL || 'https://ingestion-api-940133235587.europe-west1.run.app';
    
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
     * Listen to Firebase auth state changes (only in production mode).
     */
    if (!LOCAL_MODE && auth) {
        auth.onAuthStateChanged(function(user) {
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
    } else if (LOCAL_MODE) {
        // In LOCAL_MODE, set a mock user so we skip auth
        currentUser = { email: 'local-dev@localpulse.nl' };
        console.log('🏠 LOCAL_MODE: Auth disabled, using mock user');
    }
    
    /**
     * Sign in with Google using Firebase popup.
     */
    async function signInWithGoogle() {
        try {
            // Update button to show loading state
            if (btnGoogleAuth) {
                btnGoogleAuth.disabled = true;
                btnGoogleAuth.innerHTML = '<span class="btn-google-icon">⏳</span> Signing in...';
            }
            
            const result = await auth.signInWithPopup(googleProvider);
            currentUser = result.user;
            console.log('Signed in:', currentUser.email);
            
            // Move to upload step
            showStep('upload');
            
        } catch (error) {
            console.error('Sign in error:', error);
            
            // Show user-friendly error
            let message = 'Failed to sign in. Please try again.';
            if (error.code === 'auth/popup-closed-by-user') {
                message = 'Sign-in was cancelled.';
            } else if (error.code === 'auth/popup-blocked') {
                message = 'Pop-up was blocked. Please allow pop-ups for this site.';
            } else if (error.code === 'auth/network-request-failed') {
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
     * Sign out from Firebase.
     */
    async function signOut() {
        try {
            await auth.signOut();
            currentUser = null;
            console.log('Signed out');
        } catch (error) {
            console.error('Sign out error:', error);
        }
    }
    
    /**
     * Get Firebase ID token for API calls.
     * 
     * @returns {Promise<string|null>} ID token or null if not signed in
     */
    async function getIdToken() {
        if (!currentUser) {
            return null;
        }
        
        try {
            // Force refresh to ensure token is fresh
            return await currentUser.getIdToken(true);
        } catch (error) {
            console.error('Failed to get ID token:', error);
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
     * Reset the upload step to initial state.
     */
    function resetUploadStep() {
        // Show dropzone, hide crop area
        if (dropzone) dropzone.style.display = 'block';
        if (cropArea) cropArea.style.display = 'none';
        
        // Reset title and description
        if (uploadStepTitle) uploadStepTitle.textContent = '[ SELECT POSTER ]';
        if (uploadStepDesc) uploadStepDesc.textContent = 'Select an image file from your device.';
        
        // Disable upload button
        if (btnUploadSubmit) btnUploadSubmit.disabled = true;
        
        // Clear file input
        if (fileInput) fileInput.value = '';
        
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
        // Reset upload step first
        resetUploadStep();
        
        modal.classList.add('modal-open');
        
        // In LOCAL_MODE, skip auth and go directly to upload
        if (LOCAL_MODE) {
            showStep('upload');
            return;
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
        
        // Update title and description
        if (uploadStepTitle) uploadStepTitle.textContent = '[ CROP IMAGE ]';
        if (uploadStepDesc) uploadStepDesc.textContent = 'Drag to reposition, resize the crop area, then upload.';
        
        // Hide dropzone, show crop area
        if (dropzone) dropzone.style.display = 'none';
        if (cropArea) cropArea.style.display = 'block';
        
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
     */
    function removeFile() {
        resetUploadStep();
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
     * Upload the file (with cropped image) to Ingestion API.
     * Sends Firebase ID token for authentication (skipped in LOCAL_MODE).
     */
    async function uploadFile() {
        if (!selectedFile) return;
        
        // In LOCAL_MODE, skip auth check
        if (!LOCAL_MODE) {
            // Check authentication
            if (!currentUser) {
                showStep('auth');
                return;
            }
        }
        
        showStep('uploading');
        progressFill.style.width = '10%';
        progressText.textContent = LOCAL_MODE ? 'Processing...' : 'Authenticating...';
        
        try {
            // Get Firebase ID token (skip in LOCAL_MODE)
            let idToken = null;
            if (!LOCAL_MODE) {
                idToken = await getIdToken();
                if (!idToken) {
                    throw new Error('Failed to authenticate. Please sign in again.');
                }
            }
            
            // Get cropped blob
            progressFill.style.width = '20%';
            progressText.textContent = 'Processing crop...';
            
            const blob = await getCroppedBlob();
            
            // Create a File object from the blob with original filename
            const fileToUpload = new File([blob], selectedFile.name, {
                type: selectedFile.type || 'image/jpeg',
                lastModified: Date.now()
            });
            
            progressFill.style.width = '30%';
            progressText.textContent = 'Uploading file...';
            
            const formData = new FormData();
            formData.append('file', fileToUpload);
            
            progressFill.style.width = '60%';
            progressText.textContent = 'Processing poster...';
            
            // Build headers - only include Authorization if not in LOCAL_MODE
            const headers = {};
            if (!LOCAL_MODE && idToken) {
                headers['Authorization'] = `Bearer ${idToken}`;
            }
            
            // Send to Ingestion API (with or without Firebase ID token)
            const response = await fetch(`${INGESTION_API_URL}/api/v1/upload`, {
                method: 'POST',
                headers: headers,
                body: formData
            });
            
            progressFill.style.width = '90%';
            progressText.textContent = 'Finalizing...';
            
            const result = await response.json();
            
            if (!response.ok) {
                // Handle different error codes
                if (response.status === 401) {
                    throw new Error('Authentication failed. Please sign in again.');
                } else if (response.status === 403) {
                    throw new Error('Access denied. Your email is not authorized to upload posters.');
                } else {
                    throw new Error(result.detail || result.message || 'Upload failed');
                }
            }
            
            if (result.success) {
                // Success!
                progressFill.style.width = '100%';
                progressText.textContent = 'Complete!';
                
                // Build event URL
                const eventUrl = result.event_url || `https://www.localpulse.nl/event/${result.poster_id}/`;
                
                // Display event title if available
                const eventTitleEl = document.getElementById('upload-success-event-title');
                if (result.event_title && eventTitleEl) {
                    eventTitleEl.textContent = `"${result.event_title}"`;
                    if (result.venue_name) {
                        eventTitleEl.textContent += ` at ${result.venue_name}`;
                    }
                    eventTitleEl.style.display = 'block';
                }
                
                setTimeout(() => {
                    successUrl.href = eventUrl;
                    // Show a shorter, friendlier URL text
                    if (result.event_title) {
                        successUrl.textContent = `View "${result.event_title}" →`;
                    } else {
                        successUrl.textContent = eventUrl;
                    }
                    showStep('success');
                }, 500);
            } else {
                // Upload rejected
                throw new Error(result.rejection_reason || result.detail || 'Upload was rejected');
            }
        } catch (error) {
            console.error('Upload error:', error);
            errorMessage.textContent = error.message || 'An error occurred while uploading your poster. Please try again.';
            showStep('error');
        }
    }
    
    /**
     * Initialize event listeners.
     */
    function init() {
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
        
        // Google auth button - only show/enable if not in LOCAL_MODE
        if (btnGoogleAuth) {
            if (LOCAL_MODE) {
                // Hide auth button in LOCAL_MODE
                btnGoogleAuth.style.display = 'none';
            } else {
                btnGoogleAuth.addEventListener('click', signInWithGoogle);
            }
        }
        
        // File input change
        if (fileInput) {
            fileInput.addEventListener('change', function(e) {
                const file = e.target.files[0];
                handleFileSelect(file);
            });
        }
        
        // Dropzone click
        if (dropzone) {
            dropzone.addEventListener('click', function() {
                fileInput.click();
            });
        }
        
        // Drag and drop
        if (dropzone) {
            dropzone.addEventListener('dragover', function(e) {
                e.preventDefault();
                dropzone.classList.add('drag-over');
            });
            
            dropzone.addEventListener('dragleave', function(e) {
                e.preventDefault();
                dropzone.classList.remove('drag-over');
            });
            
            dropzone.addEventListener('drop', function(e) {
                e.preventDefault();
                dropzone.classList.remove('drag-over');
                
                const file = e.dataTransfer.files[0];
                handleFileSelect(file);
            });
        }
        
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
    window.firebaseSignOut = signOut;
})();

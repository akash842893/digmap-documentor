// Certificate Detection System - JavaScript

// Validate file before upload
function validateFile(input) {
    const file = input.files[0];
    const allowedTypes = ['image/jpeg', 'image/png', 'image/gif', 'image/webp', 'image/tiff', 'image/tif'];
    const maxSize = 5 * 1024 * 1024; // 5MB

    if (!file) {
        alert('Please select a file');
        return false;
    }

    if (!allowedTypes.includes(file.type)) {
        alert('Invalid file type. Please upload an image (JPG, PNG, GIF, WebP)');
        input.value = '';
        return false;
    }

    if (file.size > maxSize) {
        alert('File size exceeds 5MB limit');
        input.value = '';
        return false;
    }

    // Show file size
    const fileSizeMB = (file.size / (1024 * 1024)).toFixed(2);
    console.log(`File: ${file.name}, Size: ${fileSizeMB}MB`);
    
    return true;
}

// Show preview of selected image
function showPreview(input, previewId) {
    const preview = document.getElementById(previewId);
    const file = input.files[0];

    if (file && preview) {
        const reader = new FileReader();
        reader.onload = function(e) {
            preview.src = e.target.result;
            preview.style.display = 'block';
        };
        reader.readAsDataURL(file);
    }
}

// Show loading message
function showLoading(show = true) {
    const loader = document.getElementById('loader');
    if (loader) {
        loader.style.display = show ? 'block' : 'none';
    }
}

// Validate form before submission
function validateUploadForm() {
    const fileInput = document.getElementById('file');
    
    if (!fileInput || !fileInput.files.length) {
        alert('Please select an image file');
        return false;
    }

    showLoading(true);
    return true;
}

// Format file size display
function formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
}

// Initialize on page load
document.addEventListener('DOMContentLoaded', function() {
    console.log('Certificate Detection System loaded');
});

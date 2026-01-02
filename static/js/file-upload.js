/* jshint esversion: 8, browser: true, devel: true, -W097, -W116 */
'use strict';

/**
 * File upload handling with drag and drop support
 */

/**
 * Initialize file upload functionality
 */
function initFileUpload() {
    const fileUploadArea = document.getElementById('fileUploadArea');
    const fileInput = document.getElementById('id_txt_file');
    const fileName = document.getElementById('fileName');

    if (!fileUploadArea || !fileInput || !fileName) {
        return;
    }

    // Click to select a file
    fileUploadArea.addEventListener('click', () => {
        fileInput.click();
    });

    // File selected via input
    fileInput.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            fileName.textContent = '📎 ' + e.target.files[0].name;
            fileName.style.display = 'block';
        }
    });

    // Drag over event
    fileUploadArea.addEventListener('dragover', (e) => {
        e.preventDefault();
        fileUploadArea.style.borderColor = '#2196F3';
    });

    // Drag leave event
    fileUploadArea.addEventListener('dragleave', () => {
        fileUploadArea.style.borderColor = '';
    });

    // Drop event
    fileUploadArea.addEventListener('drop', (e) => {
        e.preventDefault();
        fileUploadArea.style.borderColor = '';

        if (e.dataTransfer.files.length > 0) {
            fileInput.files = e.dataTransfer.files;
            fileName.textContent = '📎 ' + e.dataTransfer.files[0].name;
            fileName.style.display = 'block';
        }
    });
}
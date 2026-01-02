/* jshint esversion: 8, browser: true, devel: true, -W097, -W116 */
/* global initFileUpload:false, processFragmentLinks:false */
'use strict';

/**
 * Main application initialization and utilities
 */

/**
 * Auto-scroll to GPT answer if present on the page
 */
function autoScrollToAnswer() {
    const gptAnswer = document.querySelector('.gpt-answer');
    if (gptAnswer) {
        // Smooth scroll to the answer with a small delay
        setTimeout(() => {
            gptAnswer.scrollIntoView({
                behavior: 'smooth',
                block: 'start'
            });
        }, 100); // Small delay to ensure the page is fully loaded
    }
}

/**
 * Initialize book status checking (if a book is processing)
 * @param {number} bookId - ID of the book being processed
 */
function initStatusChecking(bookId) {
    if (!bookId) return;

    const statusCheckInterval = setInterval(async () => {
        try {
            const response = await fetch(`/api/check-status/?book_id=${bookId}`);
            const data = await response.json();

            if (data.status === 'completed' || data.status === 'failed') {
                clearInterval(statusCheckInterval);
                window.location.reload();
            }
        } catch (error) {
            console.error('Status check error:', error);
        }
    }, 3000); // Check every 3 seconds
}

/**
 * Initialize all application features on DOM ready
 */
document.addEventListener('DOMContentLoaded', function() {
    // Initialize file upload functionality
    initFileUpload();

    // Process fragment links in GPT response
    processFragmentLinks();

    // Auto-scroll to answer if present
    autoScrollToAnswer();
});
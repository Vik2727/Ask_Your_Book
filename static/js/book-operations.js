/* jshint esversion: 8, browser: true, devel: true, -W097, -W116 */
'use strict';

/**
 * Book management operations (select, delete, clear)
 */

/**
 * Get CSRF token from the page
 * @returns {string} CSRF token value
 */
function getCSRFToken() {
    return document.querySelector('[name=csrfmiddlewaretoken]').value;
}

/**
 * Select a book as current
 * @param {number} bookId - ID of the book to select
 */
async function selectBook(bookId) {
    try {
        const response = await fetch(`/select-book/${bookId}/`, {
            method: 'POST',
            headers: {
                'X-CSRFToken': getCSRFToken()
            }
        });

        const data = await response.json();

        if (data.success) {
            window.location.reload();
        } else {
            alert('Book selection error: ' + (data.error || 'Unknown error'));
        }
    } catch (error) {
        console.error('Error:', error);
        alert('Book selection error: ' + error.message);
    }
}

/**
 * Delete a book and all related data
 * @param {number} bookId - ID of the book to delete
 */
async function deleteBook(bookId) {
    if (!confirm('Delete this book and all related data?')) {
        return;
    }

    try {
        const response = await fetch(`/delete-book/${bookId}/`, {
            method: 'POST',
            headers: {
                'X-CSRFToken': getCSRFToken()
            }
        });

        const data = await response.json();

        if (data.success) {
            window.location.reload();
        } else {
            alert('Deletion error: ' + (data.error || 'Unknown error'));
        }
    } catch (error) {
        console.error('Error:', error);
        alert('Deletion error: ' + error.message);
    }
}

/**
 * Clear all books and data
 */
async function handleClear() {
    if (!confirm('Delete all books and data?')) {
        return;
    }

    try {
        const response = await fetch('/clear/', {
            method: 'POST',
            headers: {
                'X-CSRFToken': getCSRFToken()
            }
        });

        const data = await response.json();

        if (data.success) {
            window.location.reload();
        } else {
            alert('Clear error: ' + (data.error || 'Unknown error'));
        }
    } catch (error) {
        console.error('Error:', error);
        alert('Clear error: ' + error.message);
    }
}
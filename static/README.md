# Static Files Structure

This directory contains all static assets (CSS and JavaScript) for the AskYourBook application.

## Directory Structure

```
static/
├── css/
│   ├── style.css          # Main application styles
│   └── messages.css       # Message and notification styles
└── js/
    ├── modal.js           # Modal window functionality for fragments
    ├── book-operations.js # Book management (select, delete, clear)
    ├── file-upload.js     # File upload with drag & drop
    └── main.js            # Main initialization and utilities
```

## CSS Files

### style.css
Main stylesheet containing all application styles:
- Layout and container styles
- File upload area
- Form elements (textarea, buttons)
- Books library display
- Current book information
- GPT-4 answer display
- Status badges
- Modal window
- Fragment links

### messages.css
Utility styles for messages and notifications:
- Warning messages (`.message-warning`)
- Success messages (`.message-success`)
- Error messages (`.message-error`)
- Response text formatting (`.response-text`)
- Hidden input class (`.hidden-input`)

## JavaScript Files

### modal.js
Handles fragment modal window functionality:
- `initChunksData(data)` - Initialize fragment data from server
- `showChunkModal(chunkIndex)` - Display modal with fragment details
- `closeChunkModal()` - Close the modal window
- `processFragmentLinks()` - Convert [Fragment #N] text to clickable links
- Window click handler to close modal when clicking outside

### book-operations.js
Book management operations:
- `getCSRFToken()` - Get CSRF token from page
- `selectBook(bookId)` - Select a book as current
- `deleteBook(bookId)` - Delete a book and related data
- `handleClear()` - Clear all books and data

### file-upload.js
File upload handling:
- `initFileUpload()` - Initialize file upload functionality
- Click to select file
- Drag and drop support
- File name display

### main.js
Main application functionality:
- `autoScrollToAnswer()` - Auto-scroll to GPT answer on page load
- `initStatusChecking(bookId)` - Poll server for book processing status
- DOMContentLoaded handler to initialize all features

## Load Order

JavaScript files are loaded in the following order in `index.html`:
1. `modal.js` - Modal functionality
2. `book-operations.js` - Book operations
3. `file-upload.js` - File upload
4. `main.js` - Main initialization (depends on other files)

## Usage

All files are loaded via Django's `{% static %}` template tag:

```html
<!-- CSS -->
<link rel="stylesheet" href="{% static 'css/style.css' %}">
<link rel="stylesheet" href="{% static 'css/messages.css' %}">

<!-- JavaScript -->
<script src="{% static 'js/modal.js' %}"></script>
<script src="{% static 'js/book-operations.js' %}"></script>
<script src="{% static 'js/file-upload.js' %}"></script>
<script src="{% static 'js/main.js' %}"></script>
```

## Development Notes

- All JavaScript code uses modern ES6+ syntax
- Comments are in English for better code readability
- CSS follows BEM-like naming conventions where appropriate
- No inline styles or scripts in HTML templates
- All functions are well-documented with JSDoc-style comments
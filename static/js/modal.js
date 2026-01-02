/* jshint esversion: 8, browser: true, devel: true, -W097, -W116 */
'use strict';

/**
 * Modal window functionality for displaying book fragments
 */

/**
 * @typedef {Object} Chunk
 * @property {number} chunk_index - Index of the chunk
 * @property {string} content - Chunk text content
 * @property {string} chapter - Chapter name/number
 * @property {number} page - Page number
 * @property {number} similarity - Similarity score
 * @property {number} word_count - Number of tokens/words
 */

// Store fragment data globally (will be set from template)
/** @type {Chunk[]|null} */
let chunksData = null;

/**
 * Initialize fragment data
 * @param {Chunk[]} data - Fragment data from server
 */
function initChunksData(data) {
    chunksData = data;
}

/**
 * Show a modal window with fragment details
 * @param {number} chunkIndex - Index of the fragment to display
 */
function showChunkModal(chunkIndex) {
    if (!chunksData) {
        alert('Fragment data unavailable');
        return;
    }

    // Find a fragment by chunk_index
    /** @type {Chunk|undefined} */
    const chunk = chunksData.find(c => c.chunk_index === chunkIndex);

    if (!chunk) {
        alert(`Fragment #${chunkIndex} not found`);
        return;
    }

    // Populate modal window
    document.getElementById('modal-chunk-title').textContent = `Fragment #${chunk.chunk_index}`;

    // Build metadata HTML
    let metaHtml = '';
    if (chunk.chapter) {
        metaHtml += `<span class="chunk-chapter">📖 ${chunk.chapter}</span>`;
    }
    if (chunk.page) {
        metaHtml += `<span class="chunk-page">📄 Page ${chunk.page}</span>`;
    }
    metaHtml += `<span class="chunk-similarity">Relevance: ${chunk.similarity.toFixed(2)}</span>`;
    metaHtml += `<span class="chunk-tokens">Tokens: ${chunk.word_count}</span>`;

    document.getElementById('modal-chunk-meta').innerHTML = metaHtml;
    document.getElementById('modal-chunk-content').textContent = chunk.content;

    // Show a modal window
    document.getElementById('chunkModal').style.display = 'block';
}

/**
 * Close the modal window
 */
function closeChunkModal() {
    document.getElementById('chunkModal').style.display = 'none';
}

/**
 * Close modal when clicking outside it
 */
window.onclick = function(event) {
    const modal = document.getElementById('chunkModal');
    if (event.target === modal) {
        closeChunkModal();
    }
};

/**
 * Process fragment links in GPT response
 * Converts [Fragment #N] text to clickable links
 */
function processFragmentLinks() {
    const gptContent = document.querySelector('.gpt-content');
    if (!gptContent) return;

    // Regular expressions for finding different variants of fragment links
    // Supports: [Фрагмент #N], [Фрагменті #N], [Фрагмента #N], [Fragment #N]
    const patterns = [
        /\[Фрагмент(?:і|а|у|ом|ів)?\s*#(\d+)]/gi,  // Ukrainian variants with different cases
        /\[Fragment\s*#(\d+)]/gi                      // English variant
    ];

    // Get HTML content
    let html = gptContent.innerHTML;

    // Replace all variants with clickable links
    patterns.forEach(pattern => {
        html = html.replace(pattern, function(match, chunkIndex) {
            return `<a href="javascript:void(0);" class="chunk-link" onclick="showChunkModal(${chunkIndex})">[Fragment #${chunkIndex}]</a>`;
        });
    });

    // Update content
    gptContent.innerHTML = html;
}
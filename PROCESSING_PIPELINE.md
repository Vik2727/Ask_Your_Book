# Text Processing Pipeline - AskYourBook

## Overview

Advanced text processing system for books with automatic chunking, header/footer removal, text normalization, metadata storage, vector embeddings generation, and FAISS indexing for semantic search.

## Architecture

```
Upload → Media Storage → DB (metadata) → Celery Task
                                              ↓
                                Advanced Processing Pipeline
                                              ↓
                ┌─────────────────────────────┴─────────────────────────────┐
                ↓                                                           ↓
      Text Extraction (8 formats)                              Advanced Text Cleaning
                ↓                                                           ↓
      Remove Headers/Footers                                    Normalize Text
                ↓                                                           ↓
      Detect Chapters                                      Split into Token-based Chunks
                ↓                                                           ↓
      Generate OpenAI Embeddings                              Save Chunks to DB
                ↓                                                           ↓
      Create FAISS Index                                      Update Book Status
                ↓
      Save Index to Media Storage
```

## Pipeline Steps

### 1. Text Extraction

**Function:** `extract_text_from_file(file_path)`

**Supported Formats:**
- **TXT** - Plain text with automatic encoding detection (chardet)
- **PDF** - Using pypdf library
- **DOCX** - Microsoft Word documents (python-docx)
- **EPUB** - E-books (ebooklib)
- **RTF** - Rich Text Format (striprtf)
- **MD** - Markdown files
- **ODT** - OpenDocument Text (odfpy)
- **FB2** - FictionBook 2.0 format (XML-based)

**Encoding Detection (TXT files):**
```python
def decode_txt_file(raw_bytes):
    """Decodes a TXT file with automatic encoding detection"""
    detected = chardet.detect(raw_bytes)
    encoding = detected['encoding'] or 'utf-8'

    # Try detected encoding
    try:
        return raw_bytes.decode(encoding)
    except (UnicodeDecodeError, LookupError):
        # Fallback chain for Cyrillic and other encodings
        for fallback_encoding in ['utf-8', 'cp1251', 'windows-1251', 'iso-8859-1', 'latin-1']:
            try:
                return raw_bytes.decode(fallback_encoding)
            except (UnicodeDecodeError, LookupError):
                continue
        return raw_bytes.decode('latin-1', errors='ignore')
```

**Error Handling:**
- Custom `TextExtractionError` exception for all extraction failures
- Detailed error messages for each file format
- Graceful fallback to alternative encodings

### 2. Remove Headers/Footers

**Function:** `remove_headers_footers(text)`

**What it removes:**
- Page numbers: `- 5 -`, `Page 5`, `стор. 5`, `[5]`
- Repetitive headers
- Repetitive footers

**Patterns:**
```python
r'^\s*-?\s*\d+\s*-?\s*$'      # - 5 -
r'^\s*[Pp]age\s+\d+\s*$'       # Page 5
r'^\s*[Сс]тор\.?\s+\d+\s*$'   # стор. 5
r'^\s*\[\s*\d+\s*\]\s*$'       # [5]
```

### 3. Advanced Text Cleaning Pipeline

**Function:** `advanced_text_cleaning_pipeline(text)`

**11 cleaning steps:**

1. **Normalize line breaks**
   - `\r\n` → `\n`
   - `\r` → `\n`

2. **Remove extra spaces**
   - Spaces at the beginning/end of lines
   - Multiple spaces → single space

3. **Remove tabs**
   - `\t` → ` ` (space)

4. **Normalize quotes**
   - `"` `"` → `"`
   - `'` `'` → `'`
   - `«` `»` → `"`

5. **Normalize dashes**
   - `–` `—` → `-`

6. **Remove multiple empty lines**
   - `\n\n\n+` → `\n\n` (maximum 2 consecutive)

7. **Remove invisible Unicode characters**
   - Removes: `[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]`

8. **Normalize punctuation spacing**
   - Remove spaces before: `,` `.` `!` `?` `;` `:`
   - Add space after if missing

9. **Final cleanup**
   - `.strip()` - remove spaces from edges

### 4. Chapter Detection

**Function:** `detect_chapters(text)`

**Detects chapters by patterns:**
- `Розділ 1`, `РОЗДІЛ 1`
- `Chapter 1`, `CHAPTER 1`
- `Глава 1`, `ГЛАВА 1`
- `I. Title` (Roman numerals)
- `1. TITLE` (Ukrainian capital letters)

**Patterns:**
```python
r'^(Розділ|РОЗДІЛ|Chapter|CHAPTER|Глава|ГЛАВА)\s+(\d+|[IVX]+)(.*)$'
r'^([IVX]+)\.\s+(.+)$'
r'^(\d+)\.\s+([А-ЯЇІЄҐ][А-ЯЏІЄҐа-яїієґ\s]{3,})$'
```

**Result:**
```python
[
    {
        'position': 0,
        'chapter': 'Chapter 1. Introduction',
        'line_number': 5
    },
    ...
]
```

### 5. Token-based Chunking

**Function:** `split_into_chunks(text, book_id, chunk_size=750, overlap=50)`

**Key Features:**
- Uses **tiktoken** library for accurate token counting (OpenAI tokenization)
- Encoding: `cl100k_base` (same as GPT-4 and text-embedding-3-small)
- Default chunk size: **750 tokens** (optimized for embeddings and context)
- Overlap: **50 tokens** (ensures context continuity)

**Chunking Logic:**
1. Iterates through text using token positions
2. Attempts to split at sentence boundaries (`.`, `!`, `?`, `\n\n`)
3. Uses helper function `find_sentence_boundary()` to reduce complexity
4. Ensures chunks don't exceed token limit
5. Adds overlap for context preservation

**Helper Function:**
```python
def find_sentence_boundary(content, encoding, chunk_tokens, token_position, end_token_position):
    """Finds natural sentence boundary for chunk splitting"""
    last_sentence_pos = max(
        content.rfind('.'),
        content.rfind('!'),
        content.rfind('?'),
        content.rfind('\n\n')
    )

    # Only split if sentence boundary is in last 70% of chunk
    if last_sentence_pos > len(content) * 0.3:
        content = content[:last_sentence_pos + 1]
        chunk_tokens = encoding.encode(content)
        end_token_position = token_position + len(chunk_tokens)

    return content, chunk_tokens, end_token_position
```

**Chunk Metadata:**
- `book_id` - Book ID
- `chunk_index` - Sequential number (0, 1, 2, ...)
- `chapter` - Chapter name (auto-detected)
- `page` - Approximate page number (~2000 chars/page)
- `position` - Position in text (character offset)
- `content` - Chunk content
- `word_count` - Word count (auto-calculated)
- `char_count` - Character count (auto-calculated)

**Example chunk:**
```python
{
    'book_id': 1,
    'chunk_index': 0,
    'content': 'Text of the first chunk...',
    'chapter': 'Chapter 1. Introduction',
    'page': 1,
    'position': 0,
    'word_count': 150,
    'char_count': 950
}
```

### 6. Generate OpenAI Embeddings

**Function:** `generate_embeddings(texts)`

**Configuration:**
- Model: `text-embedding-3-small` (configurable via environment)
- Dimensions: 1536
- Batch processing: All chunks in single API call

**Process:**
1. Takes list of text chunks
2. Sends to OpenAI Embeddings API
3. Returns numpy array of shape (n_chunks, 1536)

**Error Handling:**
- OpenAI API errors propagate naturally (removed try-except wrapper for simplicity)
- Detailed error messages from OpenAI SDK

**Cost:**
- ~$0.02 per 1M tokens
- Example: 100-page book ≈ 75,000 tokens ≈ $0.0015

### 7. Create FAISS Index

**Function:** `create_faiss_index(embeddings, book_id)`

**Configuration:**
- Index type: **IndexFlatL2** (exact L2 distance search)
- Dimension: 1536 (matches OpenAI embeddings)

**Process:**
```python
import faiss
import numpy as np

dimension = 1536
index = faiss.IndexFlatL2(dimension)

# Convert to float32 (FAISS requirement)
embeddings_array = np.array(embeddings).astype('float32')

# Add vectors to index
index.add(embeddings_array)

return index
```

**Index Types:**
- **IndexFlatL2**: Exact search, best accuracy, slower for large datasets
- Alternative: **IndexIVFFlat** for faster approximate search on large datasets

### 8. Save FAISS Index

**Function:** `save_faiss_index(index, book)`

**Storage:**
- Location: `media/faiss_indices/`
- Filename: Sanitized book name + `.index`
- Example: `media/faiss_indices/clean_code_robert_martin.index`

**Sanitization:**
- Removes special characters
- Replaces spaces with underscores
- Converts to lowercase
- Truncates to 100 characters

**Database Update:**
```python
book.faiss_index_path = index_path
book.save(update_fields=['faiss_index_path'])
```

### 9. Load FAISS Index

**Function:** `load_faiss_index(book)`

**Process:**
1. Checks if `book.faiss_index_path` exists
2. Verifies file exists on disk
3. Loads index using `faiss.read_index()`
4. Returns index object

**Error Handling:**
- Returns None if index not found
- Propagates FAISS errors for corrupted indices

### 10. Save Chunks to DB

**Function:** `save_chunks_to_db(book, chunks_data)`

**Optimizations:**
- Deletes old chunks before saving new ones
- Uses `bulk_create()` for efficiency (~100x faster than individual saves)
- Automatically calculates statistics on save

**Process:**
```python
# Delete old chunks
book.chunks.all().delete()

# Create BookChunk objects
chunk_objects = [
    BookChunk(
        book=book,
        content=chunk['content'],
        chunk_index=chunk['chunk_index'],
        chapter=chunk.get('chapter', ''),
        page=chunk.get('page', 0),
        position=chunk.get('position', 0),
        word_count=chunk.get('word_count', 0),
        char_count=chunk.get('char_count', 0)
    )
    for chunk in chunks_data
]

# Bulk insert
BookChunk.objects.bulk_create(chunk_objects)
```

## Database Models

### UploadedBook

Main book model with fields:
- `file` - FileField (media storage)
- `original_filename` - Original filename
- `status` - pending/processing/completed/failed
- `raw_text` - Original text
- `cleaned_text` - Cleaned text
- `word_count`, `char_count`, `line_count` - Statistics
- `faiss_index_path` - Path to FAISS index file
- `error_message` - Error message if processing failed

### BookChunk

Chunk model with fields:
- `book` - ForeignKey to UploadedBook
- `content` - Chunk content
- `chunk_index` - Sequential number
- `chapter` - Chapter name
- `page` - Page number
- `position` - Position in text
- `word_count`, `char_count` - Statistics

**Indexes:**
```python
indexes = [
    Index(fields=['book', 'chunk_index']),
    Index(fields=['book', 'chapter']),
]
```

**Ordering:**
```python
ordering = ['book', 'chunk_index']
```

## Semantic Search

### Function: `semantic_search(query, book_id, top_k=5)`

**Process:**
1. Load FAISS index for the book
2. Generate embedding for the query (using OpenAI)
3. Search index for top_k most similar chunks
4. Retrieve chunk metadata from database
5. Return results with similarity scores

**Implementation:**
```python
def semantic_search(query, book_id, top_k=5):
    # Load book and index
    book = UploadedBook.objects.get(id=book_id)
    index = load_faiss_index(book)

    # Generate query embedding
    query_embedding = generate_embeddings([query])[0]
    query_vector = np.array([query_embedding]).astype('float32')

    # Search
    distances, indices = index.search(query_vector, top_k)

    # Retrieve chunks
    chunks = []
    for idx, distance in zip(indices[0], distances[0]):
        chunk = book.chunks.all()[idx]
        chunks.append({
            'content': chunk.content,
            'chapter': chunk.chapter,
            'page': chunk.page,
            'distance': float(distance),
            'chunk_index': chunk.chunk_index
        })

    return {
        'chunks': chunks,
        'total_found': len(chunks)
    }
```

### Distance Metrics:
- **L2 Distance**: Lower is better (0 = identical)
- Typical ranges: 0.5-1.5 (very relevant), 1.5-2.5 (somewhat relevant), >2.5 (less relevant)

## GPT-4 Answer Generation

### Function: `generate_gpt4_answer(query, search_results)`

**Process:**
1. Takes user query and search results from FAISS
2. Formats context from top 5 chunks
3. Sends to GPT-4 with system prompt
4. Returns answer with metadata

**System Prompt:**
```python
You are a helpful assistant that answers questions based on the provided book excerpts.
Answer the question using ONLY the information from the excerpts below.
If the information is not in the excerpts, say so.
Always cite which excerpt number you're using.
```

**Cost:**
- Input: ~$0.01 per 1K tokens
- Output: ~$0.03 per 1K tokens
- Example query: 4,000 input + 500 output ≈ $0.055

## Usage

### Upload Book

```python
from books.models import UploadedBook
from books.tasks import process_uploaded_book

# Create record
book = UploadedBook.objects.create(
    file=uploaded_file,
    original_filename=uploaded_file.name,
    file_size=uploaded_file.size,
    status='pending'
)

# Start processing
task = process_uploaded_book.delay(book.id)
```

### Get Chunks

```python
# All chunks
chunks = book.chunks.all()

# Chunks from specific chapter
chapter_chunks = book.chunks.filter(chapter__contains='Chapter 1')

# Chunk by index
chunk = book.chunks.get(chunk_index=0)

# Chunks from specific page
page_chunks = book.chunks.filter(page=5)

# Chunks from position range
position_chunks = book.chunks.filter(position__gte=1000, position__lt=2000)
```

### Semantic Search

```python
from books.tasks import semantic_search

# Search in book
results = semantic_search("What is the main idea?", book_id=1, top_k=5)

# Results structure
{
    'chunks': [
        {
            'content': 'Text of the chunk...',
            'chapter': 'Chapter 1',
            'page': 5,
            'distance': 0.85,
            'chunk_index': 12
        },
        ...
    ],
    'total_found': 5
}
```

### Generate Answer

```python
from books.tasks import generate_gpt4_answer, semantic_search

# Search and generate answer
query = "What are the main principles?"
search_results = semantic_search(query, book_id=1, top_k=5)
answer = generate_gpt4_answer(query, search_results)

# Answer structure
{
    'success': True,
    'answer': 'Based on the excerpts...',
    'model': 'gpt-4-turbo-preview',
    'tokens_used': 4500
}
```

### Text Search in Chunks

```python
# Text search
matching_chunks = BookChunk.objects.filter(
    book=book,
    content__icontains='search term'
)

# With context (neighboring chunks)
for chunk in matching_chunks:
    prev_chunk = book.chunks.filter(chunk_index=chunk.chunk_index-1).first()
    next_chunk = book.chunks.filter(chunk_index=chunk.chunk_index+1).first()
```

## Statistics and Monitoring

### Admin Panel

**View Books:**
- Number of chunks
- Processing status
- File size
- Text statistics
- FAISS index status

**View Chunks:**
- Chapter
- Page
- Position
- Statistics
- Content

### Django Shell

```python
from books.models import UploadedBook, BookChunk

# Book statistics
book = UploadedBook.objects.get(id=1)
print(f"Chunks: {book.chunks.count()}")
print(f"Chapters: {book.chunks.values('chapter').distinct().count()}")
print(f"Pages: ~{book.char_count // 2000}")
print(f"FAISS Index: {book.faiss_index_path}")

# Distribution by chapters
for chapter in book.chunks.values('chapter').distinct():
    count = book.chunks.filter(chapter=chapter['chapter']).count()
    print(f"{chapter['chapter']}: {count} chunks")
```

## Performance

### Optimizations

1. **Bulk Create**
   - Creates all chunks in one query
   - ~100x faster than individual `save()` calls

2. **Database Indexes**
   - Fast lookup by `book + chunk_index`
   - Fast lookup by `book + chapter`

3. **Select Related**
   ```python
   chunks = BookChunk.objects.select_related('book').filter(...)
   ```

4. **Prefetch Related**
   ```python
   books = UploadedBook.objects.prefetch_related('chunks').all()
   ```

5. **Token-based Chunking**
   - Uses tiktoken for accurate token counting
   - Ensures chunks fit within model context windows
   - Optimized for OpenAI embeddings

6. **FAISS Indexing**
   - Millisecond-level similarity search
   - Efficient memory usage
   - Scales to millions of vectors

### Performance Testing

```python
import time
from books.tasks import process_uploaded_book

start = time.time()
result = process_uploaded_book(book_id=1)
elapsed = time.time() - start

print(f"Processing time: {elapsed:.2f}s")
print(f"Chunks created: {result.get('chunks_count', 0)}")
print(f"Words processed: {result.get('word_count', 0)}")
print(f"Embeddings generated: {result.get('chunks_count', 0)}")
print(f"FAISS index created: {bool(result.get('faiss_index_path'))}")
```

**Typical Performance:**
- 100-page book: ~5-10 seconds
- Text extraction: ~0.5s
- Cleaning: ~0.2s
- Chunking: ~0.5s
- Embeddings: ~3-5s (depends on API latency)
- FAISS indexing: ~0.1s

## Troubleshooting

### Encoding Error

```python
# If file is not UTF-8, try other encodings:
# The system automatically tries: utf-8, cp1251, windows-1251, iso-8859-1, latin-1
# If issues persist, manually specify encoding:

with book.file.open('rb') as f:
    raw_bytes = f.read()
    text = raw_bytes.decode('cp1252')  # Example: Western European
```

### Too Many Chunks

```python
# Increase chunk_size
chunks = split_into_chunks(text, book_id, chunk_size=1000)  # Instead of 750
```

### Chapters Not Detected

```python
# Add custom patterns in detect_chapters()
custom_patterns = [
    r'^Part\s+(\d+)',
    r'^Section\s+([IVX]+)',
]
```

### OpenAI API Errors

**Rate Limit:**
- Wait and retry with exponential backoff
- Upgrade OpenAI plan for higher limits

**Invalid API Key:**
- Verify `OPENAI_API_KEY` in `.env` file
- Check key at https://platform.openai.com/api-keys

**Insufficient Credits:**
- Add payment method at https://platform.openai.com/account/billing
- Check usage at https://platform.openai.com/usage

### FAISS Index Errors

**Index Not Found:**
```python
# Rebuild index
from books.tasks import add_embeddings_to_book
add_embeddings_to_book(book_id)
```

**Corrupted Index:**
```python
# Delete and rebuild
import os
if os.path.exists(book.faiss_index_path):
    os.remove(book.faiss_index_path)
add_embeddings_to_book(book_id)
```

**Dimension Mismatch:**
- Ensure all embeddings use same model (text-embedding-3-small)
- Dimension must be 1536

## Code Quality

### Recent Improvements

- ✅ Removed all print() statements
- ✅ Reduced cognitive complexity (all functions ≤15)
- ✅ Custom `TextExtractionError` exception
- ✅ Helper functions: `decode_txt_file()`, `find_sentence_boundary()`
- ✅ Removed unused variables
- ✅ Removed empty try-except blocks
- ✅ All comments in English
- ✅ Type hints where applicable
- ✅ Logging configuration (WARNING level for libraries)

### Cognitive Complexity

**Before:**
- `process_uploaded_book()`: 16
- `split_into_chunks()`: 18

**After:**
- All functions: ≤15
- Achieved by extracting helper functions

## Future Enhancements

- [ ] Support for more file formats (HTML, JSON, CSV)
- [ ] Automatic language detection
- [ ] OCR for PDF images
- [ ] Summarization of each chunk
- [ ] Named Entity Recognition (NER)
- [ ] Sentiment analysis
- [ ] Alternative embedding models (sentence-transformers)
- [ ] Hybrid search (combining semantic + keyword search)
- [ ] Query expansion and refinement
- [ ] Multi-language support

## Author

AskYourBook Team - 2025
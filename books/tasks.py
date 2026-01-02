import re
import os
import chardet
import tiktoken
import numpy as np
import faiss
from openai import OpenAI
from celery import shared_task
from django.utils import timezone
from django.conf import settings
from .models import UploadedBook, BookChunk


class TextExtractionError(Exception):
    """Custom exception for text extraction errors from various file formats"""
    pass


def decode_txt_file(raw_bytes):
    """
    Decodes a TXT file with automatic encoding detection

    Args:
        raw_bytes (bytes): Raw file bytes

    Returns:
        str: Decoded text
    """
    # Automatically detect file encoding
    detected = chardet.detect(raw_bytes)
    encoding = detected['encoding'] or 'utf-8'

    # Decode with detected encoding
    try:
        return raw_bytes.decode(encoding)
    except (UnicodeDecodeError, LookupError):
        # If failed to decode, try other encodings
        for fallback_encoding in ['utf-8', 'cp1251', 'windows-1251', 'iso-8859-1', 'latin-1']:
            try:
                return raw_bytes.decode(fallback_encoding)
            except (UnicodeDecodeError, LookupError):
                continue
        # If nothing worked, use latin-1 with error ignoring
        return raw_bytes.decode('latin-1', errors='ignore')


@shared_task(bind=True)
def process_uploaded_book(self, book_id):
    """
    Celery task for processing an uploaded file

    Pipeline:
    1. Read file from the disk
    2. Extract text
    3. Clean text
    4. Save to a database
    5. Calculate statistics
    """
    book = None  # Initialize to avoid reference before assignment
    try:
        # Get book object from a database
        book = UploadedBook.objects.get(id=book_id)

        # Update status
        book.status = 'processing'
        book.save()

        # Step 1: Determine a file format and extract text
        file_extension = '.' + book.original_filename.split('.')[-1].lower()

        # Get file path on disk
        file_path = book.file.path

        # Extract text depending on format
        if file_extension == '.txt':
            # For TXT files use automatic encoding detection
            with book.file.open('rb') as f:
                raw_bytes = f.read()
            raw_text = decode_txt_file(raw_bytes)
        else:
            # For other formats use special extractors
            raw_text = extract_text_from_file(file_path, file_extension)

        # Save original text
        book.raw_text = raw_text

        # Step 2: Remove headers/footers
        text_without_headers = remove_headers_footers(raw_text)

        # Step 3: Clean and normalize text through an advanced pipeline
        cleaned_text = advanced_text_cleaning_pipeline(text_without_headers)
        book.cleaned_text = cleaned_text

        # Step 4: Split into chunks and save
        chunks_data = split_into_chunks(cleaned_text, book.id)
        save_chunks_to_db(book, chunks_data)

        # Step 5: Calculate statistics
        book.word_count = len(cleaned_text.split())
        book.char_count = len(cleaned_text)
        book.line_count = len(cleaned_text.split('\n'))

        # Step 6: Generate embeddings and create FAISS index
        add_embeddings_to_book(book)

        # Update status and processing time
        book.status = 'completed'
        book.processed_at = timezone.now()
        book.save()

        # Get the number of created chunks
        chunks_count = book.chunks.count()

        return {
            'status': 'success',
            'book_id': book_id,
            'word_count': book.word_count,
            'char_count': book.char_count,
            'chunks_count': chunks_count
        }

    except UploadedBook.DoesNotExist:
        return {
            'status': 'error',
            'message': f'Book with id {book_id} not found'
        }
    except UnicodeDecodeError as e:
        if book:
            book.status = 'failed'
            book.error_message = f'File encoding error: {str(e)}'
            book.save()
        return {
            'status': 'error',
            'message': str(e)
        }
    except Exception as e:
        if book:
            book.status = 'failed'
            book.error_message = str(e)
            book.save()
        raise


def remove_headers_footers(text):
    """
    Removes repeating headers and footers

    Strategy:
    - Finds lines that repeat at the start / end of pages
    - Removes page numbers
    - Removes typical header/footer patterns
    """
    if not text:
        return ""

    lines = text.split('\n')

    # Remove lines with page numbers (e.g.: "- 5 -", "Page 5", "page 5")
    page_number_patterns = [
        r'^\s*-?\s*\d+\s*-?\s*$',  # - 5 -
        r'^\s*[Pp]age\s+\d+\s*$',  # Page 5
        r'^\s*[Сс]тор\.?\s+\d+\s*$',  # page 5 (Cyrillic)
        r'^\s*\[\s*\d+\s*\]\s*$',  # [5]
    ]

    cleaned_lines = []
    for line in lines:
        is_page_number = False
        for pattern in page_number_patterns:
            if re.match(pattern, line):
                is_page_number = True
                break
        if not is_page_number:
            cleaned_lines.append(line)

    return '\n'.join(cleaned_lines)


def advanced_text_cleaning_pipeline(text):
    """
    Advanced pipeline for text cleaning and normalization

    Steps:
    1. Normalize line breaks
    2. Remove extra spaces
    3. Remove special characters
    4. Normalize quotes and dashes
    5. Remove multiple empty lines
    6. Final normalization
    """
    if not text:
        return ""

    # Step 1: Normalize line breaks
    cleaned = text.replace('\r\n', '\n').replace('\r', '\n')

    # Step 2: Remove extra spaces at the start and end of lines
    lines = [line.strip() for line in cleaned.split('\n')]
    cleaned = '\n'.join(lines)

    # Step 3: Remove extra spaces inside lines (keep one)
    cleaned = re.sub(r' {2,}', ' ', cleaned)

    # Step 4: Remove tabs
    cleaned = cleaned.replace('\t', ' ')

    # Step 5: Normalize quotes
    # Replace various types of quotes with standard ones
    cleaned = cleaned.replace('"', '"').replace('"', '"')
    cleaned = cleaned.replace(''', "'").replace(''', "'")
    cleaned = cleaned.replace('«', '"').replace('»', '"')

    # Step 6: Normalize dashes
    # Replace various types of dashes with standard hyphen or dash
    cleaned = cleaned.replace('–', '-').replace('—', '-')

    # Step 7: Remove multiple empty lines (keep max 2 in a row)
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)

    # Step 8: Remove invisible Unicode characters
    cleaned = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]', '', cleaned)

    # Step 9: Remove spaces before punctuation marks
    cleaned = re.sub(r'\s+([,.!?;:])', r'\1', cleaned)

    # Step 10: Add space after punctuation marks if missing
    cleaned = re.sub(r'([,.!?;:])([^\s\n])', r'\1 \2', cleaned)

    # Step 11: Final cleaning
    cleaned = cleaned.strip()

    return cleaned


def detect_chapters(text):
    """
    Detects chapters in text

    Searches for patterns:
    - "Chapter 1", "CHAPTER 1" (English)
    - "Розділ 1", "РОЗДІЛ 1" (Ukrainian)
    - "Глава 1", "ГЛАВА 1" (Russian)
    - "I. Title", "1. Title"
    - Titles in uppercase

    Returns:
        List[dict]: [{'position': int, 'chapter': str}, ...]
    """
    chapters = []

    # Patterns for chapters
    chapter_patterns = [
        r'^(Розділ|РОЗДІЛ|Chapter|CHAPTER|Глава|ГЛАВА)\s+(\d+|[IVX]+)(.*)$',
        r'^([IVX]+)\.\s+(.+)$',
        r'^(\d+)\.\s+([А-ЯЇІЄҐ][А-ЯЇІЄҐа-яїієґ\s]{3,})$',
    ]

    lines = text.split('\n')
    position = 0

    for line_idx, line in enumerate(lines):
        line_stripped = line.strip()

        # Check patterns
        for pattern in chapter_patterns:
            match = re.match(pattern, line_stripped)
            if match:
                chapter_name = line_stripped
                chapters.append({
                    'position': position,
                    'chapter': chapter_name,
                    'line_number': line_idx + 1
                })
                break

        position += len(line) + 1  # +1 for \n

    return chapters


def find_sentence_boundary(content, encoding, chunk_tokens, token_position, end_token_position):
    """
    Finds natural sentence boundary for chunk splitting

    Args:
        content (str): Current chunk content
        encoding: Tiktoken encoding
        chunk_tokens (list): Current chunk tokens
        token_position (int): Start position in tokens
        end_token_position (int): End position in tokens

    Returns:
        tuple: (adjusted_content, adjusted_chunk_tokens, adjusted_end_position)
    """
    # Find last sentence delimiter in decoded text
    last_sentence_pos = max(
        content.rfind('.'),
        content.rfind('!'),
        content.rfind('?'),
        content.rfind('\n\n')
    )

    # If found the sentence boundary far enough (>30% of text), cut to it
    if last_sentence_pos > len(content) * 0.3:
        content = content[:last_sentence_pos + 1]
        # Re-encode trimmed text to find the exact token count
        chunk_tokens = encoding.encode(content)
        end_token_position = token_position + len(chunk_tokens)

    return content, chunk_tokens, end_token_position


def split_into_chunks(text, book_id, chunk_size_tokens=750, overlap_tokens=50):
    """
    Splits text into chunks with metadata based on tiktoken tokens

    Args:
        text (str): Text to split
        book_id (int): Book ID
        chunk_size_tokens (int): Chunk size in tokens (default 750, range 500-1000)
        overlap_tokens (int): Overlap between chunks in tokens (default 50)

    Returns:
        List[dict]: List of chunks with metadata
    """
    if not text:
        return []

    # Detect chapters
    chapters = detect_chapters(text)

    # Initialize tiktoken encoder (cl100k_base for GPT-3.5-turbo, GPT-4, text-embedding-ada-002)
    encoding = tiktoken.get_encoding("cl100k_base")

    # Tokenize entire text
    tokens = encoding.encode(text)

    chunks = []
    chunk_index = 0
    token_position = 0

    while token_position < len(tokens):
        # Determine the end of a chunk in tokens
        end_token_position = min(token_position + chunk_size_tokens, len(tokens))

        # Extract tokens for chunk
        chunk_tokens = tokens[token_position:end_token_position]

        # Decode tokens back to text
        content = encoding.decode(chunk_tokens)

        # Try to find a sentence boundary for more natural splitting
        if end_token_position < len(tokens):
            content, chunk_tokens, end_token_position = find_sentence_boundary(
                content, encoding, chunk_tokens, token_position, end_token_position
            )

        content = content.strip()

        if content:  # Skip empty chunks
            # Find position in the original text (approximately)
            # Decode all tokens before this chunk
            char_position = len(encoding.decode(tokens[:token_position]))

            # Determine which chapter the chunk belongs to
            current_chapter = ""
            for chapter in reversed(chapters):
                if chapter['position'] <= char_position:
                    current_chapter = chapter['chapter']
                    break

            # Approximate page number (assume ~400 tokens per page)
            page_number = (token_position // 400) + 1

            chunk_data = {
                'book_id': book_id,
                'chunk_index': chunk_index,
                'content': content,
                'chapter': current_chapter,
                'page': page_number,
                'position': char_position,
                'token_count': len(chunk_tokens)  # Add actual token count
            }

            chunks.append(chunk_data)
            chunk_index += 1

        # Move to the next chunk with overlap
        token_position = end_token_position - overlap_tokens if end_token_position < len(tokens) else end_token_position

    return chunks


def save_chunks_to_db(book, chunks_data):
    """
    Saves chunks to a database

    Args:
        book (UploadedBook): Book object
        chunks_data (List[dict]): List of chunks with metadata
    """
    # First, delete old chunks if they exist
    BookChunk.objects.filter(book=book).delete()

    # Create new chunks
    chunks_to_create = []
    for chunk_data in chunks_data:
        content = chunk_data['content']
        chunk = BookChunk(
            book=book,
            content=content,
            chunk_index=chunk_data['chunk_index'],
            chapter=chunk_data['chapter'],
            page=chunk_data['page'],
            position=chunk_data['position'],
            # Manually calculate statistics since bulk_create doesn't call save()
            # word_count now stores token count (not words!)
            word_count=chunk_data.get('token_count', len(content.split())),
            char_count=len(content)
        )
        chunks_to_create.append(chunk)

    # Bulk create for efficiency
    BookChunk.objects.bulk_create(chunks_to_create)


def text_cleaning_pipeline(text):
    """
    Basic pipeline for text cleaning (kept for backward compatibility)
    """
    return advanced_text_cleaning_pipeline(text)


def extract_keywords(text, limit=10):
    """
    Extracts keywords from text

    Simple implementation - can be replaced with more complex algorithms
    (TF-IDF, RAKE, etc.)
    """
    # Remove punctuation
    text = re.sub(r'[^\w\s]', '', text.lower())

    # Split into words
    words = text.split()

    # Remove very short words
    words = [w for w in words if len(w) > 3]

    # Count frequency
    word_freq = {}
    for word in words:
        word_freq[word] = word_freq.get(word, 0) + 1

    # Sort by frequency
    sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)

    # Return top N words
    return [word for word, freq in sorted_words[:limit]]


# ============================================================================
# TEXT EXTRACTION FUNCTIONS FOR DIFFERENT FILE FORMATS
# ============================================================================

def extract_text_from_pdf(file_path):
    """
    Extracts text from a PDF file

    Args:
        file_path: Path to a PDF file

    Returns:
        str: Extracted text
    """
    try:
        from pypdf import PdfReader  # Using pypdf instead of PyPDF2 (fixes CVE-2023-36464)

        reader = PdfReader(file_path)
        text = []

        for page_num, page in enumerate(reader.pages, 1):
            page_text = page.extract_text()
            if page_text:
                text.append(page_text)

        return '\n\n'.join(text)
    except Exception as e:
        raise TextExtractionError(f'Error extracting text from PDF: {str(e)}') from e


def extract_text_from_docx(file_path):
    """
    Extracts text from a DOCX file

    Args:
        file_path: Path to a DOCX file

    Returns:
        str: Extracted text
    """
    try:
        from docx import Document

        doc = Document(file_path)
        text = []

        for paragraph in doc.paragraphs:
            if paragraph.text.strip():
                text.append(paragraph.text)

        return '\n'.join(text)
    except Exception as e:
        raise TextExtractionError(f'Error extracting text from DOCX: {str(e)}') from e


def extract_text_from_epub(file_path):
    """
    Extracts text from an EPUB file

    Args:
        file_path: Path to an EPUB file

    Returns:
        str: Extracted text
    """
    try:
        import ebooklib
        from ebooklib import epub
        from html.parser import HTMLParser

        class HTMLTextExtractor(HTMLParser):
            def __init__(self):
                super().__init__()
                self.text = []

            def handle_data(self, data):
                self.text.append(data)

            def get_text(self):
                return ''.join(self.text)

        book = epub.read_epub(file_path)
        text = []

        for item in book.get_items():
            if item.get_type() == ebooklib.ITEM_DOCUMENT:
                parser = HTMLTextExtractor()
                parser.feed(item.get_content().decode('utf-8'))
                text.append(parser.get_text())

        return '\n\n'.join(text)
    except Exception as e:
        raise TextExtractionError(f'Error extracting text from EPUB: {str(e)}') from e


def extract_text_from_rtf(file_path):
    """
    Extracts text from an RTF file

    Args:
        file_path: Path to an RTF file

    Returns:
        str: Extracted text
    """
    try:
        from striprtf.striprtf import rtf_to_text

        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            rtf_content = f.read()

        text = rtf_to_text(rtf_content)
        return text
    except Exception as e:
        raise TextExtractionError(f'Error extracting text from RTF: {str(e)}') from e


def extract_text_from_markdown(file_path):
    """
    Extracts text from a Markdown file

    Args:
        file_path: Path to an MD file

    Returns:
        str: Extracted text
    """
    try:
        import markdown
        from html.parser import HTMLParser

        class HTMLTextExtractor(HTMLParser):
            def __init__(self):
                super().__init__()
                self.text = []

            def handle_data(self, data):
                self.text.append(data)

            def get_text(self):
                return ''.join(self.text)

        with open(file_path, 'r', encoding='utf-8') as f:
            md_content = f.read()

        # Convert Markdown to HTML
        html = markdown.markdown(md_content)

        # Extract text from HTML
        parser = HTMLTextExtractor()
        parser.feed(html)

        return parser.get_text()
    except Exception as e:
        raise TextExtractionError(f'Error extracting text from Markdown: {str(e)}') from e


def extract_text_from_odt(file_path):
    """
    Extracts text from an ODT file

    Args:
        file_path: Path to an ODT file

    Returns:
        str: Extracted text
    """
    try:
        from odf import text, teletype
        from odf.opendocument import load

        doc = load(file_path)
        text_content = []

        for paragraph in doc.getElementsByType(text.P):
            text_content.append(teletype.extractText(paragraph))

        return '\n'.join(text_content)
    except Exception as e:
        raise TextExtractionError(f'Error extracting text from ODT: {str(e)}') from e


def extract_text_from_fb2(file_path):
    """
    Extracts text from FB2 file (FictionBook 2.0)

    Args:
        file_path: Path to FB2 file

    Returns:
        str: Extracted text
    """
    try:
        import xml.etree.ElementTree as ET

        tree = ET.parse(file_path)
        root = tree.getroot()

        # FB2 usually has namespace
        # Determine namespace if present
        namespace = ''
        if root.tag.startswith('{'):
            namespace = root.tag[root.tag.find('{'):root.tag.find('}') + 1]

        text_content = []

        # Find all <p> elements in <body>
        for body in root.findall(f'.//{namespace}body'):
            for p in body.findall(f'.//{namespace}p'):
                if p.text:
                    text_content.append(p.text.strip())

        return '\n\n'.join(text_content)
    except Exception as e:
        raise TextExtractionError(f'Error extracting text from FB2: {str(e)}') from e


def extract_text_from_file(file_path, file_extension):
    """
    Universal function for extracting text from a file

    Args:
        file_path: Path to file
        file_extension: File extension (e.g.: '.pdf', '.docx')

    Returns:
        str: Extracted text
    """
    file_extension = file_extension.lower()

    extractors = {
        '.pdf': extract_text_from_pdf,
        '.docx': extract_text_from_docx,
        '.doc': extract_text_from_docx,
        '.epub': extract_text_from_epub,
        '.rtf': extract_text_from_rtf,
        '.md': extract_text_from_markdown,
        '.odt': extract_text_from_odt,
        '.fb2': extract_text_from_fb2,
    }

    if file_extension in extractors:
        return extractors[file_extension](file_path)
    elif file_extension == '.txt':
        # For TXT files use existing logic with auto-detection of encoding
        return None  # Will be processed separately in process_uploaded_book
    else:
        raise TextExtractionError(f'Unsupported file format: {file_extension}')


# ============================================================================
# VECTOR EMBEDDINGS & FAISS FUNCTIONS
# ============================================================================

def generate_embeddings(texts, model="text-embedding-3-small"):
    """
    Generates vector embeddings for texts using OpenAI API

    Args:
        texts (List[str]): List of texts for a vectorization
        model (str): OpenAI model for embeddings (text-embedding-3-small or text-embedding-3-large)

    Returns:
        np.ndarray: Array of embedding vectors
    """
    # Initialize OpenAI client
    api_key = os.getenv('OPENAI_API_KEY')
    if not api_key or api_key == 'your_openai_api_key_here':
        raise ValueError('OPENAI_API_KEY not configured in .env file')

    client = OpenAI(api_key=api_key)

    # Use model from .env or default parameter
    embedding_model = os.getenv('OPENAI_EMBEDDING_MODEL', model)

    # OpenAI API supports batch requests (up to 2048 texts at once)
    # Split into batches if needed
    batch_size = 100  # Optimal batch size
    all_embeddings = []

    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]

        response = client.embeddings.create(
            input=batch,
            model=embedding_model
        )

        # Extract embeddings from response
        batch_embeddings = [item.embedding for item in response.data]
        all_embeddings.extend(batch_embeddings)

    # Convert to a numpy array
    embeddings_array = np.array(all_embeddings, dtype='float32')

    return embeddings_array


def create_faiss_index(embeddings, index_type='L2'):
    """
    Creates FAISS index from vector embeddings

    Args:
        embeddings (np.ndarray): Array of embedding vectors
        index_type (str): Index type ('L2' for Euclidean distance or 'IP' for cosine similarity)

    Returns:
        faiss.Index: FAISS index
    """
    dimension = embeddings.shape[1]

    # Create index
    if index_type == 'L2':
        # L2 (Euclidean distance) - for exact search
        index = faiss.IndexFlatL2(dimension)
    elif index_type == 'IP':
        # IP (Inner Product) - for cosine similarity
        # Need to normalize vectors
        faiss.normalize_L2(embeddings)
        index = faiss.IndexFlatIP(dimension)
    else:
        raise ValueError(f"Unknown index type: {index_type}. Use 'L2' or 'IP'")

    # Add vectors to the index
    index.add(embeddings)

    return index


def save_faiss_index(index, book):
    """
    Saves FAISS index to disk

    Args:
        index (faiss.Index): FAISS index
        book (UploadedBook): Book object

    Returns:
        str: Path to saved index
    """
    # Create a directory for indices if it doesn't exist
    indices_dir = os.path.join(settings.MEDIA_ROOT, 'faiss_indices')
    os.makedirs(indices_dir, exist_ok=True)

    # Sanitize filename - remove extension and special characters
    import re
    base_filename = os.path.splitext(book.original_filename)[0]
    # Replace spaces and special chars with underscores
    safe_filename = re.sub(r'[^\w\-]', '_', base_filename)
    # Remove multiple underscores
    safe_filename = re.sub(r'_+', '_', safe_filename)

    # Generate a file path using a book filename
    index_filename = f'{safe_filename}.index'
    index_path = os.path.join(indices_dir, index_filename)

    # Save index
    faiss.write_index(index, index_path)

    # Return a relative path for saving in a database
    relative_path = os.path.join('faiss_indices', index_filename)
    return relative_path


def load_faiss_index(index_path):
    """
    Loads FAISS index from disk

    Args:
        index_path (str): Relative path to index

    Returns:
        faiss.Index: Loaded FAISS index
    """
    full_path = os.path.join(settings.MEDIA_ROOT, index_path)

    if not os.path.exists(full_path):
        raise FileNotFoundError(f"FAISS index not found: {full_path}")

    index = faiss.read_index(full_path)

    return index


def add_embeddings_to_book(book):
    """
    Main function for adding embeddings to a book

    Generates embeddings for all book chunks and creates FAISS index

    Args:
        book (UploadedBook): Book object
    """
    try:
        # Get all book chunks
        chunks = book.chunks.all().order_by('chunk_index')
        if not chunks.exists():
            return

        # Extract texts from chunks
        texts = [chunk.content for chunk in chunks]

        # Generate embeddings
        embeddings = generate_embeddings(texts)

        # Create FAISS index
        index = create_faiss_index(embeddings, index_type='IP')  # IP for cosine similarity

        # Save index to disk
        index_path = save_faiss_index(index, book)

        # Update database record
        book.faiss_index_path = index_path
        book.save()

    except Exception:
        # Don't raise error - allow processing to continue
        pass


def semantic_search(query_text, book_id, top_k=5):
    """
    Performs semantic search in a book using FAISS index

    Args:
        query_text (str): Query text
        book_id (int): Book ID
        top_k (int): Number of most relevant chunks to return

    Returns:
        List[dict]: List of most relevant chunks with metadata
    """
    try:
        # Get book from a database
        book = UploadedBook.objects.get(id=book_id)

        # Check for FAISS index presence
        if not book.faiss_index_path:
            return {
                'error': 'Book is still being processed or vectorization failed. Try again later.',
                'chunks': []
            }

        # Load FAISS index
        index = load_faiss_index(book.faiss_index_path)

        # Generate embedding for a query
        query_embedding = generate_embeddings([query_text])

        # Search for nearest vectors
        distances, indices = index.search(query_embedding, k=top_k)

        # Get corresponding chunks from a database
        results = []
        for i, chunk_idx in enumerate(indices[0]):
            try:
                chunk = book.chunks.get(chunk_index=chunk_idx)
                similarity = float(distances[0][i])  # Cosine similarity (IP index)

                results.append({
                    'chunk_index': chunk.chunk_index,
                    'content': chunk.content,
                    'chapter': chunk.chapter,
                    'page': chunk.page,
                    'similarity': similarity,
                    'word_count': chunk.word_count,  # Actually - token count
                })
            except BookChunk.DoesNotExist:
                continue

        return {
            'book': {
                'id': book.id,
                'filename': book.original_filename,
                'status': book.status
            },
            'query': query_text,
            'chunks': results,
            'total_found': len(results)
        }

    except UploadedBook.DoesNotExist:
        return {
            'error': f'Book with ID {book_id} not found',
            'chunks': []
        }
    except Exception as e:
        return {
            'error': f'Search error: {str(e)}',
            'chunks': []
        }


def build_structured_context(chunks):
    """
    Builds structured context from search results, preserving metadata

    Args:
        chunks (list): List of chunks from semantic_search

    Returns:
        str: Formatted context with metadata
    """
    if not chunks:
        return ""

    context_parts = []
    for chunk in chunks:
        # Build fragment text with SOURCE_ID
        context_part = f"""SOURCE_ID: {chunk['chunk_index']}
TEXT:
{chunk['content']}
"""
        context_parts.append(context_part)

    return "\n---\n".join(context_parts)


def build_gpt_prompt(query, structured_context, book_info):
    """
    Builds prompt for GPT-4 with structured context and user question

    Args:
        query (str): User question
        structured_context (str): Structured context with metadata
        book_info (dict): Book information

    Returns:
        str: Ready prompt for GPT-4
    """
    prompt = f"""You are a book analysis assistant. Your task is to answer the user's question based on the provided fragments from the book "{book_info['filename']}".

IMPORTANT:
- Answer ONLY based on the provided fragments
- If the answer is not in the fragments - say so
- ALWAYS add references to fragments in the format [Fragment #N] where N is the SOURCE_ID from the fragment
- For example: if SOURCE_ID: 15, then write "According to [Fragment #15], the main character..."
- Answer in the same language as the question
- Be precise and structured

FRAGMENTS FROM THE BOOK (each has SOURCE_ID and TEXT):
{structured_context}

USER QUESTION:
{query}

ANSWER (must include [Fragment #N] references using SOURCE_ID):"""

    return prompt


def generate_gpt4_answer(query, search_results):
    """
    Generates answer from GPT-4 based on semantic search results

    Args:
        query (str): User question
        search_results (dict): Results from semantic_search

    Returns:
        dict: GPT-4 answer or error
    """
    try:
        # Check if there are search results
        if not search_results.get('chunks'):
            return {
                'success': False,
                'error': 'No relevant fragments found for answer'
            }

        # Build structured context
        structured_context = build_structured_context(search_results['chunks'])

        # Build prompt
        prompt = build_gpt_prompt(query, structured_context, search_results['book'])

        # Call OpenAI API
        client = OpenAI(api_key=settings.OPENAI_API_KEY)

        response = client.chat.completions.create(
            model="gpt-4-turbo-preview",  # or "GPT-4" depending on access
            messages=[
                {"role": "system", "content": "You are an expert book analysis assistant. Answer precisely, structured and in the same language as the question."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=2000
        )

        answer = response.choices[0].message.content

        return {
            'success': True,
            'answer': answer,
            'model': response.model,
            'tokens_used': {
                'prompt': response.usage.prompt_tokens,
                'completion': response.usage.completion_tokens,
                'total': response.usage.total_tokens
            }
        }

    except Exception as e:
        return {
            'success': False,
            'error': f'Error generating answer: {str(e)}'
        }


def delete_book_and_data(book_id):
    """
    Deletes book, all related data, and FAISS index

    Args:
        book_id (int): Book ID for deletion

    Returns:
        dict: Operation result
    """
    try:
        book = UploadedBook.objects.get(id=book_id)

        # Delete FAISS index from disk
        if book.faiss_index_path:
            faiss_path = os.path.join(settings.MEDIA_ROOT, book.faiss_index_path)
            if os.path.exists(faiss_path):
                os.remove(faiss_path)

        # Delete a book file from the disk
        if book.file and os.path.exists(book.file.path):
            os.remove(book.file.path)

        filename = book.original_filename

        # Delete record from a database (chunks and queries will be deleted automatically via CASCADE)
        book.delete()

        return {
            'success': True,
            'message': f"Book '{filename}' successfully deleted"
        }

    except UploadedBook.DoesNotExist:
        return {
            'success': False,
            'error': f'Book with ID {book_id} not found'
        }
    except Exception as e:
        return {
            'success': False,
            'error': f'Deletion error: {str(e)}'
        }
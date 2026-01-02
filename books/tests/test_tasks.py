"""
Unit tests for Celery tasks
"""
import os
import tempfile
from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from unittest.mock import patch, MagicMock, mock_open
import numpy as np

from books.models import UploadedBook, BookChunk
from books.tasks import (
    extract_text_from_file,
    advanced_text_cleaning_pipeline,
    remove_headers_footers,
    detect_chapters,
    split_into_chunks,
    TextExtractionError,
    decode_txt_file
)


class TextExtractionTest(TestCase):
    """Tests for text extraction functions"""

    def test_decode_txt_file_utf8(self):
        """Test decoding UTF-8 text file"""
        content = "Hello World".encode('utf-8')
        result = decode_txt_file(content)
        self.assertEqual(result, "Hello World")

    def test_decode_txt_file_cp1251(self):
        """Test decoding CP1251 (Cyrillic) text file"""
        content = "Привіт Світ".encode('cp1251')
        result = decode_txt_file(content)
        self.assertIn("Привіт", result)

    def test_decode_txt_file_fallback(self):
        """Test fallback encoding on decode error"""
        invalid_bytes = b'\xff\xfe Invalid'
        result = decode_txt_file(invalid_bytes)
        self.assertIsInstance(result, str)

    def test_extract_text_unsupported_format(self):
        """Test extracting from an unsupported file format"""
        with tempfile.NamedTemporaryFile(suffix='.xyz', delete=False) as f:
            temp_path = f.name

        try:
            with self.assertRaises(TextExtractionError):
                extract_text_from_file(temp_path, '.xyz')
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)


class TextCleaningTest(TestCase):
    """Tests for text cleaning functions"""

    def test_normalize_line_breaks(self):
        """Test line break normalization"""
        text = "Line 1\r\nLine 2\rLine 3\nLine 4"
        result = advanced_text_cleaning_pipeline(text)
        self.assertNotIn('\r', result)

    def test_remove_extra_spaces(self):
        """Test extra space removal"""
        text = "Word1    Word2     Word3"
        result = advanced_text_cleaning_pipeline(text)
        self.assertNotIn('  ', result)

    def test_normalize_quotes(self):
        """Test quote normalization"""
        text = "'world' «test»"
        result = advanced_text_cleaning_pipeline(text)
        self.assertIn("'world'", result)

    def test_normalize_dashes(self):
        """Test dash normalization"""
        text = "em-dash — and en-dash –"
        result = advanced_text_cleaning_pipeline(text)
        self.assertIn('-', result)
        self.assertNotIn('—', result)
        self.assertNotIn('–', result)

    def test_remove_multiple_empty_lines(self):
        """Test multiple empty line removal"""
        text = "Line 1\n\n\n\n\nLine 2"
        result = advanced_text_cleaning_pipeline(text)
        self.assertNotIn('\n\n\n', result)

    def test_remove_invisible_characters(self):
        """Test invisible character removal"""
        text = "Hello\x00World\x1f"
        result = advanced_text_cleaning_pipeline(text)
        self.assertNotIn('\x00', result)
        self.assertNotIn('\x1f', result)

    def test_clean_empty_text(self):
        """Test cleaning empty text"""
        result = advanced_text_cleaning_pipeline("")
        self.assertEqual(result, "")

    def test_clean_none_text(self):
        """Test cleaning None text"""
        result = advanced_text_cleaning_pipeline(None)
        self.assertEqual(result, "")


class HeaderFooterRemovalTest(TestCase):
    """Tests for header/footer removal"""

    def test_remove_page_numbers(self):
        """Test page number removal"""
        text = "Content\n- 5 -\nMore content"
        result = remove_headers_footers(text)
        self.assertNotIn('- 5 -', result)

    def test_remove_page_keyword(self):
        """Test 'Page N' removal"""
        text = "Content\nPage 10\nMore content"
        result = remove_headers_footers(text)
        lines = result.split('\n')
        self.assertNotIn('Page 10', lines)

    def test_preserve_content(self):
        """Test that actual content is preserved"""
        text = "Important content\nPage 5\nMore important content"
        result = remove_headers_footers(text)
        self.assertIn("Important content", result)
        self.assertIn("More important content", result)

    def test_remove_headers_footers_empty_text(self):
        """Test header/footer removal with empty text"""
        result = remove_headers_footers("")
        self.assertEqual(result, "")

    def test_remove_headers_footers_none(self):
        """Test header/footer removal with None"""
        result = remove_headers_footers(None)
        self.assertEqual(result, "")


class ChapterDetectionTest(TestCase):
    """Tests for chapter detection"""

    def test_detect_chapter_english(self):
        """Test detecting English chapters"""
        text = "Some intro\nChapter 1. Introduction\nContent"
        chapters = detect_chapters(text)

        self.assertGreater(len(chapters), 0)
        self.assertIn('Chapter', chapters[0]['chapter'])

    def test_detect_chapter_roman_numerals(self):
        """Test detecting chapters with Roman numerals"""
        text = "Intro\nI. First Chapter\nContent"
        chapters = detect_chapters(text)

        if len(chapters) > 0:
            self.assertIn('I.', chapters[0]['chapter'])

    def test_no_chapters(self):
        """Test text without chapters"""
        text = "Just some text without any chapter markers."
        chapters = detect_chapters(text)

        self.assertIsInstance(chapters, list)


class ChunkingTest(TestCase):
    """Tests for text chunking"""

    def setUp(self):
        """Set up a test book"""
        test_file = SimpleUploadedFile("test.txt", b"content", content_type="text/plain")
        self.book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test.txt"
        )

    def test_split_into_chunks_basic(self):
        """Test basic text chunking"""
        text = "This is a test. " * 200
        chunks = split_into_chunks(text, self.book.id)

        self.assertGreater(len(chunks), 0)
        self.assertTrue(all('content' in chunk for chunk in chunks))
        self.assertTrue(all('chunk_index' in chunk for chunk in chunks))

    def test_chunk_indices_sequential(self):
        """Test that chunk indices are sequential"""
        text = "Word " * 1000
        chunks = split_into_chunks(text, self.book.id)

        indices = [chunk['chunk_index'] for chunk in chunks]
        self.assertEqual(indices, list(range(len(chunks))))

    def test_chunk_positions(self):
        """Test that chunk positions are set correctly"""
        text = "Test content. " * 100
        chunks = split_into_chunks(text, self.book.id)

        for i, chunk in enumerate(chunks):
            self.assertIn('position', chunk)
            if i > 0:
                self.assertGreater(chunk['position'], chunks[i-1]['position'])

    def test_chunk_statistics(self):
        """Test that chunk statistics are calculated"""
        text = "Word " * 100
        chunks = split_into_chunks(text, self.book.id)

        for chunk in chunks:
            self.assertIn('token_count', chunk)
            self.assertGreater(chunk['token_count'], 0)

    def test_chunk_with_chapters(self):
        """Test chunking with chapter detection"""
        text = "Chapter 1. Test\n" + ("Content. " * 200)
        chunks = split_into_chunks(text, self.book.id)

        self.assertTrue(any('chapter' in chunk and chunk['chapter'] for chunk in chunks))

    def test_empty_text(self):
        """Test chunking empty text"""
        chunks = split_into_chunks("", self.book.id)
        self.assertEqual(len(chunks), 0)


class EmbeddingsTest(TestCase):
    """Tests for OpenAI embeddings"""

    @patch('books.tasks.OpenAI')
    def test_generate_embeddings(self, mock_openai):
        """Test generating embeddings"""
        from books.tasks import generate_embeddings

        mock_client = MagicMock()
        mock_openai.return_value = mock_client

        mock_embedding = MagicMock()
        mock_embedding.embedding = [0.1] * 1536
        mock_response = MagicMock()
        mock_response.data = [mock_embedding, mock_embedding]

        mock_client.embeddings.create.return_value = mock_response

        result = generate_embeddings(["text1", "text2"])

        self.assertEqual(len(result), 2)
        self.assertEqual(len(result[0]), 1536)

    def test_generate_embeddings_empty_list(self):
        """Test generating embeddings for an empty list"""
        from books.tasks import generate_embeddings

        result = generate_embeddings([])
        self.assertEqual(len(result), 0)


class FAISSTest(TestCase):
    """Tests for FAISS indexing"""

    @patch('books.tasks.faiss')
    def test_create_faiss_index(self, mock_faiss):
        """Test creating FAISS index"""
        from books.tasks import create_faiss_index

        rng = np.random.default_rng(seed=42)
        embeddings = rng.random((10, 1536), dtype='float32')

        mock_index = MagicMock()
        mock_faiss.IndexFlatL2.return_value = mock_index

        result = create_faiss_index(embeddings, index_type='L2')

        mock_faiss.IndexFlatL2.assert_called_once_with(1536)
        mock_index.add.assert_called_once()
        self.assertIsNotNone(result)

    @patch('books.tasks.faiss')
    @patch('os.path.exists', return_value=True)
    def test_load_faiss_index(self, _mock_exists, mock_faiss):
        """Test loading FAISS index"""
        from books.tasks import load_faiss_index

        mock_index = MagicMock()
        mock_faiss.read_index.return_value = mock_index

        result = load_faiss_index("/path/to/index")

        self.assertIsNotNone(result)
        mock_faiss.read_index.assert_called_once()

    @patch('os.path.exists', return_value=False)
    def test_load_faiss_index_no_path(self, _mock_exists):
        """Test loading FAISS index when a file doesn't exist"""
        from books.tasks import load_faiss_index

        with self.assertRaises(FileNotFoundError):
            load_faiss_index("/nonexistent/path")


class SemanticSearchTest(TestCase):
    """Tests for semantic search"""

    def setUp(self):
        """Set up test data"""
        test_file = SimpleUploadedFile("test.txt", b"content", content_type="text/plain")
        self.book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test.txt",
            status='completed',
            faiss_index_path="/path/to/index"
        )

        for i in range(5):
            BookChunk.objects.create(
                book=self.book,
                content=f"Chunk {i} content",
                chunk_index=i,
                position=i * 100
            )

    @patch('books.tasks.load_faiss_index')
    @patch('books.tasks.generate_embeddings')
    def test_semantic_search_success(self, mock_embeddings, mock_load_index):
        """Test a successful semantic search"""
        from books.tasks import semantic_search

        mock_index = MagicMock()
        mock_index.search.return_value = (
            np.array([[0.5, 0.7, 0.9, 1.1, 1.3]]),
            np.array([[0, 1, 2, 3, 4]])
        )
        mock_load_index.return_value = mock_index

        mock_embeddings.return_value = [[0.1] * 1536]

        result = semantic_search("test query", self.book.id, top_k=3)

        self.assertIn('chunks', result)
        self.assertIn('total_found', result)
        self.assertEqual(len(result['chunks']), 5)

    @patch('books.tasks.load_faiss_index')
    def test_semantic_search_no_index(self, mock_load_index):
        """Test semantic search when index not found"""
        from books.tasks import semantic_search

        mock_load_index.return_value = None

        result = semantic_search("test query", self.book.id)

        self.assertIn('error', result)


class GPT4AnswerTest(TestCase):
    """Tests for GPT-4 answer generation"""

    @patch('books.tasks.OpenAI')
    def test_generate_gpt4_answer_error(self, mock_openai):
        """Test GPT-4 answer generation with an error"""
        from books.tasks import generate_gpt4_answer

        mock_client = MagicMock()
        mock_openai.return_value = mock_client
        mock_client.chat.completions.create.side_effect = Exception("API Error")

        search_results = {
            'chunks': [
                {'content': 'Test', 'chapter': 'Ch 1', 'page': 1}
            ]
        }

        result = generate_gpt4_answer("test", search_results)

        self.assertFalse(result['success'])
        self.assertIn('error', result)


class ProcessUploadedBookTest(TestCase):
    """Tests for a process_uploaded_book Celery task"""

    def setUp(self):
        """Set up test data"""
        test_file = SimpleUploadedFile("test.txt", b"Test content", content_type="text/plain")
        self.book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test.txt"
        )

    @patch('books.tasks.add_embeddings_to_book')
    @patch('books.tasks.save_chunks_to_db')
    @patch('books.tasks.split_into_chunks')
    @patch('books.tasks.advanced_text_cleaning_pipeline')
    @patch('books.tasks.remove_headers_footers')
    @patch('books.tasks.decode_txt_file')
    def test_process_uploaded_book_success(self, mock_decode, mock_remove_headers,
                                          mock_clean, mock_split, _mock_save_chunks, _mock_add_embeddings):
        """Test successful book processing"""
        from books.tasks import process_uploaded_book

        mock_decode.return_value = "Raw text content"
        mock_remove_headers.return_value = "Text without headers"
        mock_clean.return_value = "Cleaned text content"
        mock_split.return_value = [{'content': 'chunk1', 'chunk_index': 0, 'position': 0}]

        result = process_uploaded_book(self.book.id)

        self.assertEqual(result['status'], 'success')
        self.assertEqual(result['book_id'], self.book.id)

        # Verify book status updated
        self.book.refresh_from_db()
        self.assertEqual(self.book.status, 'completed')

    def test_process_uploaded_book_not_found(self):
        """Test processing a non-existent book"""
        from books.tasks import process_uploaded_book

        result = process_uploaded_book(99999)

        self.assertEqual(result['status'], 'error')
        self.assertIn('not found', result['message'])

    @patch('books.tasks.decode_txt_file')
    def test_process_uploaded_book_unicode_error(self, mock_decode):
        """Test handling UnicodeDecodeError"""
        from books.tasks import process_uploaded_book

        mock_decode.side_effect = UnicodeDecodeError('utf-8', b'', 0, 1, 'error')

        result = process_uploaded_book(self.book.id)

        self.assertEqual(result['status'], 'error')
        self.book.refresh_from_db()
        self.assertEqual(self.book.status, 'failed')


class FileExtractionTest(TestCase):
    """Tests for file extraction functions"""

    @patch('pypdf.PdfReader')
    def test_extract_text_from_pdf(self, mock_pdf_reader):
        """Test PDF text extraction"""
        from books.tasks import extract_text_from_pdf

        mock_page = MagicMock()
        mock_page.extract_text.return_value = "Page text"

        mock_reader = MagicMock()
        mock_reader.pages = [mock_page, mock_page]
        mock_pdf_reader.return_value = mock_reader

        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
            temp_path = f.name

        try:
            result = extract_text_from_pdf(temp_path)
            self.assertIn("Page text", result)
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    @patch('pypdf.PdfReader')
    def test_extract_text_from_pdf_error(self, mock_pdf_reader):
        """Test PDF extraction error handling"""
        from books.tasks import extract_text_from_pdf

        mock_pdf_reader.side_effect = Exception("PDF error")

        with self.assertRaises(TextExtractionError):
            extract_text_from_pdf("/fake/path.pdf")

    @patch('docx.Document')
    def test_extract_text_from_docx(self, mock_document):
        """Test DOCX text extraction"""
        from books.tasks import extract_text_from_docx

        mock_paragraph = MagicMock()
        mock_paragraph.text = "Paragraph text"

        mock_doc = MagicMock()
        mock_doc.paragraphs = [mock_paragraph]
        mock_document.return_value = mock_doc

        with tempfile.NamedTemporaryFile(suffix='.docx', delete=False) as f:
            temp_path = f.name

        try:
            result = extract_text_from_docx(temp_path)
            self.assertIn("Paragraph text", result)
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    @patch('docx.Document')
    def test_extract_text_from_docx_error(self, mock_document):
        """Test DOCX extraction error handling"""
        from books.tasks import extract_text_from_docx

        mock_document.side_effect = Exception("DOCX error")

        with self.assertRaises(TextExtractionError):
            extract_text_from_docx("/fake/path.docx")

    @patch('ebooklib.epub.read_epub')
    def test_extract_text_from_epub(self, mock_read_epub):
        """Test EPUB text extraction"""
        from books.tasks import extract_text_from_epub

        mock_item = MagicMock()
        mock_item.get_type.return_value = 9  # ITEM_DOCUMENT
        mock_item.get_content.return_value = b"<html><body>EPUB text</body></html>"

        mock_book = MagicMock()
        mock_book.get_items.return_value = [mock_item]
        mock_read_epub.return_value = mock_book

        with tempfile.NamedTemporaryFile(suffix='.epub', delete=False) as f:
            temp_path = f.name

        try:
            result = extract_text_from_epub(temp_path)
            self.assertIsInstance(result, str)
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    @patch('ebooklib.epub.read_epub')
    def test_extract_text_from_epub_error(self, mock_read_epub):
        """Test EPUB extraction error handling"""
        from books.tasks import extract_text_from_epub

        mock_read_epub.side_effect = Exception("EPUB error")

        with self.assertRaises(TextExtractionError):
            extract_text_from_epub("/fake/path.epub")

    @patch('striprtf.striprtf.rtf_to_text')
    @patch('builtins.open', new_callable=mock_open, read_data="{\\rtf1 Test RTF content}")
    def test_extract_text_from_rtf(self, _mock_file, mock_rtf_to_text):
        """Test RTF text extraction"""
        from books.tasks import extract_text_from_rtf

        mock_rtf_to_text.return_value = "Test RTF content"

        result = extract_text_from_rtf("/fake/path.rtf")
        self.assertEqual(result, "Test RTF content")

    @patch('builtins.open', new_callable=mock_open)
    def test_extract_text_from_rtf_error(self, mock_file):
        """Test RTF extraction error handling"""
        from books.tasks import extract_text_from_rtf

        mock_file.side_effect = Exception("RTF error")

        with self.assertRaises(TextExtractionError):
            extract_text_from_rtf("/fake/path.rtf")

    @patch('markdown.markdown')
    @patch('builtins.open', new_callable=mock_open, read_data="# Test Markdown")
    def test_extract_text_from_markdown(self, _mock_file, mock_markdown):
        """Test Markdown text extraction"""
        from books.tasks import extract_text_from_markdown

        mock_markdown.return_value = "<h1>Test Markdown</h1>"

        result = extract_text_from_markdown("/fake/path.md")
        self.assertIsInstance(result, str)

    @patch('builtins.open', new_callable=mock_open)
    def test_extract_text_from_markdown_error(self, mock_file):
        """Test Markdown extraction error handling"""
        from books.tasks import extract_text_from_markdown

        mock_file.side_effect = Exception("Markdown error")

        with self.assertRaises(TextExtractionError):
            extract_text_from_markdown("/fake/path.md")

    @patch('odf.opendocument.load')
    def test_extract_text_from_odt(self, mock_load):
        """Test ODT text extraction"""
        from books.tasks import extract_text_from_odt

        mock_paragraph = MagicMock()

        mock_doc = MagicMock()
        mock_doc.getElementsByType.return_value = [mock_paragraph]
        mock_load.return_value = mock_doc

        with tempfile.NamedTemporaryFile(suffix='.odt', delete=False) as f:
            temp_path = f.name

        try:
            result = extract_text_from_odt(temp_path)
            self.assertIsInstance(result, str)
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    @patch('odf.opendocument.load')
    def test_extract_text_from_odt_error(self, mock_load):
        """Test ODT extraction error handling"""
        from books.tasks import extract_text_from_odt

        mock_load.side_effect = Exception("ODT error")

        with self.assertRaises(TextExtractionError):
            extract_text_from_odt("/fake/path.odt")

    @patch('xml.etree.ElementTree.parse')
    def test_extract_text_from_fb2(self, mock_parse):
        """Test FB2 text extraction"""
        from books.tasks import extract_text_from_fb2

        mock_p = MagicMock()
        mock_p.text = "FB2 text content"

        mock_body = MagicMock()
        mock_body.findall.return_value = [mock_p]

        mock_root = MagicMock()
        mock_root.tag = 'FictionBook'
        mock_root.findall.return_value = [mock_body]

        mock_tree = MagicMock()
        mock_tree.getroot.return_value = mock_root
        mock_parse.return_value = mock_tree

        with tempfile.NamedTemporaryFile(suffix='.fb2', delete=False) as f:
            temp_path = f.name

        try:
            result = extract_text_from_fb2(temp_path)
            self.assertIsInstance(result, str)
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    @patch('xml.etree.ElementTree.parse')
    def test_extract_text_from_fb2_error(self, mock_parse):
        """Test FB2 extraction error handling"""
        from books.tasks import extract_text_from_fb2

        mock_parse.side_effect = Exception("FB2 error")

        with self.assertRaises(TextExtractionError):
            extract_text_from_fb2("/fake/path.fb2")


class HelperFunctionsTest(TestCase):
    """Tests for helper functions"""

    def test_text_cleaning_pipeline(self):
        """Test text_cleaning_pipeline wrapper"""
        from books.tasks import text_cleaning_pipeline

        text = "Test   text"
        result = text_cleaning_pipeline(text)
        self.assertEqual(result, "Test text")

    def test_extract_keywords(self):
        """Test keyword extraction"""
        from books.tasks import extract_keywords

        text = "Python programming language. Python is great for data science and machine learning."
        keywords = extract_keywords(text, limit=3)

        self.assertIsInstance(keywords, list)
        self.assertLessEqual(len(keywords), 3)
        self.assertIn('python', keywords)

    def test_extract_keywords_empty_text(self):
        """Test keyword extraction with empty text"""
        from books.tasks import extract_keywords

        keywords = extract_keywords("", limit=5)
        self.assertEqual(keywords, [])

    def test_find_sentence_boundary(self):
        """Test finding sentence boundary"""
        from books.tasks import find_sentence_boundary
        import tiktoken

        encoding = tiktoken.get_encoding("cl100k_base")
        content = "This is the first sentence. This is the second sentence."
        tokens = encoding.encode(content)

        result_content, result_tokens, _ = find_sentence_boundary(
            content, encoding, tokens, 0, len(tokens)
        )

        self.assertIsInstance(result_content, str)
        self.assertIsInstance(result_tokens, list)

    def test_save_chunks_to_db(self):
        """Test saving chunks to a database"""
        from books.tasks import save_chunks_to_db

        test_file = SimpleUploadedFile("test.txt", b"content", content_type="text/plain")
        book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test.txt"
        )

        chunks_data = [
            {
                'content': 'Chunk 1 content',
                'chunk_index': 0,
                'chapter': 'Chapter 1',
                'page': 1,
                'position': 0,
                'token_count': 10
            },
            {
                'content': 'Chunk 2 content',
                'chunk_index': 1,
                'chapter': 'Chapter 1',
                'page': 1,
                'position': 50,
                'token_count': 12
            }
        ]

        save_chunks_to_db(book, chunks_data)

        self.assertEqual(book.chunks.count(), 2)
        first_chunk = book.chunks.first()
        self.assertEqual(first_chunk.content, 'Chunk 1 content')


class SaveFAISSIndexTest(TestCase):
    """Tests for save_faiss_index function"""

    @patch('books.tasks.faiss.write_index')
    @patch('books.tasks.os.makedirs')
    def test_save_faiss_index(self, _mock_makedirs, mock_write_index):
        """Test saving FAISS index"""
        from books.tasks import save_faiss_index

        test_file = SimpleUploadedFile("test book.txt", b"content", content_type="text/plain")
        book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test book.txt"
        )

        mock_index = MagicMock()

        result = save_faiss_index(mock_index, book)

        self.assertIn('faiss_indices', result)
        self.assertIn('.index', result)
        mock_write_index.assert_called_once()


def test_add_embeddings_to_book_no_chunks():
    """Test adding embeddings when a book has no chunks"""
    from books.tasks import add_embeddings_to_book

    test_file = SimpleUploadedFile("test.txt", b"content", content_type="text/plain")
    book = UploadedBook.objects.create(
        file=test_file,
        original_filename="test.txt"
    )

    # Should not raise error
    add_embeddings_to_book(book)


class AddEmbeddingsToBookTest(TestCase):
    """Tests for add_embeddings_to_book function"""

    @patch('books.tasks.save_faiss_index')
    @patch('books.tasks.create_faiss_index')
    @patch('books.tasks.generate_embeddings')
    def test_add_embeddings_to_book_success(self, mock_gen_emb, mock_create_index, mock_save_index):
        """Test adding embeddings to book"""
        from books.tasks import add_embeddings_to_book

        test_file = SimpleUploadedFile("test.txt", b"content", content_type="text/plain")
        book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test.txt"
        )

        BookChunk.objects.create(
            book=book,
            content="Test chunk",
            chunk_index=0,
            position=0
        )

        rng = np.random.default_rng(seed=42)
        mock_gen_emb.return_value = rng.random((1, 1536), dtype='float32')
        mock_create_index.return_value = MagicMock()
        mock_save_index.return_value = 'faiss_indices/test.index'

        add_embeddings_to_book(book)

        book.refresh_from_db()
        self.assertEqual(book.faiss_index_path, 'faiss_indices/test.index')

    @patch('books.tasks.generate_embeddings')
    def test_add_embeddings_to_book_error(self, mock_gen_emb):
        """Test add_embeddings_to_book error handling"""
        from books.tasks import add_embeddings_to_book

        test_file = SimpleUploadedFile("test.txt", b"content", content_type="text/plain")
        book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test.txt"
        )

        BookChunk.objects.create(
            book=book,
            content="Test chunk",
            chunk_index=0,
            position=0
        )

        mock_gen_emb.side_effect = Exception("Embeddings error")

        # Should not raise error (errors are suppressed)
        add_embeddings_to_book(book)


class DeleteBookDataTest(TestCase):
    """Tests for the delete_book_and_data function"""

    @patch('books.tasks.os.path.exists')
    @patch('books.tasks.os.remove')
    def test_delete_book_and_data_success(self, _mock_remove, mock_exists):
        """Test successful book deletion"""
        from books.tasks import delete_book_and_data

        test_file = SimpleUploadedFile("test.txt", b"content", content_type="text/plain")
        book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test.txt",
            faiss_index_path="faiss_indices/test.index"
        )

        book_id = book.id
        mock_exists.return_value = True

        result = delete_book_and_data(book_id)

        self.assertTrue(result['success'])
        self.assertIn('successfully deleted', result['message'])
        self.assertFalse(UploadedBook.objects.filter(id=book_id).exists())

    def test_delete_book_and_data_not_found(self):
        """Test deleting non-existent book"""
        from books.tasks import delete_book_and_data

        result = delete_book_and_data(99999)

        self.assertFalse(result['success'])
        self.assertIn('not found', result['error'])


class ContextBuildingTest(TestCase):
    """Tests for context building functions"""

    def test_build_structured_context(self):
        """Test it building structured context"""
        from books.tasks import build_structured_context

        chunks = [
            {'chunk_index': 0, 'content': 'First chunk'},
            {'chunk_index': 1, 'content': 'Second chunk'}
        ]

        result = build_structured_context(chunks)

        self.assertIn('SOURCE_ID: 0', result)
        self.assertIn('First chunk', result)
        self.assertIn('SOURCE_ID: 1', result)

    def test_build_structured_context_empty(self):
        """Test building context with empty chunks"""
        from books.tasks import build_structured_context

        result = build_structured_context([])
        self.assertEqual(result, "")

    def test_build_gpt_prompt(self):
        """Test building GPT prompt"""
        from books.tasks import build_gpt_prompt

        query = "What is the main idea?"
        context = "SOURCE_ID: 0\nTEXT:\nTest content"
        book_info = {'filename': 'test.txt'}

        result = build_gpt_prompt(query, context, book_info)

        self.assertIn(query, result)
        self.assertIn(context, result)
        self.assertIn('test.txt', result)
        self.assertIn('Fragment', result)


class GenerateEmbeddingsEdgeCasesTest(TestCase):
    """Tests for generate_embeddings edge cases"""

    @patch('books.tasks.OpenAI')
    def test_generate_embeddings_no_api_key(self, _mock_openai):
        """Test generate_embeddings without an API key"""
        from books.tasks import generate_embeddings

        with patch.dict(os.environ, {'OPENAI_API_KEY': 'your_openai_api_key_here'}):
            with self.assertRaises(ValueError):
                generate_embeddings(["test"])

    @patch('books.tasks.OpenAI')
    def test_generate_embeddings_large_batch(self, mock_openai):
        """Test generate_embeddings with a large batch"""
        from books.tasks import generate_embeddings

        mock_client = MagicMock()
        mock_openai.return_value = mock_client

        mock_embedding = MagicMock()
        mock_embedding.embedding = [0.1] * 1536
        mock_response = MagicMock()
        mock_response.data = [mock_embedding] * 100

        mock_client.embeddings.create.return_value = mock_response

        # Create 150 texts to test batching
        texts = ["text"] * 150

        with patch.dict(os.environ, {'OPENAI_API_KEY': 'test_key'}):
            generate_embeddings(texts)

            # Should call API twice (batch_size=100)
            self.assertEqual(mock_client.embeddings.create.call_count, 2)


class CreateFAISSIndexEdgeCasesTest(TestCase):
    """Tests for create_faiss_index edge cases"""

    @patch('books.tasks.faiss')
    def test_create_faiss_index_ip_type(self, mock_faiss):
        """Test creating FAISS index with IP (cosine similarity)"""
        from books.tasks import create_faiss_index

        rng = np.random.default_rng(seed=42)
        embeddings = rng.random((10, 1536), dtype='float32')

        mock_index = MagicMock()
        mock_faiss.IndexFlatIP.return_value = mock_index

        result = create_faiss_index(embeddings, index_type='IP')

        mock_faiss.normalize_L2.assert_called_once()
        mock_faiss.IndexFlatIP.assert_called_once_with(1536)
        self.assertIsNotNone(result)

    @patch('books.tasks.faiss')
    def test_create_faiss_index_invalid_type(self, _mock_faiss):
        """Test creating FAISS index with an invalid type"""
        from books.tasks import create_faiss_index

        rng = np.random.default_rng(seed=42)
        embeddings = rng.random((10, 1536), dtype='float32')

        with self.assertRaises(ValueError):
            create_faiss_index(embeddings, index_type='INVALID')


class SemanticSearchEdgeCasesTest(TestCase):
    """Tests for semantic_search edge cases"""

    def test_semantic_search_book_not_found(self):
        """Test semantic search with a non-existent book"""
        from books.tasks import semantic_search

        result = semantic_search("test query", 99999)

        self.assertIn('error', result)
        self.assertIn('not found', result['error'])

    def test_semantic_search_no_faiss_index(self):
        """Test semantic search when a book has no FAISS index"""
        from books.tasks import semantic_search

        test_file = SimpleUploadedFile("test.txt", b"content", content_type="text/plain")
        book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test.txt",
            status='completed'
        )

        result = semantic_search("test query", book.id)

        self.assertIn('error', result)


class GenerateGPT4AnswerEdgeCasesTest(TestCase):
    """Tests for generate_gpt4_answer edge cases"""

    def test_generate_gpt4_answer_no_chunks(self):
        """Test GPT-4 answer generation with no chunks"""
        from books.tasks import generate_gpt4_answer

        search_results = {'chunks': []}

        result = generate_gpt4_answer("test query", search_results)

        self.assertFalse(result['success'])
        self.assertIn('No relevant fragments', result['error'])

    @patch('books.tasks.OpenAI')
    def test_generate_gpt4_answer_success(self, mock_openai):
        """Test successful GPT-4 answer generation"""
        from books.tasks import generate_gpt4_answer

        mock_client = MagicMock()
        mock_openai.return_value = mock_client

        mock_choice = MagicMock()
        mock_choice.message.content = "Test answer"

        mock_usage = MagicMock()
        mock_usage.prompt_tokens = 100
        mock_usage.completion_tokens = 50
        mock_usage.total_tokens = 150

        mock_response = MagicMock()
        mock_response.choices = [mock_choice]
        mock_response.model = "gpt-4-turbo-preview"
        mock_response.usage = mock_usage

        mock_client.chat.completions.create.return_value = mock_response

        search_results = {
            'chunks': [{'chunk_index': 0, 'content': 'Test content', 'chapter': 'Ch1', 'page': 1}],
            'book': {'id': 1, 'filename': 'test.txt'}
        }

        with patch.dict(os.environ, {'OPENAI_API_KEY': 'test_key'}):
            result = generate_gpt4_answer("test query", search_results)

            self.assertTrue(result['success'])
            self.assertEqual(result['answer'], "Test answer")
"""
Unit tests for books app models
"""
from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from books.models import UploadedBook, BookChunk, BookQuery


class UploadedBookModelTest(TestCase):
    """Tests for UploadedBook model"""

    def setUp(self):
        """Set up test data"""
        self.test_file = SimpleUploadedFile(
            "test_book.txt",
            b"This is a test book content.",
            content_type="text/plain"
        )

    def test_create_book(self):
        """Test creating a book instance"""
        book = UploadedBook.objects.create(
            file=self.test_file,
            original_filename="test_book.txt",
            file_size=100,
            status='pending'
        )

        self.assertEqual(book.original_filename, "test_book.txt")
        self.assertEqual(book.file_size, 100)
        self.assertEqual(book.status, 'pending')
        self.assertIsNotNone(book.uploaded_at)

    def test_book_default_values(self):
        """Test default values for book fields"""
        book = UploadedBook.objects.create(
            file=self.test_file,
            original_filename="test.txt"
        )

        self.assertEqual(book.status, 'pending')
        self.assertEqual(book.file_size, 0)
        self.assertEqual(book.word_count, 0)
        self.assertEqual(book.char_count, 0)
        self.assertEqual(book.line_count, 0)
        self.assertEqual(book.raw_text, '')
        self.assertEqual(book.cleaned_text, '')

    def test_book_status_choices(self):
        """Test that all status choices work"""
        statuses = ['pending', 'processing', 'completed', 'failed']

        for status in statuses:
            book = UploadedBook.objects.create(
                file=self.test_file,
                original_filename=f"test_{status}.txt",
                status=status
            )
            self.assertEqual(book.status, status)

    def test_book_str_representation(self):
        """Test string representation of a book"""
        book = UploadedBook.objects.create(
            file=self.test_file,
            original_filename="my_book.txt",
            status='completed'
        )

        expected = "my_book.txt - Completed"
        self.assertEqual(str(book), expected)

    def test_book_ordering(self):
        """Test that books are ordered by upload date (newest first)"""
        book1 = UploadedBook.objects.create(
            file=self.test_file,
            original_filename="book1.txt"
        )

        book2 = UploadedBook.objects.create(
            file=self.test_file,
            original_filename="book2.txt"
        )

        books = UploadedBook.objects.all()
        self.assertEqual(books[0], book2)
        self.assertEqual(books[1], book1)

    def test_book_statistics_update(self):
        """Test updating book statistics"""
        book = UploadedBook.objects.create(
            file=self.test_file,
            original_filename="test.txt"
        )

        book.word_count = 1000
        book.char_count = 5000
        book.line_count = 50
        book.save()

        updated_book = UploadedBook.objects.get(pk=book.pk)
        self.assertEqual(updated_book.word_count, 1000)
        self.assertEqual(updated_book.char_count, 5000)
        self.assertEqual(updated_book.line_count, 50)

    def test_book_faiss_index_path(self):
        """Test FAISS index path field"""
        book = UploadedBook.objects.create(
            file=self.test_file,
            original_filename="test.txt",
            faiss_index_path="/media/faiss_indices/test_book.index"
        )

        self.assertEqual(
            book.faiss_index_path,
            "/media/faiss_indices/test_book.index"
        )


class BookChunkModelTest(TestCase):
    """Tests for BookChunk model"""

    def setUp(self):
        """Set up test data"""
        test_file = SimpleUploadedFile(
            "test_book.txt",
            b"Test content",
            content_type="text/plain"
        )

        self.book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test_book.txt"
        )

    def test_create_chunk(self):
        """Test creating a chunk instance"""
        chunk = BookChunk.objects.create(
            book=self.book,
            content="This is a test chunk.",
            chunk_index=0,
            position=0
        )

        self.assertEqual(chunk.book, self.book)
        self.assertEqual(chunk.content, "This is a test chunk.")
        self.assertEqual(chunk.chunk_index, 0)
        self.assertIsNotNone(chunk.created_at)

    def test_chunk_auto_statistics(self):
        """Test that word_count and char_count are calculated automatically"""
        chunk = BookChunk.objects.create(
            book=self.book,
            content="This is a test chunk with seven words.",
            chunk_index=0,
            position=0
        )

        self.assertEqual(chunk.word_count, 8)
        self.assertEqual(chunk.char_count, 38)

    def test_chunk_optional_fields(self):
        """Test optional fields (chapter, page)"""
        chunk = BookChunk.objects.create(
            book=self.book,
            content="Test content",
            chunk_index=0,
            position=0,
            chapter="Chapter 1. Introduction",
            page=5
        )

        self.assertEqual(chunk.chapter, "Chapter 1. Introduction")
        self.assertEqual(chunk.page, 5)

    def test_chunk_ordering(self):
        """Test that chunks are ordered by book and chunk_index"""
        chunk2 = BookChunk.objects.create(
            book=self.book,
            content="Second chunk",
            chunk_index=2,
            position=100
        )

        chunk1 = BookChunk.objects.create(
            book=self.book,
            content="First chunk",
            chunk_index=1,
            position=50
        )

        chunks = BookChunk.objects.all()
        self.assertEqual(chunks[0], chunk1)
        self.assertEqual(chunks[1], chunk2)

    def test_chunk_str_representation(self):
        """Test string representation of chunk"""
        chunk = BookChunk.objects.create(
            book=self.book,
            content="Test chunk",
            chunk_index=5,
            position=0
        )

        expected = f"{self.book.original_filename} - Chunk 5"
        self.assertEqual(str(chunk), expected)

    def test_chunk_update_statistics(self):
        """Test that statistics update when content changes"""
        chunk = BookChunk.objects.create(
            book=self.book,
            content="Initial content",
            chunk_index=0,
            position=0
        )

        initial_word_count = chunk.word_count
        initial_char_count = chunk.char_count

        chunk.content = "Updated content with more words here"
        chunk.save()

        self.assertGreater(chunk.word_count, initial_word_count)
        self.assertGreater(chunk.char_count, initial_char_count)

    def test_book_chunks_relationship(self):
        """Test reverse relationship from book to chunks"""
        BookChunk.objects.create(
            book=self.book,
            content="Chunk 1",
            chunk_index=0,
            position=0
        )

        BookChunk.objects.create(
            book=self.book,
            content="Chunk 2",
            chunk_index=1,
            position=50
        )

        self.assertEqual(self.book.chunks.count(), 2)


class BookQueryModelTest(TestCase):
    """Tests for BookQuery model"""

    def setUp(self):
        """Set up test data"""
        test_file = SimpleUploadedFile(
            "test_book.txt",
            b"Test content",
            content_type="text/plain"
        )

        self.book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test_book.txt"
        )

    def test_create_query(self):
        """Test creating a query instance"""
        query = BookQuery.objects.create(
            book=self.book,
            query_text="What is the main idea?",
            response_text="The main idea is..."
        )

        self.assertEqual(query.book, self.book)
        self.assertEqual(query.query_text, "What is the main idea?")
        self.assertEqual(query.response_text, "The main idea is...")
        self.assertIsNotNone(query.created_at)

    def test_query_without_response(self):
        """Test creating a query without response"""
        query = BookQuery.objects.create(
            book=self.book,
            query_text="Test question?"
        )

        self.assertEqual(query.response_text, '')

    def test_query_ordering(self):
        """Test that queries are ordered by creation date (newest first)"""
        query1 = BookQuery.objects.create(
            book=self.book,
            query_text="First query"
        )

        query2 = BookQuery.objects.create(
            book=self.book,
            query_text="Second query"
        )

        queries = BookQuery.objects.all()
        self.assertEqual(queries[0], query2)
        self.assertEqual(queries[1], query1)

    def test_query_str_representation(self):
        """Test string representation of a query"""
        query = BookQuery.objects.create(
            book=self.book,
            query_text="What is the meaning of life and universe and everything?"
        )

        expected = f"{self.book.original_filename}: What is the meaning of life and universe and every"
        self.assertEqual(str(query), expected)

    def test_book_queries_relationship(self):
        """Test reverse relationship from book to queries"""
        BookQuery.objects.create(
            book=self.book,
            query_text="Query 1"
        )

        BookQuery.objects.create(
            book=self.book,
            query_text="Query 2"
        )

        self.assertEqual(self.book.queries.count(), 2)

    def test_cascade_delete(self):
        """Test that queries are deleted when a book is deleted"""
        BookQuery.objects.create(
            book=self.book,
            query_text="Test query"
        )

        self.assertEqual(BookQuery.objects.count(), 1)

        self.book.delete()

        self.assertEqual(BookQuery.objects.count(), 0)
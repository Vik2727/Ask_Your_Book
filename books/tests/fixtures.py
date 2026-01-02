"""
Test fixtures and utilities for reuse across tests
"""
from django.core.files.uploadedfile import SimpleUploadedFile
from books.models import UploadedBook, BookChunk, BookQuery
import numpy as np


class TestDataFactory:
    """Factory for creating test data"""

    @staticmethod
    def create_test_file(filename="test.txt", content=b"Test content", content_type="text/plain"):
        """Create a test file"""
        return SimpleUploadedFile(filename, content, content_type=content_type)

    @staticmethod
    def create_book(filename="test.txt", status='pending', **kwargs):
        """Create a test book"""
        defaults = {
            'file': TestDataFactory.create_test_file(filename),
            'original_filename': filename,
            'file_size': 100,
            'status': status
        }
        defaults.update(kwargs)
        return UploadedBook.objects.create(**defaults)

    @staticmethod
    def create_book_with_chunks(filename="test.txt", num_chunks=5):
        """Create a book with multiple chunks"""
        book = TestDataFactory.create_book(filename, status='completed')

        chunks = []
        for i in range(num_chunks):
            chunk = BookChunk.objects.create(
                book=book,
                content=f"This is chunk {i} with some test content.",
                chunk_index=i,
                position=i * 100,
                chapter=f"Chapter {i // 2 + 1}",
                page=i + 1
            )
            chunks.append(chunk)

        return book, chunks

    @staticmethod
    def create_query(book, query_text="What is this about?", response_text="This is about..."):
        """Create a test query"""
        return BookQuery.objects.create(
            book=book,
            query_text=query_text,
            response_text=response_text
        )

    @staticmethod
    def create_embedding(dimension=1536):
        """Create a random embedding vector"""
        rng = np.random.default_rng(seed=42)
        embeddings = rng.random(dimension, dtype='float32')

        return embeddings

    @staticmethod
    def create_embeddings(count=10, dimension=1536):
        """Create multiple random embedding vectors"""
        rng = np.random.default_rng(seed=42)
        embeddings = rng.random((count, dimension), dtype='float32')

        return embeddings


class TestTextSamples:
    """Sample texts for testing"""

    SIMPLE_TEXT = "This is a simple text for testing."

    LONG_TEXT = """
    This is a longer text that can be used for testing chunking and processing.
    It contains multiple sentences. Some are short. Others are longer and more detailed.

    It also has multiple paragraphs to test paragraph detection and processing.
    This helps us verify that the text processing pipeline works correctly.

    Chapter 1. Introduction

    This is the first chapter of our test document. It contains important information
    about how the system works and what it can do.

    Chapter 2. Main Content

    This chapter contains the main content of the document. It goes into detail about
    various features and capabilities.
    """ * 10

    TEXT_WITH_CHAPTERS = """
    Introduction

    Some introductory text before the chapters.

    Chapter 1. Getting Started

    This is the first chapter with detailed information about getting started.
    It explains the basics and fundamental concepts.

    Chapter 2. Advanced Topics

    This chapter covers more advanced topics and techniques.
    It builds upon the foundation from Chapter 1.

    I. Appendix A

    Additional reference material in the appendix.

    II. Appendix B

    More supplementary information.
    """

    TEXT_WITH_HEADERS = """
    Content here
    - 5 -
    More content
    Page 10
    Even more content
    [12]
    Final content
    """

    TEXT_NEEDS_CLEANING = """
    This    text     has    extra    spaces.
    It also has\r\nold line\rbreaks.
    "Curly quotes" and 'apostrophes' need normalization.
    Em—dash and en–dash too.



    Multiple empty lines above.
    """

    MULTILINGUAL_TEXT = """
    English text here.
    Український текст тут.
    Русский текст здесь.
    Mixed text with different languages.
    """


class MockOpenAIResponse:
    """Mock OpenAI API responses"""

    @staticmethod
    def embedding_response(texts, dimension=1536):
        """Create a mock embedding response"""
        class MockEmbedding:
            def __init__(self, embedding):
                self.embedding = embedding

        class MockResponse:
            def __init__(self, data):
                self.data = data

        embeddings = [MockEmbedding([0.1] * dimension) for _ in texts]
        return MockResponse(embeddings)

    @staticmethod
    def chat_completion_response(content="This is a test answer", model="gpt-4-turbo-preview", tokens=150):
        """Create a mock chat completion response"""
        class MockMessage:
            def __init__(self, content):
                self.content = content

        class MockChoice:
            def __init__(self, message):
                self.message = message

        class MockUsage:
            def __init__(self, total_tokens):
                self.total_tokens = total_tokens

        class MockResponse:
            def __init__(self, choices, model, usage):
                self.choices = choices
                self.model = model
                self.usage = usage

        message = MockMessage(content)
        choice = MockChoice(message)
        usage = MockUsage(tokens)

        return MockResponse([choice], model, usage)


class MockFAISSIndex:
    """Mock FAISS index for testing"""

    def __init__(self, dimension=1536):
        self.dimension = dimension
        self.vectors = []

    def add(self, vectors):
        """Mock add method"""
        self.vectors.append(vectors)

    def search(self, query, k):
        """Mock search method"""
        rng = np.random.default_rng(seed=42)
        distances = rng.random((1, k), dtype='float32')
        indices = np.array([list(range(k))])
        return distances, indices

    def ntotal(self):
        """Mock ntotal method"""
        return sum(len(v) for v in self.vectors)


def create_test_pdf_content():
    """Create minimal PDF content for testing"""
    return b"""%PDF-1.4
1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj
2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj
3 0 obj << /Type /Page /Parent 2 0 R /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> /MediaBox [0 0 612 792] /Contents 4 0 R >> endobj
4 0 obj << /Length 44 >> stream
BT /F1 12 Tf 100 700 Td (Test PDF Content) Tj ET
endstream endobj
xref
0 5
0000000000 65535 f
0000000009 00000 n
0000000058 00000 n
0000000115 00000 n
0000000317 00000 n
trailer << /Size 5 /Root 1 0 R >>
startxref
409
%%EOF"""


def create_test_docx_content():
    """Create minimal DOCX-like content for testing"""
    return b"PK\x03\x04" + b"Test DOCX content" + b"\x00" * 100
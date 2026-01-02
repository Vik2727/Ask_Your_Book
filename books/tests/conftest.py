"""
Pytest configuration and shared fixtures
"""
import pytest
from django.test import Client
from books.tests.fixtures import TestDataFactory, MockOpenAIResponse, MockFAISSIndex


@pytest.fixture
def client():
    """Django test client"""
    return Client()


@pytest.fixture
def test_file():
    """Create a test file"""
    return TestDataFactory.create_test_file()


@pytest.fixture
def test_book():
    """Create a test book"""
    return TestDataFactory.create_book()


@pytest.fixture
def test_book_with_chunks():
    """Create a test book with chunks"""
    book, _ = TestDataFactory.create_book_with_chunks()
    return book


@pytest.fixture
def completed_book():
    """Create a completed book with an FAISS index"""
    return TestDataFactory.create_book(
        status='completed',
        faiss_index_path='/media/faiss_indices/test.index'
    )


@pytest.fixture
def mock_openai_embeddings():
    """Mock OpenAI embeddings response"""
    def _create_response(texts):
        return MockOpenAIResponse.embedding_response(texts)
    return _create_response


@pytest.fixture
def mock_openai_chat():
    """Mock OpenAI chat completion response"""
    def _create_response(content="Test answer", model="gpt-4-turbo-preview", tokens=150):
        return MockOpenAIResponse.chat_completion_response(content, model, tokens)
    return _create_response


@pytest.fixture
def mock_faiss_index():
    """Mock FAISS index"""
    return MockFAISSIndex()


@pytest.fixture(autouse=True)
def enable_db_access_for_all_tests():
    """Enable database access for all tests automatically"""
    pass


@pytest.fixture
def celery_config():
    """Celery configuration for testing"""
    return {
        'broker_url': 'memory://',
        'result_backend': 'cache+memory://',
        'task_always_eager': True,
        'task_eager_propagates': True,
    }
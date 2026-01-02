"""
Unit tests for views
"""
import json
from django.test import TestCase, Client
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from unittest.mock import patch
from books.models import UploadedBook, BookChunk


class IndexViewTest(TestCase):
    """Tests for index view"""

    def setUp(self):
        """Set up a test client"""
        self.client = Client()
        self.url = reverse('index')

    def test_index_get(self):
        """Test GET request to the index page"""
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'index.html')
        self.assertIn('form', response.context)
        self.assertIn('all_books', response.context)

    def test_index_displays_books(self):
        """Test that index displays all uploaded books"""
        test_file = SimpleUploadedFile("book1.txt", b"content", content_type="text/plain")
        UploadedBook.objects.create(
            file=test_file,
            original_filename="book1.txt",
            status='completed'
        )

        test_file2 = SimpleUploadedFile("book2.txt", b"content", content_type="text/plain")
        UploadedBook.objects.create(
            file=test_file2,
            original_filename="book2.txt",
            status='pending'
        )

        response = self.client.get(self.url)

        self.assertEqual(len(response.context['all_books']), 2)

    @patch('ask_your_book.views.process_uploaded_book')
    def test_file_upload_success(self, mock_process):
        """Test successful file upload"""
        test_file = SimpleUploadedFile(
            "test.txt",
            b"This is test content.",
            content_type="text/plain"
        )

        response = self.client.post(self.url, {
            'txt_file': test_file
        })

        self.assertEqual(response.status_code, 200)
        self.assertTrue(UploadedBook.objects.filter(original_filename='test.txt').exists())
        mock_process.delay.assert_called_once()

    def test_file_upload_invalid_form(self):
        """Test file upload with invalid form"""
        response = self.client.post(self.url, {})

        self.assertEqual(response.status_code, 200)
        self.assertIn('error', response.context)

    @patch('ask_your_book.views.semantic_search')
    @patch('ask_your_book.views.generate_gpt4_answer')
    def test_search_query_success(self, mock_gpt4, mock_search):
        """Test a successful search query"""
        test_file = SimpleUploadedFile("test.txt", b"content", content_type="text/plain")
        book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test.txt",
            status='completed',
            faiss_index_path='/path/to/index'
        )

        session = self.client.session
        session['current_book_id'] = book.id
        session.save()

        mock_search.return_value = {
            'chunks': [{'content': 'test', 'chapter': 'Ch 1', 'page': 1}],
            'total_found': 1
        }

        mock_gpt4.return_value = {
            'success': True,
            'answer': 'Test answer',
            'model': 'gpt-4',
            'tokens_used': 100
        }

        response = self.client.post(self.url, {
            'message': 'What is this about?'
        })

        self.assertEqual(response.status_code, 200)
        self.assertIn('gpt_answer', response.context)
        self.assertEqual(response.context['gpt_answer'], 'Test answer')

    def test_search_query_no_message(self):
        """Test search with an empty message"""
        test_file = SimpleUploadedFile("test.txt", b"content", content_type="text/plain")
        book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test.txt",
            status='completed'
        )

        session = self.client.session
        session['current_book_id'] = book.id
        session.save()

        response = self.client.post(self.url, {
            'message': ''
        })

        self.assertEqual(response.status_code, 200)
        self.assertIn('error', response.context)

    def test_search_query_processing_book(self):
        """Test search on a book that's still processing"""
        test_file = SimpleUploadedFile("test.txt", b"content", content_type="text/plain")
        book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test.txt",
            status='processing'
        )

        session = self.client.session
        session['current_book_id'] = book.id
        session.save()

        response = self.client.post(self.url, {
            'message': 'test query'
        })

        self.assertEqual(response.status_code, 200)
        self.assertIn('error', response.context)
        self.assertIn('still being processed', response.context['error'])


class SelectBookViewTest(TestCase):
    """Tests for select_book view"""

    def setUp(self):
        """Set up test data"""
        self.client = Client()
        test_file = SimpleUploadedFile("test.txt", b"content", content_type="text/plain")
        self.book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test.txt"
        )
        self.url = reverse('select_book', kwargs={'book_id': self.book.id})

    def test_select_book_success(self):
        """Test successful book selection"""
        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 200)
        data = json.loads(response.content)

        self.assertTrue(data['success'])
        self.assertEqual(data['book']['id'], self.book.id)
        self.assertEqual(self.client.session['current_book_id'], self.book.id)

    def test_select_book_not_found(self):
        """Test selecting a non-existent book"""
        url = reverse('select_book', kwargs={'book_id': 9999})
        response = self.client.post(url)

        self.assertEqual(response.status_code, 404)
        data = json.loads(response.content)

        self.assertFalse(data['success'])
        self.assertIn('error', data)

    def test_select_book_get_method(self):
        """Test GET request (should return 405)"""
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 405)
        data = json.loads(response.content)

        self.assertIn('error', data)


class DeleteBookViewTest(TestCase):
    """Tests for delete_book view"""

    def setUp(self):
        """Set up test data"""
        self.client = Client()
        test_file = SimpleUploadedFile("test.txt", b"content", content_type="text/plain")
        self.book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test.txt"
        )
        self.url = reverse('delete_book', kwargs={'book_id': self.book.id})

    @patch('ask_your_book.views.delete_book_and_data')
    def test_delete_book_success(self, mock_delete):
        """Test successful book deletion"""
        mock_delete.return_value = {
            'success': True,
            'message': 'Book deleted successfully'
        }

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 200)
        data = json.loads(response.content)

        self.assertTrue(data['success'])
        mock_delete.assert_called_once_with(self.book.id)

    @patch('ask_your_book.views.delete_book_and_data')
    def test_delete_active_book_clears_session(self, mock_delete):
        """Test that deleting an active book clears a session"""
        session = self.client.session
        session['current_book_id'] = self.book.id
        session.save()

        mock_delete.return_value = {
            'success': True,
            'message': 'Deleted'
        }

        self.client.post(self.url)

        self.assertNotIn('current_book_id', self.client.session)

    def test_delete_book_get_method(self):
        """Test GET request (should return 405)"""
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 405)


class ClearDataViewTest(TestCase):
    """Tests for clear_data view"""

    def setUp(self):
        """Set up test data"""
        self.client = Client()
        self.url = reverse('clear_data')

    @patch('ask_your_book.views.delete_book_and_data')
    def test_clear_all_books(self, mock_delete):
        """Test clearing all books"""
        test_file = SimpleUploadedFile("test.txt", b"content", content_type="text/plain")
        UploadedBook.objects.create(
            file=test_file,
            original_filename="book1.txt"
        )
        UploadedBook.objects.create(
            file=test_file,
            original_filename="book2.txt"
        )

        mock_delete.return_value = {'success': True}

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 200)
        data = json.loads(response.content)

        self.assertTrue(data['success'])
        self.assertEqual(mock_delete.call_count, 2)

    def test_clear_data_clears_session(self):
        """Test that clearing data clears session"""
        session = self.client.session
        session['current_book_id'] = 1
        session.save()

        self.client.post(self.url)

        self.assertNotIn('current_book_id', self.client.session)

    def test_clear_data_get_method(self):
        """Test GET request (should return 405)"""
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 405)


class CheckBookStatusViewTest(TestCase):
    """Tests for check_book_status view"""

    def setUp(self):
        """Set up test data"""
        self.client = Client()
        self.url = reverse('check_book_status')
        test_file = SimpleUploadedFile("test.txt", b"content", content_type="text/plain")
        self.book = UploadedBook.objects.create(
            file=test_file,
            original_filename="test.txt",
            status='completed',
            faiss_index_path='/path/to/index'
        )

        BookChunk.objects.create(
            book=self.book,
            content="Test chunk",
            chunk_index=0,
            position=0
        )

    def test_check_status_success(self):
        """Test checking book status"""
        response = self.client.get(self.url, {'book_id': self.book.id})

        self.assertEqual(response.status_code, 200)
        data = json.loads(response.content)

        self.assertEqual(data['status'], 'completed')
        self.assertEqual(data['filename'], 'test.txt')
        self.assertEqual(data['chunks_count'], 1)
        self.assertTrue(data['has_faiss'])

    def test_check_status_no_book_id(self):
        """Test checking status without book_id"""
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 400)
        data = json.loads(response.content)

        self.assertIn('error', data)

    def test_check_status_book_not_found(self):
        """Test checking status for a non-existent book"""
        response = self.client.get(self.url, {'book_id': 9999})

        self.assertEqual(response.status_code, 404)
        data = json.loads(response.content)

        self.assertIn('error', data)

    def test_check_status_failed_book(self):
        """Test checking status of a failed book"""
        test_file = SimpleUploadedFile("failed.txt", b"content", content_type="text/plain")
        failed_book = UploadedBook.objects.create(
            file=test_file,
            original_filename="failed.txt",
            status='failed',
            error_message='Processing error'
        )

        response = self.client.get(self.url, {'book_id': failed_book.id})

        self.assertEqual(response.status_code, 200)
        data = json.loads(response.content)

        self.assertEqual(data['status'], 'failed')
        self.assertEqual(data['error_message'], 'Processing error')
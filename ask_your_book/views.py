import json
from django.shortcuts import render
from django.http import JsonResponse
from .forms import FileUploadForm
from books.models import UploadedBook, BookQuery
from books.tasks import (
    process_uploaded_book,
    semantic_search,
    delete_book_and_data,
    generate_gpt4_answer
)

# Constants
METHOD_NOT_ALLOWED_ERROR = 'Method not allowed'


def _prepare_books_list():
    """
    Prepares a list of all books with metadata

    Returns:
        list: List of book dictionaries
    """
    all_books = UploadedBook.objects.all().order_by('-uploaded_at')
    return [{
        'id': book.id,
        'filename': book.original_filename,
        'status': book.status,
        'file_size': book.file_size,
        'chunks_count': book.chunks.count(),
        'has_faiss': bool(book.faiss_index_path),
        'uploaded_at': book.uploaded_at,
        'error_message': book.error_message
    } for book in all_books]


def _get_current_book_context(request):
    """
    Gets the current book from the session and prepares context

    Args:
        request: HTTP request object

    Returns:
        dict or None: Current book context or None if not found
    """
    current_book_id = request.session.get('current_book_id')
    if not current_book_id:
        return None

    try:
        current_book = UploadedBook.objects.get(id=current_book_id)
        return {
            'id': current_book.id,
            'filename': current_book.original_filename,
            'status': current_book.status,
            'file_size': current_book.file_size,
            'chunks_count': current_book.chunks.count(),
            'has_faiss': bool(current_book.faiss_index_path)
        }
    except UploadedBook.DoesNotExist:
        # Book was deleted, clear session
        request.session.pop('current_book_id', None)
        return None


def _handle_file_upload(request, form):
    """
    Handles file upload logic

    Args:
        request: HTTP request object
        form: Validated upload form

    Returns:
        dict: Context with response or error
    """
    context = {}
    try:
        # Get cleaned data from a form
        txt_file = form.cleaned_data['txt_file']

        # Save new file to media storage and metadata to a database
        book = UploadedBook.objects.create(
            file=txt_file,
            original_filename=txt_file.name,
            file_size=txt_file.size,
            status='pending'
        )

        # Save book ID in session
        request.session['current_book_id'] = book.id

        # Launch a Celery task for async processing
        process_uploaded_book.delay(book.id)

        # Response to user
        context['response'] = f"""✅ File successfully uploaded!

📄 Filename: {book.original_filename}
💾 Size: {book.file_size} bytes
🆔 Book ID: {book.id}

🔄 Book is being processed in background...
⏳ Wait a few seconds and enter your question.
"""
        context['current_book'] = {
            'id': book.id,
            'filename': book.original_filename,
            'status': 'processing',
            'file_size': book.file_size,
            'chunks_count': 0,
            'has_faiss': False
        }
    except Exception as e:
        context['error'] = f'Processing error: {str(e)}'

    return context


def _handle_search_query(request, message, book_id):
    """
    Handles search query logic

    Args:
        request: HTTP request object
        message: Search query text
        book_id: ID of a book to search in

    Returns:
        dict: Context with search results or error
    """
    context = {}

    try:
        book = UploadedBook.objects.get(id=book_id)

        # Check processing status
        if book.status == 'processing':
            context['error'] = '⏳ Book is still being processed. Wait a few seconds and try again.'
        elif book.status == 'failed':
            context['error'] = f'❌ Book processing error: {book.error_message}'
        elif book.status == 'completed':
            # Perform semantic search
            results = semantic_search(message, book.id, top_k=5)

            if 'error' in results:
                context['error'] = results['error']
            else:
                # Save fragments for JavaScript
                context['chunks_data'] = json.dumps(results['chunks'])

                # Generate answer from GPT-4
                gpt_response = generate_gpt4_answer(message, results)

                if gpt_response['success']:
                    context['user_question'] = message
                    context['gpt_answer'] = gpt_response['answer']
                    context['gpt_model'] = gpt_response['model']
                    context['gpt_tokens'] = gpt_response['tokens_used']

                    # Save query with GPT response
                    BookQuery.objects.create(
                        book=book,
                        query_text=message,
                        response_text=gpt_response['answer']
                    )
                else:
                    # If GPT failed, save search results
                    context['gpt_error'] = gpt_response['error']
                    BookQuery.objects.create(
                        book=book,
                        query_text=message,
                        response_text=f"Found {results['total_found']} relevant fragments"
                    )
        else:
            context['error'] = '⏳ Book is queued for processing. Please wait.'

    except UploadedBook.DoesNotExist:
        context['error'] = 'Book not found. Upload a new book.'
        request.session.pop('current_book_id', None)

    return context


def index(request):
    """
    Main page with file upload form and text field

    Logic:
    - Stores all uploaded books
    - User selects which book to work with
    - Processes queries through semantic search
    """
    # Initialize context
    context = {
        'response': '',
        'error': '',
        'form': FileUploadForm(),
        'current_book': _get_current_book_context(request),
        'search_results': None,
        'all_books': _prepare_books_list()
    }

    # Prepare books list and current book context

    current_book_id = request.session.get('current_book_id')

    if request.method == 'POST':
        # Handle file upload
        if 'txt_file' in request.FILES:
            form = FileUploadForm(request.POST, request.FILES)

            if form.is_valid():
                upload_context = _handle_file_upload(request, form)
                context.update(upload_context)
                context['form'] = FileUploadForm()
            else:
                # Form is invalid, show errors
                errors = [str(error) for error_list in form.errors.values() for error in error_list]
                context['error'] = ' '.join(errors)
                context['form'] = form

        # Handle search query
        elif 'message' in request.POST and current_book_id:
            message = request.POST.get('message', '').strip()

            if message:
                search_context = _handle_search_query(request, message, current_book_id)
                context.update(search_context)
            else:
                context['error'] = 'Enter your question'

    return render(request, 'index.html', context)


def select_book(request, book_id):
    """
    Selects a book as active for work
    """
    if request.method == 'POST':
        try:
            book = UploadedBook.objects.get(id=book_id)
            request.session['current_book_id'] = book.id

            return JsonResponse({
                'success': True,
                'message': f'Selected book: {book.original_filename}',
                'book': {
                    'id': book.id,
                    'filename': book.original_filename,
                    'status': book.status
                }
            })
        except UploadedBook.DoesNotExist:
            return JsonResponse({
                'success': False,
                'error': 'Book not found'
            }, status=404)
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)

    return JsonResponse({'error': METHOD_NOT_ALLOWED_ERROR}, status=405)


def delete_book(request, book_id):
    """
    Deletes a specific book and all related data
    """
    if request.method == 'POST':
        try:
            result = delete_book_and_data(book_id)

            # If a deleted book was active - clear session
            if request.session.get('current_book_id') == book_id:
                request.session.pop('current_book_id', None)

            if result['success']:
                return JsonResponse({
                    'success': True,
                    'message': result['message']
                })
            return JsonResponse({
                'success': False,
                'error': result['error']
            }, status=500)

        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)

    return JsonResponse({'error': METHOD_NOT_ALLOWED_ERROR}, status=405)


def clear_data(request):
    """
    Endpoint for clearing all data
    Called when the "Clear all" button is pressed
    """
    if request.method == 'POST':
        try:
            # Delete all books
            books = UploadedBook.objects.all()
            for book in books:
                delete_book_and_data(book.id)

            # Clear session
            request.session.pop('current_book_id', None)

            return JsonResponse({
                'success': True,
                'message': 'All data successfully deleted'
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)

    return JsonResponse({'error': METHOD_NOT_ALLOWED_ERROR}, status=405)


def check_book_status(request):
    """
    API endpoint for checking book processing status
    """
    book_id = request.GET.get('book_id')

    if not book_id:
        return JsonResponse({'error': 'book_id required'}, status=400)

    try:
        book = UploadedBook.objects.get(id=book_id)
        return JsonResponse({
            'status': book.status,
            'filename': book.original_filename,
            'chunks_count': book.chunks.count(),
            'has_faiss': bool(book.faiss_index_path),
            'error_message': book.error_message if book.status == 'failed' else None
        })
    except UploadedBook.DoesNotExist:
        return JsonResponse({'error': 'Book not found'}, status=404)
# AskYourBook

A web application for uploading and processing text files with Retrieval-Augmented Generation (RAG) capabilities, powered by OpenAI GPT-4 and semantic search.

## Features

- 📤 Upload text files in multiple formats (TXT, PDF, DOCX, EPUB, RTF, MD, ODT, FB2)
- 💾 File storage in media storage
- 🗄️ Metadata storage in database (Django ORM + SQLite)
- ⚡ Asynchronous processing via Celery
- 🧹 Advanced text cleaning pipeline
- 📊 Automatic statistics calculation
- 🔍 **Semantic search** using FAISS vector indexing
- 🤖 **GPT-4 integration** for intelligent Q&A
- 🧠 **OpenAI embeddings** for text vectorization
- 📚 **Multiple books support** - work with several books simultaneously
- 🎨 Modern UI with custom design
- 🔐 Secure configuration storage (.env)

## Technologies

- **Backend**: Django 6.0
- **Task Queue**: Celery 5.6
- **Message Broker**: Redis
- **Database**: SQLite
- **AI/ML**: OpenAI API (GPT-4, text-embedding-3-small)
- **Vector Search**: FAISS (Facebook AI Similarity Search)
- **Text Processing**: tiktoken, chardet
- **Frontend**: HTML5, CSS3, JavaScript (ES8+)

## Architecture

```
User → Django View → Save to DB → Queue Celery Task
                          ↓
                   Media Storage

Celery Worker → Read File → Extract Text → Clean Text
                                                ↓
                                         Split into Chunks
                                                ↓
                                      Generate Embeddings (OpenAI)
                                                ↓
                                      Create FAISS Index
                                                ↓
                                         Save to Database

User Query → Semantic Search (FAISS) → Find Relevant Chunks
                                                ↓
                                      Generate GPT-4 Answer
                                                ↓
                                        Display to User
```

## Installation

### 1. Clone Repository

```bash
cd AskYourBook
```

### 2. Create Virtual Environment

```bash
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# or
.venv\Scripts\activate  # Windows
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create `.env` file (use `.env.example` as template):

```bash
cp .env.example .env
```

Generate new SECRET_KEY:

```bash
python -c 'from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())'
```

**Required environment variables:**
- `SECRET_KEY` - Django secret key
- `DEBUG` - Debug mode (True/False)
- `OPENAI_API_KEY` - Your OpenAI API key (get it from https://platform.openai.com/api-keys)
- `OPENAI_EMBEDDING_MODEL` - Embedding model (default: text-embedding-3-small)
- `CELERY_BROKER_URL` - Redis URL (default: redis://localhost:6379/0)

### 5. Database Migrations

```bash
python manage.py migrate
```

### 6. Create Superuser (Optional)

```bash
python manage.py createsuperuser
```

## Running

You need 3 terminals to run the project:

### Terminal 1: Redis

```bash
redis-server
```

If Redis is not installed:
- **Mac**: `brew install redis`
- **Linux**: `sudo apt-get install redis-server`
- **Windows**: Download from https://github.com/microsoftarchive/redis/releases

### Terminal 2: Celery Worker

```bash
source .venv/bin/activate
celery -A AskYourBook worker --loglevel=warning
```

### Terminal 3: Django Server

```bash
source .venv/bin/activate
python manage.py runserver
```

Open http://127.0.0.1:8000/

## Usage

1. Open the main page
2. Click on the file upload area or drag & drop a file
3. Select a text file (TXT, PDF, DOCX, etc.)
4. Optionally enter your question
5. Click "Submit"
6. File will be saved and processed asynchronously
7. Wait for processing to complete (~5-10 seconds for a typical book)
8. Ask questions about the book content
9. Get intelligent answers powered by GPT-4 with references to specific fragments

## Project Structure

```
AskYourBook/
├── AskYourBook/          # Main project
│   ├── celery.py         # Celery configuration
│   ├── settings.py       # Django settings
│   ├── urls.py           # URL routes
│   ├── views.py          # Main views
│   └── forms.py          # Django forms
├── books/                # Books app
│   ├── models.py         # Database models
│   ├── tasks.py          # Celery tasks
│   ├── admin.py          # Django admin
│   └── migrations/       # Database migrations
├── templates/            # HTML templates
│   └── index.html
├── static/               # Static files
│   ├── css/
│   │   ├── style.css     # Main styles
│   │   └── messages.css  # Message styles
│   └── js/
│       ├── modal.js      # Modal functionality
│       ├── book-operations.js
│       ├── file-upload.js
│       └── main.js
├── media/                # Uploaded files (auto-generated)
│   ├── books/            # Book files
│   └── faiss_indices/    # FAISS index files
├── .env                  # Environment variables
├── .gitignore
├── requirements.txt
├── README.md
└── PROCESSING_PIPELINE.md
```

## Text Processing Pipeline

1. **File Reading** - Read file from media storage
2. **Text Extraction** - Extract raw text from various formats
3. **Text Cleaning**:
   - Normalize line breaks
   - Remove extra spaces
   - Remove special characters
   - Remove multiple empty lines
   - Normalize quotes and dashes
4. **Chunking** - Split text into chunks using tiktoken (750 tokens per chunk)
5. **Chapter Detection** - Automatically detect chapters
6. **Embeddings Generation** - Create vector embeddings using OpenAI
7. **FAISS Indexing** - Build vector index for fast similarity search
8. **Save to Database** - Store chunks and metadata

## Semantic Search & RAG

### How It Works

1. **Indexing Phase** (during book upload):
   - Text is split into 750-token chunks
   - Each chunk is converted to a 1536-dimensional vector using OpenAI embeddings
   - Vectors are indexed using FAISS for fast similarity search
   - Index is saved with sanitized filename (e.g., `book_name.index`)

2. **Query Phase** (when asking questions):
   - User query is converted to a vector
   - FAISS finds top 5 most similar chunks
   - Relevant chunks are passed to GPT-4 with the query
   - GPT-4 generates an answer with references to specific fragments

### Supported File Formats

- **TXT** - Plain text with automatic encoding detection
- **PDF** - Using pypdf library
- **DOCX** - Microsoft Word documents
- **EPUB** - E-books
- **RTF** - Rich Text Format
- **MD** - Markdown files
- **ODT** - OpenDocument Text
- **FB2** - FictionBook 2.0 format

## Admin Panel

Available at http://127.0.0.1:8000/admin/

Allows viewing:
- Uploaded books
- Processing status
- User queries
- File contents
- Statistics
- Chunks and fragments
- FAISS index paths

## Celery Monitoring

View active tasks:

```bash
celery -A AskYourBook inspect active
```

View statistics:

```bash
celery -A AskYourBook inspect stats
```

## API Endpoints

- `GET /` - Main page
- `POST /` - Upload file or submit query
- `POST /select-book/<id>/` - Select book as current
- `POST /delete-book/<id>/` - Delete book and all data
- `POST /clear-data/` - Clear all books
- `GET /api/check-status/?book_id=<id>` - Check book processing status

## Testing

Use test files in various formats to verify functionality.

## Deployment

For production:

1. Set `DEBUG=False` in `.env`
2. Configure `ALLOWED_HOSTS`
3. Use production database (PostgreSQL)
4. Configure nginx for static/media files
5. Use gunicorn instead of runserver
6. Configure supervisor for Celery workers
7. Set up proper logging
8. Secure your OpenAI API key

## Troubleshooting

**File not uploading:**
- Check that media/ directory exists and has write permissions
- Verify MEDIA_ROOT settings in settings.py

**Celery not processing tasks:**
- Ensure Redis is running
- Check Celery worker logs
- Verify Celery worker is connected to the same Redis instance

**Encoding error:**
- File encoding is automatically detected
- Try re-saving file in UTF-8 if issues persist

**OpenAI API errors:**
- Verify your API key in .env file
- Check your OpenAI account has sufficient credits
- Monitor usage at https://platform.openai.com/usage

**FAISS indexing errors:**
- Ensure numpy and faiss-cpu are properly installed
- Check that embeddings were generated successfully

**No answer generated:**
- Ensure book processing is completed (status: completed)
- Verify FAISS index was created
- Check that OpenAI API key is valid

## Performance Optimization

- **Logging**: Configured to show only warnings and errors
- **Bulk Operations**: Using Django bulk_create for chunks
- **Database Indexes**: Optimized for fast queries
- **FAISS**: Fast vector similarity search (milliseconds)
- **Caching**: Disabled verbose logging from Celery, httpx, OpenAI

## Cost Estimation

Approximate OpenAI API costs per book:

- **Embeddings** (text-embedding-3-small): ~$0.02 per 1M tokens
  - Example: 100-page book ≈ 75,000 tokens ≈ $0.0015

- **GPT-4** (gpt-4-turbo-preview): ~$0.01 per 1K prompt tokens, ~$0.03 per 1K completion tokens
  - Example: Query with 5 chunks ≈ 4,000 tokens prompt + 500 tokens completion ≈ $0.055

**Total cost example**: Processing one 100-page book + 10 queries ≈ $0.55

## Code Quality

- ✅ Refactored for low cognitive complexity
- ✅ All comments in English
- ✅ SonarQube warnings resolved
- ✅ Proper error handling
- ✅ Custom exceptions for text extraction
- ✅ Type hints where applicable
- ✅ Modular code structure

## License

MIT

## Author

AskYourBook Team - 2025

## Links

- OpenAI Platform: https://platform.openai.com/
- FAISS Documentation: https://github.com/facebookresearch/faiss
- Django Documentation: https://docs.djangoproject.com/
- Celery Documentation: https://docs.celeryq.dev/
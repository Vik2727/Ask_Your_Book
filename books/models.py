from django.db import models
from django.utils import timezone


class UploadedBook(models.Model):
    """
    Model for storing uploaded book files and their metadata
    """
    STATUS_CHOICES = [
        ('pending', 'Pending processing'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]

    # File
    file = models.FileField(
        upload_to='books/',
        verbose_name='Book file'
    )

    # Metadata
    original_filename = models.CharField(
        max_length=255,
        verbose_name='Original filename'
    )
    file_size = models.IntegerField(
        verbose_name='File size (bytes)',
        default=0
    )
    uploaded_at = models.DateTimeField(
        default=timezone.now,
        verbose_name='Upload date'
    )

    # Processing
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='pending',
        verbose_name='Processing status'
    )
    processed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='Processing date'
    )

    # Content
    raw_text = models.TextField(
        blank=True,
        verbose_name='Raw text'
    )
    cleaned_text = models.TextField(
        blank=True,
        verbose_name='Cleaned text'
    )

    # Statistics
    word_count = models.IntegerField(
        default=0,
        verbose_name='Word count'
    )
    char_count = models.IntegerField(
        default=0,
        verbose_name='Character count'
    )
    line_count = models.IntegerField(
        default=0,
        verbose_name='Line count'
    )

    # Errors
    error_message = models.TextField(
        blank=True,
        verbose_name='Error message'
    )

    # Vector embeddings
    faiss_index_path = models.CharField(
        max_length=512,
        blank=True,
        verbose_name='FAISS index path',
        help_text='Path to saved FAISS index with vector embeddings'
    )

    class Meta:
        verbose_name = 'Uploaded book'
        verbose_name_plural = 'Uploaded books'
        ordering = ['-uploaded_at']

    def __str__(self):
        return f"{self.original_filename} - {self.get_status_display()}"


class BookQuery(models.Model):
    """
    Model for storing book queries
    """
    book = models.ForeignKey(
        UploadedBook,
        on_delete=models.CASCADE,
        related_name='queries',
        verbose_name='Book'
    )
    query_text = models.TextField(
        verbose_name='Query text'
    )
    response_text = models.TextField(
        blank=True,
        verbose_name='Response'
    )
    created_at = models.DateTimeField(
        default=timezone.now,
        verbose_name='Creation date'
    )

    class Meta:
        verbose_name = 'Book query'
        verbose_name_plural = 'Book queries'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.book.original_filename}: {self.query_text[:50]}"


class BookChunk(models.Model):
    """
    Model for storing book chunks (fragments)
    """
    book = models.ForeignKey(
        UploadedBook,
        on_delete=models.CASCADE,
        related_name='chunks',
        verbose_name='Book'
    )

    # Chunk content
    content = models.TextField(
        verbose_name='Chunk content'
    )

    # Chunk metadata
    chunk_index = models.IntegerField(
        verbose_name='Chunk index',
        help_text='Sequential chunk number in the book'
    )

    chapter = models.CharField(
        max_length=255,
        blank=True,
        verbose_name='Chapter',
        help_text='Chapter name or number'
    )

    page = models.IntegerField(
        null=True,
        blank=True,
        verbose_name='Page',
        help_text='Page number (if determined)'
    )

    position = models.IntegerField(
        verbose_name='Position',
        help_text='Position in text (char offset)'
    )

    # Chunk statistics
    word_count = models.IntegerField(
        default=0,
        verbose_name='Word count'
    )

    char_count = models.IntegerField(
        default=0,
        verbose_name='Character count'
    )

    # Timestamps
    created_at = models.DateTimeField(
        default=timezone.now,
        verbose_name='Creation date'
    )

    class Meta:
        verbose_name = 'Book chunk'
        verbose_name_plural = 'Book chunks'
        ordering = ['book', 'chunk_index']
        indexes = [
            models.Index(fields=['book', 'chunk_index']),
            models.Index(fields=['book', 'chapter']),
        ]

    def __str__(self):
        return f"{self.book.original_filename} - Chunk {self.chunk_index}"

    def save(self, *args, **kwargs):
        # Automatically calculate statistics on save
        if self.content:
            self.word_count = len(self.content.split())
            self.char_count = len(self.content)
        super().save(*args, **kwargs)
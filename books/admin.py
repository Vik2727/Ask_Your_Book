from django.contrib import admin
from .models import UploadedBook, BookQuery, BookChunk


@admin.register(UploadedBook)
class UploadedBookAdmin(admin.ModelAdmin):
    list_display = ('id', 'original_filename', 'status', 'file_size', 'word_count', 'chunks_count', 'uploaded_at', 'processed_at')
    list_filter = ('status', 'uploaded_at')
    search_fields = ('original_filename', 'raw_text', 'cleaned_text')
    readonly_fields = ('uploaded_at', 'processed_at', 'file_size', 'chunks_count')
    fieldsets = (
        ('Файл', {
            'fields': ('file', 'original_filename', 'file_size')
        }),
        ('Статус', {
            'fields': ('status', 'uploaded_at', 'processed_at', 'error_message')
        }),
        ('Вміст', {
            'fields': ('raw_text', 'cleaned_text'),
            'classes': ('collapse',)
        }),
        ('Статистика', {
            'fields': ('word_count', 'char_count', 'line_count', 'chunks_count')
        }),
    )

    def chunks_count(self, obj):
        return obj.chunks.count()
    chunks_count.short_description = 'Кількість чанків'


@admin.register(BookQuery)
class BookQueryAdmin(admin.ModelAdmin):
    list_display = ('id', 'book', 'query_text_short', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('query_text', 'response_text')
    readonly_fields = ('created_at',)

    def query_text_short(self, obj):
        return obj.query_text[:50] + '...' if len(obj.query_text) > 50 else obj.query_text
    query_text_short.short_description = 'Запит'


@admin.register(BookChunk)
class BookChunkAdmin(admin.ModelAdmin):
    list_display = ('id', 'book', 'chunk_index', 'chapter_short', 'page', 'word_count', 'created_at')
    list_filter = ('book', 'chapter', 'created_at')
    search_fields = ('content', 'chapter')
    readonly_fields = ('created_at', 'word_count', 'char_count')
    fieldsets = (
        ('Метадані', {
            'fields': ('book', 'chunk_index', 'chapter', 'page', 'position')
        }),
        ('Вміст', {
            'fields': ('content',)
        }),
        ('Статистика', {
            'fields': ('word_count', 'char_count', 'created_at')
        }),
    )

    def chapter_short(self, obj):
        if obj.chapter:
            return obj.chapter[:30] + '...' if len(obj.chapter) > 30 else obj.chapter
        return '-'
    chapter_short.short_description = 'Розділ'

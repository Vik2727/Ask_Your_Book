"""
Unit tests for forms
"""
from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils.datastructures import MultiValueDict

from ask_your_book.forms import FileUploadForm


class FileUploadFormTest(TestCase):
    """Tests for FileUploadForm"""

    def test_form_valid_txt_file(self):
        """Test form with a valid TXT file"""
        file = SimpleUploadedFile(
            "test.txt",
            b"This is test content",
            content_type="text/plain"
        )

        form = FileUploadForm(
            data={},
            files=MultiValueDict({'txt_file': [file]})
        )

        self.assertTrue(form.is_valid())

    def test_form_valid_pdf_file(self):
        """Test form with a valid PDF file"""
        file = SimpleUploadedFile(
            "test.pdf",
            b"PDF content",
            content_type="application/pdf"
        )

        form = FileUploadForm(
            data={},
            files=MultiValueDict({'txt_file': [file]})
        )

        self.assertTrue(form.is_valid())

    def test_form_valid_docx_file(self):
        """Test form with a valid DOCX file"""
        file = SimpleUploadedFile(
            "test.docx",
            b"DOCX content",
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )

        form = FileUploadForm(
            data={},
            files=MultiValueDict({'txt_file': [file]})
        )

        self.assertTrue(form.is_valid())

    def test_form_invalid_file_format(self):
        """Test form with unsupported file format"""
        file = SimpleUploadedFile(
            "test.exe",
            b"Executable content",
            content_type="application/octet-stream"
        )

        form = FileUploadForm(
            data={},
            files=MultiValueDict({'txt_file': [file]})
        )

        self.assertFalse(form.is_valid())
        self.assertIn('txt_file', form.errors)
        self.assertIn('Unsupported file format', str(form.errors['txt_file']))

    def test_form_file_too_large_txt(self):
        """Test form with a file that's too large (TXT)"""
        large_content = b'x' * (11 * 1024 * 1024)  # 11 MB
        file = SimpleUploadedFile(
            "large.txt",
            large_content,
            content_type="text/plain"
        )

        form = FileUploadForm(
            data={},
            files=MultiValueDict({'txt_file': [file]})
        )

        self.assertFalse(form.is_valid())
        self.assertIn('txt_file', form.errors)
        self.assertIn('must not exceed', str(form.errors['txt_file']))

    def test_form_file_too_large_pdf(self):
        """Test form with a PDF file that's too large"""
        large_content = b'x' * (51 * 1024 * 1024)  # 51 MB
        file = SimpleUploadedFile(
            "large.pdf",
            large_content,
            content_type="application/pdf"
        )

        form = FileUploadForm(
            data={},
            files=MultiValueDict({'txt_file': [file]})
        )

        self.assertFalse(form.is_valid())
        self.assertIn('txt_file', form.errors)

    def test_form_valid_message(self):
        """Test form with a valid message"""
        form = FileUploadForm(
            data={'message': 'What is the main idea of this book?'}
        )

        self.assertTrue(form.is_valid())
        self.assertEqual(
            form.cleaned_data['message'],
            'What is the main idea of this book?'
        )

    def test_form_message_too_short(self):
        """Test form with a message that's too short"""
        form = FileUploadForm(
            data={'message': 'ab'}
        )

        self.assertFalse(form.is_valid())
        self.assertIn('message', form.errors)
        self.assertIn('at least 3 characters', str(form.errors['message']))

    def test_form_empty_message(self):
        """Test form with an empty message (should be valid as it's optional)"""
        form = FileUploadForm(
            data={'message': ''}
        )

        self.assertTrue(form.is_valid())

    def test_form_message_whitespace_only(self):
        """Test form with a whitespace-only message"""
        form = FileUploadForm(
            data={'message': '   '}
        )

        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['message'], '')

    def test_form_no_file_no_message(self):
        """Test form with neither file nor message (should be valid)"""
        form = FileUploadForm(data={})

        self.assertTrue(form.is_valid())

    def test_form_file_and_message(self):
        """Test form with both file and message"""
        file = SimpleUploadedFile(
            "test.txt",
            b"Content",
            content_type="text/plain"
        )

        form = FileUploadForm(
            data={'message': 'What is this about?'},
            files=MultiValueDict({'txt_file': [file]})
        )

        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['message'], 'What is this about?')
        self.assertEqual(form.cleaned_data['txt_file'].name, 'test.txt')

    def test_form_supported_formats_list(self):
        """Test that all supported formats are in the list"""
        expected_formats = ['.txt', '.pdf', '.docx', '.doc', '.epub', '.rtf', '.md', '.odt', '.fb2']

        self.assertEqual(FileUploadForm.SUPPORTED_FORMATS, expected_formats)

    def test_form_case_insensitive_extension(self):
        """Test that a file extension check is case-insensitive"""
        file = SimpleUploadedFile(
            "test.TXT",
            b"Content",
            content_type="text/plain"
        )

        form = FileUploadForm(
            data={},
            files=MultiValueDict({'txt_file': [file]})
        )

        self.assertTrue(form.is_valid())

    def test_form_multiple_dots_in_filename(self):
        """Test a file with multiple dots in the filename"""
        file = SimpleUploadedFile(
            "my.test.file.txt",
            b"Content",
            content_type="text/plain"
        )

        form = FileUploadForm(
            data={},
            files=MultiValueDict({'txt_file': [file]})
        )

        self.assertTrue(form.is_valid())

    def test_form_epub_file(self):
        """Test form with an EPUB file"""
        file = SimpleUploadedFile(
            "book.epub",
            b"EPUB content",
            content_type="application/epub+zip"
        )

        form = FileUploadForm(
            data={},
            files=MultiValueDict({'txt_file': [file]})
        )

        self.assertTrue(form.is_valid())

    def test_form_md_file(self):
        """Test form with a Markdown file"""
        file = SimpleUploadedFile(
            "readme.md",
            b"# Markdown content",
            content_type="text/markdown"
        )

        form = FileUploadForm(
            data={},
            files=MultiValueDict({'txt_file': [file]})
        )

        self.assertTrue(form.is_valid())

    def test_form_rtf_file(self):
        """Test form with an RTF file"""
        file = SimpleUploadedFile(
            "document.rtf",
            b"RTF content",
            content_type="application/rtf"
        )

        form = FileUploadForm(
            data={},
            files=MultiValueDict({'txt_file': [file]})
        )

        self.assertTrue(form.is_valid())

    def test_form_widget_attributes(self):
        """Test that form widgets have correct attributes"""
        form = FileUploadForm()

        file_widget = form.fields['txt_file'].widget
        self.assertIn('accept', file_widget.attrs)
        self.assertIn('class', file_widget.attrs)

        message_widget = form.fields['message'].widget
        self.assertIn('placeholder', message_widget.attrs)
        self.assertIn('class', message_widget.attrs)
        self.assertEqual(message_widget.attrs['rows'], 2)

    def test_form_field_labels(self):
        """Test form field labels"""
        form = FileUploadForm()

        self.assertEqual(form.fields['txt_file'].label, 'Text file')
        self.assertEqual(form.fields['message'].label, 'Your message')

    def test_form_field_required(self):
        """Test that form fields are optional"""
        form = FileUploadForm()

        self.assertFalse(form.fields['txt_file'].required)
        self.assertFalse(form.fields['message'].required)
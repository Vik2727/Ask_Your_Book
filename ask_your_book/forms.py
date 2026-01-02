from django import forms


class FileUploadForm(forms.Form):
    """
    Form for uploading text files in various formats
    """
    # Supported formats
    SUPPORTED_FORMATS = ['.txt', '.pdf', '.docx', '.doc', '.epub', '.rtf', '.md', '.odt', '.fb2']

    txt_file = forms.FileField(
        label='Text file',
        required=False,
        widget=forms.FileInput(attrs={
            'accept': ','.join(SUPPORTED_FORMATS),
            'class': 'file-input-hidden',
            'style': 'display: none;'
        }),
        help_text=f'Supported formats: {", ".join(SUPPORTED_FORMATS)}'
    )

    message = forms.CharField(
        label='Your message',
        required=False,
        widget=forms.Textarea(attrs={
            'placeholder': 'Enter your question here...',
            'class': 'message-textarea',
            'rows': 2
        }),
        help_text='Enter your query or question'
    )

    def clean_txt_file(self):
        """
        File validation
        """
        file = self.cleaned_data.get('txt_file')

        if file:
            # Check file extension
            file_extension = '.' + file.name.split('.')[-1].lower()
            if file_extension not in self.SUPPORTED_FORMATS:
                raise forms.ValidationError(
                    f'Unsupported file format. Supported formats: {", ".join(self.SUPPORTED_FORMATS)}'
                )

            # Check file size (maximum 50 MB for PDF/DOCX, 10 MB for others)
            max_size = 50 * 1024 * 1024 if file_extension in ['.pdf', '.docx', '.doc'] else 10 * 1024 * 1024
            if file.size > max_size:
                max_size_mb = max_size // (1024 * 1024)
                raise forms.ValidationError(f'File size must not exceed {max_size_mb} MB')

        return file

    def clean_message(self):
        """
        Message validation
        """
        message = self.cleaned_data.get('message', '').strip()

        # Message is optional, only validate if provided
        if message and len(message) < 3:
            raise forms.ValidationError('Message must contain at least 3 characters')

        return message
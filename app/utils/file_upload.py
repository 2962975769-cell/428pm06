import os
import uuid
from datetime import datetime
from flask import current_app
from werkzeug.utils import secure_filename

class FileUploadUtil:
    ALLOWED_IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
    ALLOWED_DOCUMENT_EXTENSIONS = {'pdf', 'doc', 'docx', 'txt'}
    ALLOWED_VIDEO_EXTENSIONS = {'mp4', 'webm', 'mov'}
    
    @staticmethod
    def allowed_file(filename, allowed_extensions):
        return '.' in filename and \
               filename.rsplit('.', 1)[1].lower() in allowed_extensions
    
    @staticmethod
    def generate_filename(original_filename):
        ext = original_filename.rsplit('.', 1)[1].lower() if '.' in original_filename else ''
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        unique_id = uuid.uuid4().hex[:8]
        if ext:
            return f"{timestamp}_{unique_id}.{ext}"
        return f"{timestamp}_{unique_id}"
    
    @staticmethod
    def get_upload_path(file_type='images'):
        upload_folder = current_app.config.get('UPLOAD_FOLDER', 'uploads')
        type_folder = os.path.join(upload_folder, file_type)
        date_folder = os.path.join(type_folder, datetime.now().strftime('%Y%m'))
        
        if not os.path.exists(date_folder):
            os.makedirs(date_folder, exist_ok=True)
        
        return date_folder
    
    @staticmethod
    def save_file(file, file_type='images'):
        if not file or file.filename == '':
            return None
        
        allowed_extensions = {
            'images': FileUploadUtil.ALLOWED_IMAGE_EXTENSIONS,
            'documents': FileUploadUtil.ALLOWED_DOCUMENT_EXTENSIONS,
            'videos': FileUploadUtil.ALLOWED_VIDEO_EXTENSIONS,
            'all': FileUploadUtil.ALLOWED_IMAGE_EXTENSIONS | \
                   FileUploadUtil.ALLOWED_DOCUMENT_EXTENSIONS | \
                   FileUploadUtil.ALLOWED_VIDEO_EXTENSIONS
        }.get(file_type, FileUploadUtil.ALLOWED_IMAGE_EXTENSIONS)
        
        if not FileUploadUtil.allowed_file(file.filename, allowed_extensions):
            return None
        
        filename = FileUploadUtil.generate_filename(file.filename)
        upload_path = FileUploadUtil.get_upload_path(file_type)
        full_path = os.path.join(upload_path, filename)
        
        file.save(full_path)
        
        return f"/uploads/{file_type}/{datetime.now().strftime('%Y%m')}/{filename}"
    
    @staticmethod
    def save_multiple_files(files, file_type='images'):
        saved_files = []
        for file in files:
            saved_path = FileUploadUtil.save_file(file, file_type)
            if saved_path:
                saved_files.append(saved_path)
        return saved_files
    
    @staticmethod
    def delete_file(file_path):
        if not file_path:
            return True
        
        upload_folder = current_app.config.get('UPLOAD_FOLDER', 'uploads')
        if file_path.startswith('/uploads/'):
            relative_path = file_path[len('/uploads/'):]
            full_path = os.path.join(upload_folder, relative_path)
            
            if os.path.exists(full_path):
                os.remove(full_path)
                return True
        
        return False

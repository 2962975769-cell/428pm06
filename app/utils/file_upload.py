import os
import uuid
import imghdr
from datetime import datetime
from typing import Optional, List, Tuple
from flask import current_app
from werkzeug.utils import secure_filename

class FileUploadUtil:
    ALLOWED_IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
    ALLOWED_DOCUMENT_EXTENSIONS = {'pdf', 'doc', 'docx', 'txt'}
    ALLOWED_VIDEO_EXTENSIONS = {'mp4', 'webm', 'mov'}
    
    IMAGE_MAGIC_NUMBERS = {
        b'\x89PNG\r\n\x1a\n': 'png',
        b'\xff\xd8\xff': 'jpg',
        b'GIF87a': 'gif',
        b'GIF89a': 'gif',
        b'RIFF': 'webp',
    }
    
    DOCUMENT_MAGIC_NUMBERS = {
        b'%PDF-': 'pdf',
        b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1': 'doc',
        b'PK\x03\x04': 'docx',
    }
    
    VIDEO_MAGIC_NUMBERS = {
        b'\x00\x00\x00\x18ftypmp42': 'mp4',
        b'\x00\x00\x00\x18ftypisom': 'mp4',
        b'\x1aE\xdf\xa3': 'webm',
    }
    
    MAX_FILE_SIZES = {
        'images': 5 * 1024 * 1024,
        'documents': 10 * 1024 * 1024,
        'videos': 50 * 1024 * 1024,
        'vr': 100 * 1024 * 1024,
    }
    
    @staticmethod
    def get_file_magic_number(file) -> bytes:
        file.seek(0)
        magic = file.read(16)
        file.seek(0)
        return magic
    
    @staticmethod
    def verify_image_type(file, filename: str) -> Tuple[bool, str]:
        if not FileUploadUtil.allowed_file(filename, FileUploadUtil.ALLOWED_IMAGE_EXTENSIONS):
            return False, 'Invalid image extension'
        
        magic = FileUploadUtil.get_file_magic_number(file)
        
        for magic_num, ext in FileUploadUtil.IMAGE_MAGIC_NUMBERS.items():
            if magic.startswith(magic_num):
                return True, ext
        
        try:
            file.seek(0)
            img_type = imghdr.what(file)
            file.seek(0)
            if img_type in FileUploadUtil.ALLOWED_IMAGE_EXTENSIONS:
                return True, img_type
        except:
            pass
        
        return False, 'Invalid image file content'
    
    @staticmethod
    def verify_document_type(file, filename: str) -> Tuple[bool, str]:
        if not FileUploadUtil.allowed_file(filename, FileUploadUtil.ALLOWED_DOCUMENT_EXTENSIONS):
            return False, 'Invalid document extension'
        
        magic = FileUploadUtil.get_file_magic_number(file)
        
        for magic_num, ext in FileUploadUtil.DOCUMENT_MAGIC_NUMBERS.items():
            if magic.startswith(magic_num):
                return True, ext
        
        return False, 'Invalid document file content'
    
    @staticmethod
    def verify_file_size(file, file_type: str) -> Tuple[bool, str]:
        max_size = FileUploadUtil.MAX_FILE_SIZES.get(
            file_type, 
            10 * 1024 * 1024
        )
        
        file.seek(0, 2)
        size = file.tell()
        file.seek(0)
        
        if size > max_size:
            size_mb = max_size / (1024 * 1024)
            return False, f'File size exceeds maximum limit of {size_mb}MB'
        
        return True, 'OK'
    
    @staticmethod
    def sanitize_filename(filename: str) -> str:
        filename = secure_filename(filename)
        
        filename = filename.replace('..', '')
        filename = filename.replace('/', '')
        filename = filename.replace('\\', '')
        
        return filename
    
    @staticmethod
    def allowed_file(filename, allowed_extensions):
        if not filename:
            return False
        
        if '.' not in filename:
            return False
        
        ext = filename.rsplit('.', 1)[1].lower()
        return ext in allowed_extensions
    
    @staticmethod
    def generate_filename(original_filename):
        ext = original_filename.rsplit('.', 1)[1].lower() if '.' in original_filename else ''
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        unique_id = uuid.uuid4().hex[:12]
        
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
    def save_file(file, file_type='images') -> Optional[str]:
        if not file or file.filename == '':
            return None
        
        filename = FileUploadUtil.sanitize_filename(file.filename)
        if not filename:
            return None
        
        size_ok, size_msg = FileUploadUtil.verify_file_size(file, file_type)
        if not size_ok:
            current_app.logger.warning(f"File upload rejected: {size_msg}")
            return None
        
        if file_type == 'images':
            valid, msg = FileUploadUtil.verify_image_type(file, filename)
            if not valid:
                current_app.logger.warning(f"Image upload rejected: {msg}")
                return None
        elif file_type == 'documents':
            valid, msg = FileUploadUtil.verify_document_type(file, filename)
            if not valid:
                current_app.logger.warning(f"Document upload rejected: {msg}")
                return None
        
        allowed_extensions = {
            'images': FileUploadUtil.ALLOWED_IMAGE_EXTENSIONS,
            'documents': FileUploadUtil.ALLOWED_DOCUMENT_EXTENSIONS,
            'videos': FileUploadUtil.ALLOWED_VIDEO_EXTENSIONS,
            'vr': FileUploadUtil.ALLOWED_VIDEO_EXTENSIONS | FileUploadUtil.ALLOWED_IMAGE_EXTENSIONS,
            'all': FileUploadUtil.ALLOWED_IMAGE_EXTENSIONS | \
                   FileUploadUtil.ALLOWED_DOCUMENT_EXTENSIONS | \
                   FileUploadUtil.ALLOWED_VIDEO_EXTENSIONS
        }.get(file_type, FileUploadUtil.ALLOWED_IMAGE_EXTENSIONS)
        
        if not FileUploadUtil.allowed_file(filename, allowed_extensions):
            return None
        
        new_filename = FileUploadUtil.generate_filename(filename)
        upload_path = FileUploadUtil.get_upload_path(file_type)
        full_path = os.path.join(upload_path, new_filename)
        
        if os.path.exists(full_path):
            new_filename = FileUploadUtil.generate_filename(filename)
            full_path = os.path.join(upload_path, new_filename)
        
        file.seek(0)
        file.save(full_path)
        
        if os.path.exists(full_path):
            file_stat = os.stat(full_path)
            if file_stat.st_size == 0:
                os.remove(full_path)
                return None
        
        return f"/uploads/{file_type}/{datetime.now().strftime('%Y%m')}/{new_filename}"
    
    @staticmethod
    def save_multiple_files(files, file_type='images') -> List[str]:
        saved_files = []
        for file in files:
            if file and file.filename:
                saved_path = FileUploadUtil.save_file(file, file_type)
                if saved_path:
                    saved_files.append(saved_path)
        return saved_files
    
    @staticmethod
    def delete_file(file_path) -> bool:
        if not file_path:
            return True
        
        if '..' in file_path or file_path.startswith('/'):
            return False
        
        upload_folder = current_app.config.get('UPLOAD_FOLDER', 'uploads')
        if file_path.startswith('/uploads/'):
            relative_path = file_path[len('/uploads/'):]
            full_path = os.path.join(upload_folder, relative_path)
            
            normalized = os.path.normpath(full_path)
            upload_abs = os.path.abspath(upload_folder)
            file_abs = os.path.abspath(normalized)
            
            if not file_abs.startswith(upload_abs + os.sep) and file_abs != upload_abs:
                return False
            
            if os.path.exists(full_path) and os.path.isfile(full_path):
                try:
                    os.remove(full_path)
                    return True
                except Exception as e:
                    current_app.logger.error(f"Error deleting file: {e}")
        
        return False

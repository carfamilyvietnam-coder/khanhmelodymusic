import os
from datetime import timedelta


class Config:
    SECRET_KEY = os.getenv('SECRET_KEY')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY')
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=1)
    JWT_TOKEN_LOCATION = ['headers']
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024
    DEFAULT_CORS_ORIGINS = [
        'https://khanhmelodymussic.com',
        'https://www.khanhmelodymussic.com',
        'https://khanhmelody-admin.pages.dev',
        'http://localhost:3000',
        'http://localhost:5173',
        'http://localhost:5174',
        'null',
    ]
    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv('CORS_ORIGINS', ','.join(DEFAULT_CORS_ORIGINS)).split(',')
        if origin.strip()
    ]
    if 'null' not in CORS_ORIGINS:
        CORS_ORIGINS.append('null')
    R2_BUCKET_NAME = os.getenv('R2_BUCKET_NAME', 'khanhmelody')
    R2_ACCOUNT_ID = os.getenv('R2_ACCOUNT_ID')
    R2_ACCESS_KEY_ID = os.getenv('R2_ACCESS_KEY_ID')
    R2_SECRET_ACCESS_KEY = os.getenv('R2_SECRET_ACCESS_KEY')
    R2_PUBLIC_URL = os.getenv('R2_PUBLIC_URL', 'https://khanhmelody.r2.dev')
    R2_STREAM_BUCKET_NAME = os.getenv('R2_STREAM_BUCKET_NAME')
    R2_STREAM_PUBLIC_URL = os.getenv('R2_STREAM_PUBLIC_URL', '').rstrip('/')
    HLS_TRANSCODE_TIMEOUT = int(os.getenv('HLS_TRANSCODE_TIMEOUT', '1800'))
    TIKTOK_CLIENT_KEY = os.getenv('TIKTOK_CLIENT_KEY')
    TIKTOK_CLIENT_SECRET = os.getenv('TIKTOK_CLIENT_SECRET')
    TIKTOK_REDIRECT_URI = os.getenv('TIKTOK_REDIRECT_URI')
    TIKTOK_TOKEN_ENCRYPTION_KEY = os.getenv('TIKTOK_TOKEN_ENCRYPTION_KEY')
    TIKTOK_ADMIN_RETURN_URL = os.getenv('TIKTOK_ADMIN_RETURN_URL', 'http://127.0.0.1:8882/admin-ui/')
    TIKTOK_VIDEO_DIR = os.getenv('TIKTOK_VIDEO_DIR')
    TIKTOK_BACKGROUND_IMAGE = os.getenv('TIKTOK_BACKGROUND_IMAGE')
    TIKTOK_TRANSCODE_TIMEOUT = int(os.getenv('TIKTOK_TRANSCODE_TIMEOUT', '1800'))


class DevelopmentConfig(Config):
    DEBUG = True
    SECRET_KEY = os.getenv('SECRET_KEY', 'development-only-secret-change-before-deploy')
    JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY', 'development-only-jwt-secret-change-before-deploy')
    SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL', 'sqlite:///khanhmelody.db')


class ProductionConfig(Config):
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL')


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite://'
    SECRET_KEY = 'test-secret-for-testing-only-at-least-32-characters'
    JWT_SECRET_KEY = 'test-jwt-secret-for-testing-only-at-least-32-characters'
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=5)


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': ProductionConfig,
}

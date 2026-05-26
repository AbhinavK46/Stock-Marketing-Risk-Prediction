import os
from pathlib import Path

class Config:
    BASE_DIR = Path(__file__).resolve().parent
    LOCAL_DATA_DIR = BASE_DIR / '.runtime_data'
    LOCAL_DATA_DIR.mkdir(parents=True, exist_ok=True)
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'your-secret-key'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or f"sqlite:///{(LOCAL_DATA_DIR / 'tradevista.db').as_posix()}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'connect_args': {
            'timeout': 30
        }
    }
    DEBUG = True

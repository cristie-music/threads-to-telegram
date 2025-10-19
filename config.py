import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # Telegram
    TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN', 'debug_token')
    TELEGRAM_CHANNEL_ID = os.getenv('TELEGRAM_CHANNEL_ID', '@debug_channel')
    
    # Threads
    THREADS_PROFILE_URL = os.getenv('THREADS_PROFILE_URL', 'https://www.threads.com/@debug_channel')
    
    # Application
    DEBUG = os.getenv('DEBUG', 'True').lower() == 'true'
    CHECK_INTERVAL = int(os.getenv('CHECK_INTERVAL', '300'))
    MAX_POSTS = int(os.getenv('MAX_POSTS', '10'))
    DOWNLOAD_IMAGES = os.getenv('DOWNLOAD_IMAGES', 'True').lower() == 'true'


    # Ignore posts
    ignore_posts_str = os.getenv('IGNORE_POST_IDS', '')
    IGNORE_POST_IDS = [post_id.strip() for post_id in ignore_posts_str.split(',')] if ignore_posts_str else []    
    
    # Paths
    DATA_DIR = 'data'
    IMAGES_DIR = os.path.join(DATA_DIR, 'images')
    PROCESSED_POSTS_FILE = os.path.join(DATA_DIR, 'processed_posts.json')
    DEBUG_OUTPUT_FILE = os.path.join(DATA_DIR, 'debug_posts.txt')
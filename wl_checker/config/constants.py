import os

from dotenv import load_dotenv

load_dotenv()

PYTHON_ENV = os.getenv("PYTHON_ENV")
IS_DEV = PYTHON_ENV and PYTHON_ENV == "development"

VERCEL_PUBLIC_URL = os.getenv("VERCEL_PUBLIC_URL")
try:
    PORT = int(os.getenv("PORT") or "3000")
except ValueError:
    PORT = 3000

PUBLIC_URL = VERCEL_PUBLIC_URL if VERCEL_PUBLIC_URL else f"http://localhost:{PORT}"

# Telethon API credentials
API_ID = os.getenv("API_ID")
API_HASH = os.getenv("API_HASH")
SESSION = os.getenv('SESSION_STRING', '')

TOKEN = os.getenv("BOT_TOKEN")
WEB_APP_URL = os.getenv("WEB_APP_URL")

WL_PUBLIC_URL = os.getenv("WL_PUBLIC_URL")
WL_LOGIN_URL = f'{WL_PUBLIC_URL}/index.php/admin/index/login.html'
WL_PRIVATE_API_PATH = os.getenv("WL_PRIVATE_API_PATH")
WL_PRIVATE_API = f"{WL_PUBLIC_URL}{WL_PRIVATE_API_PATH}" if WL_PUBLIC_URL and WL_PRIVATE_API_PATH else None
WL_COOKIE = os.getenv("WL_COOKIE")

ADMIN_LIST = os.getenv("ADMIN")
WL_MEMBERS_LIST = os.getenv("WL_MEMBERS_LIST")
WL_ALLOWED_MEMBERS = os.getenv("WL_ALLOWED_MEMBERS")
CONTAINER_CONTROLLER_LIST = os.getenv("CONTAINER_CONTROLLER_LIST")

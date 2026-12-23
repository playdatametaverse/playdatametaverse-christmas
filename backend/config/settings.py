"""Local Django settings for the campus map and user accounts."""
import os
from datetime import datetime
from pathlib import Path
from uuid import UUID

from .network import local_lan_addresses

BASE_DIR = Path(__file__).resolve().parent.parent

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None
if load_dotenv is not None:
    load_dotenv(BASE_DIR.parent / ".env", override=False)
    load_dotenv(BASE_DIR / ".env", override=False)

# Relative data paths are resolved inside this backend, independently of frontend.
data_location = Path(os.environ.get("CAMPUS_DATA_DIR", BASE_DIR))
DATA_DIR = (data_location if data_location.is_absolute() else BASE_DIR / data_location).resolve()

# This fallback is for local development. A deployed server must provide its own key.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "django-insecure-campus-local-development")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
_restrict_until = os.environ.get("CHRISTMAS_RESTRICT_UNTIL", "").strip()
CHRISTMAS_RESTRICT_UNTIL = datetime.fromisoformat(_restrict_until) if _restrict_until else None
if CHRISTMAS_RESTRICT_UNTIL is not None and CHRISTMAS_RESTRICT_UNTIL.utcoffset() is None:
    raise ValueError("CHRISTMAS_RESTRICT_UNTIL requires a timezone offset")
CHRISTMAS_TEST_ACCOUNTS = frozenset(os.environ.get("CHRISTMAS_TEST_ACCOUNTS", "").replace(",", " ").split())
CHRISTMAS_TUTORIAL_MODE = os.environ.get("CHRISTMAS_TUTORIAL_MODE", "off").strip().lower()
if CHRISTMAS_TUTORIAL_MODE not in {"off", "integration"}:
    raise ValueError("CHRISTMAS_TUTORIAL_MODE must be off or integration")
CHRISTMAS_TUTORIAL_PROVIDER = os.environ.get("CHRISTMAS_TUTORIAL_PROVIDER", "campus.tutorial_db").strip()
# Only the guided 01 round is settled here. Set 0 for an external payout owner.
CHRISTMAS_TUTORIAL_SETTLE = os.environ.get("CHRISTMAS_TUTORIAL_SETTLE", "1") == "1"
CHRISTMAS_TUTORIAL_GATEWAY = os.environ.get("CHRISTMAS_TUTORIAL_GATEWAY", "").strip()
default_hosts = ",".join(["localhost", "127.0.0.1", "[::1]", *local_lan_addresses()])
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", default_hosts).split(",")
    if host.strip()
]

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]

INSTALLED_APPS = [
    "wish_tree",
    "campus_control.apps.CampusControlConfig",
    "direct_messages.apps.DirectMessagesConfig",
    "daphne",
    "django.contrib.auth",
    "identity",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "accounts.apps.AccountsConfig",
    "campus.apps.CampusConfig",
    "points.apps.PointsConfig",
    "learning.apps.LearningConfig",
    "eventing.apps.EventingConfig",
    "community.apps.CommunityConfig",
    "ad_bridge.apps.AdBridgeConfig",
    "christmas.apps.ChristmasConfig",
]
MIDDLEWARE = [
    "christmas.closing.WindowMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "accounts.session_policy.CampusSessionPolicyMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "christmas.access.EventAdmissionMiddleware",
    "eventing.middleware.PlatformSessionMiddleware",
    "campus_control.middleware.CampusFreezeMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = []  # Presentation data only; HTML belongs to frontend.
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
# 기존 주소는 역할별 주소가 비어 있을 때 함께 사용한다.
# DB-05 §3.2. The event owner supplies the season UUID. Without it admission stays closed.
_event_id = os.environ.get("SNOW_ARENA_EVENT_UUID", "").strip() or os.environ.get("CHRISTMAS_EVENT_UUID", "").strip()
_tutorial_integration = CHRISTMAS_TUTORIAL_MODE == "integration"
if _tutorial_integration and not _event_id:
    # christmas.0003_season_seed. All services must use one campaign.
    _event_id = "81205387-1315-5ef5-a0e0-349cdd5fb5cf"
SNOW_ARENA_EVENT_UUID = UUID(_event_id) if _event_id else None
CHRISTMAS_EVENT_UUID = SNOW_ARENA_EVENT_UUID
# 기프트 마켓과 같은 시즌을 사용한다. 기준 데이터와 공통 보유품 서비스 준비 후 활성화한다.
_tree_enabled = os.environ.get("WISH_TREE_ENABLED", "1" if _tutorial_integration else "0")
WISH_TREE_GATEWAY = "wish_tree.gateway.ChristmasGateway" if _tree_enabled == "1" else None

CAMPUS_REDIS_URL = os.environ.get("CAMPUS_REDIS_URL", "").strip()
CAMPUS_MOVEMENT_REDIS_URL = os.environ.get("CAMPUS_MOVEMENT_REDIS_URL", "").strip() or CAMPUS_REDIS_URL
CAMPUS_SERVICE_REDIS_URL = os.environ.get("CAMPUS_SERVICE_REDIS_URL", "").strip() or CAMPUS_REDIS_URL
if bool(CAMPUS_MOVEMENT_REDIS_URL) != bool(CAMPUS_SERVICE_REDIS_URL):
    raise ValueError("Configure both CAMPUS_MOVEMENT_REDIS_URL and CAMPUS_SERVICE_REDIS_URL, or use CAMPUS_REDIS_URL.")
CHANNEL_LAYERS = {"default": (
    {"BACKEND": "channels_redis.pubsub.RedisPubSubChannelLayer", "CONFIG": {"hosts": [CAMPUS_MOVEMENT_REDIS_URL]}}
    if CAMPUS_MOVEMENT_REDIS_URL else {"BACKEND": "channels.layers.InMemoryChannelLayer"}
)}
# 같은 주소이면 하나의 계층을 재사용해 메모리 개발과 기존 단일 Redis 동작을 유지한다.
if CAMPUS_SERVICE_REDIS_URL != CAMPUS_MOVEMENT_REDIS_URL:
    CHANNEL_LAYERS["service"] = {"BACKEND": "channels_redis.pubsub.RedisPubSubChannelLayer",
                                 "CONFIG": {"hosts": [CAMPUS_SERVICE_REDIS_URL], "prefix": "campus.service"}}

DATABASE_ENGINE = os.environ.get("DATABASE_ENGINE", "postgresql").strip().lower()
if DATABASE_ENGINE in {"postgresql", "postgres", "pgsql"}:
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "platform"),
        "USER": os.environ.get("POSTGRES_USER", "platform"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ.get("POSTGRES_HOST", "127.0.0.1"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 0,
        "OPTIONS": {"connect_timeout": 5},
    }}
    pool_max_size = int(os.environ.get("POSTGRES_POOL_MAX_SIZE", "10"))
    if pool_max_size < 0:
        raise ValueError("POSTGRES_POOL_MAX_SIZE must be nonnegative; 0 disables pooling.")
    if pool_max_size:
        DATABASES["default"]["OPTIONS"]["pool"] = {"min_size": 1, "max_size": pool_max_size}
        DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
elif DATABASE_ENGINE == "mysql":
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.environ.get("MYSQL_DATABASE", ""),
        "USER": os.environ.get("MYSQL_USER", ""),
        "PASSWORD": os.environ.get("MYSQL_PASSWORD", ""),
        "HOST": os.environ.get("MYSQL_HOST", "127.0.0.1"),
        "PORT": os.environ.get("MYSQL_PORT", "3306"),
        "OPTIONS": {"charset": "utf8mb4"},
        "CONN_MAX_AGE": 0,
    }}
    if not DATABASES["default"]["NAME"] or not DATABASES["default"]["USER"]:
        raise ValueError("MYSQL_DATABASE and MYSQL_USER are required when DATABASE_ENGINE=mysql")
elif DATABASE_ENGINE == "sqlite":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": DATA_DIR / "db.sqlite3"}}
else:
    raise ValueError("DATABASE_ENGINE must be postgresql, sqlite or mysql")
AUTH_USER_MODEL = "identity.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "campus:map"
LOGOUT_REDIRECT_URL = "accounts:login"
SESSION_COOKIE_NAME = "campus_sessionid"
CSRF_COOKIE_NAME = "campus_csrftoken"

# Seconds; configure before starting the server. Activity never moves the fixed login deadline.
CAMPUS_LOGIN_MAX_AGE_SECONDS = int(os.environ.get("CAMPUS_LOGIN_MAX_AGE_SECONDS", 8 * 60 * 60))
CAMPUS_LOGIN_IDLE_TIMEOUT_SECONDS = int(os.environ.get("CAMPUS_LOGIN_IDLE_TIMEOUT_SECONDS", 30 * 60))
CAMPUS_LOGIN_WARNING_SECONDS = int(os.environ.get("CAMPUS_LOGIN_WARNING_SECONDS", 60))
CAMPUS_SESSION_ACTIVITY_WRITE_INTERVAL_SECONDS = int(os.environ.get("CAMPUS_SESSION_ACTIVITY_WRITE_INTERVAL_SECONDS", 15))
if min(CAMPUS_LOGIN_MAX_AGE_SECONDS, CAMPUS_LOGIN_IDLE_TIMEOUT_SECONDS,
       CAMPUS_LOGIN_WARNING_SECONDS, CAMPUS_SESSION_ACTIVITY_WRITE_INTERVAL_SECONDS) <= 0:
    raise ValueError("Campus session durations must be positive seconds")
SESSION_COOKIE_AGE = CAMPUS_LOGIN_MAX_AGE_SECONDS
CAMPUS_SESSION_CLEANUP_ENABLED = os.environ.get("CAMPUS_SESSION_CLEANUP_ENABLED", "1") == "1"
CAMPUS_SESSION_CLEANUP_TIME = os.environ.get("CAMPUS_SESSION_CLEANUP_TIME", "04:00")
CAMPUS_SESSION_CLEANUP_STATE = DATA_DIR / "var" / "session-cleanup.json"

LANGUAGE_CODE = "ko-kr"
TIME_ZONE = "Asia/Seoul"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

STATIC_URL = "/static/"
STATICFILES_DIRS = []
STATIC_ROOT = BASE_DIR / "staticfiles"

# The public cafeteria channel changes its profile photo to the current menu.
BOARD_MENU_SOURCE_URL = "https://pf.kakao.com/_xfWxfCxj"
BOARD_MENU_STORAGE_ROOT = DATA_DIR / "var" / "board-menu"
BOARD_MENU_UPDATE_TIME = "10:00"
BOARD_MENU_TIME_ZONE = "Asia/Seoul"

# Actual per-correct-answer rewards; shared by multiple-choice and fill-blank.
# Optional event cutoff, ISO-8601. A naive timestamp is Seoul local time.
LEARNING_CLOSE_AT = os.environ.get('LEARNING_CLOSE_AT', '')
LEARNING_POINTS_BY_DIFFICULTY = {
    'beginner': int(os.environ.get('LEARNING_POINTS_BEGINNER', '10')),
    'intermediate': int(os.environ.get('LEARNING_POINTS_INTERMEDIATE', '20')),
    'advanced': int(os.environ.get('LEARNING_POINTS_ADVANCED', '30')),
}
if any(not 0 <= amount < 2**63 for amount in LEARNING_POINTS_BY_DIFFICULTY.values()):
    raise ValueError('Learning rewards must be non-negative signed 64-bit integers')

# The local frontend forwards the original public scheme for CSRF origin checks.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Private messages are enabled explicitly for each environment.
CAMPUS_DM_ENABLED = os.environ.get("CAMPUS_DM_ENABLED", "1") == "1"

# 운영 슬롯을 준비한 환경에서만 광고 요청을 활성화한다.
ADS_ENABLED = os.environ.get("ADS_ENABLED", "0") == "1"
ADS_ROOFTOP_SLOT_ID = os.environ.get("ADS_ROOFTOP_SLOT_ID", "")
ADS_PORTAL_LEFT_SLOT_ID = os.environ.get("ADS_PORTAL_LEFT_SLOT_ID", "")
ADS_PORTAL_RIGHT_SLOT_ID = os.environ.get("ADS_PORTAL_RIGHT_SLOT_ID", "")

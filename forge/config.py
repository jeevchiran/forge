"""Configuration constants and defaults for Forge."""

# Event weights for relevance scoring
EVENT_WEIGHTS = {
    "edit": 10.0,
    "save": 8.0,
    "view": 3.0,
    "debug_hit": 15.0,
    "error": 5.0,
}

# Time decay half-lives in seconds
DECAY_HALF_LIFE = {
    "edit": 600,       # 10 minutes
    "save": 900,       # 15 minutes
    "view": 300,       # 5 minutes
    "debug_hit": 1200, # 20 minutes
    "error": 600,      # 10 minutes
}

# Classification thresholds
HOT_THRESHOLD = 15.0
WARM_THRESHOLD = 5.0

# Dependency scoring bonuses
IMPORTED_BY_BONUS = 1.5
IMPORTS_BONUS = 0.5

# Debug boost duration in seconds
DEBUG_BOOST_DURATION = 1200  # 20 minutes

# Token budget defaults
DEFAULT_MAX_TOKENS = 120_000
DEFAULT_RESERVED_TOKENS = 10_000
DEFAULT_HOT_ALLOCATION_PCT = 0.60
DEFAULT_WARM_ALLOCATION_PCT = 0.30
DEFAULT_COLD_ALLOCATION_PCT = 0.10

# Token estimation: characters per token by language
CHARS_PER_TOKEN = {
    "python": 3.8,
    "javascript": 3.5,
    "typescript": 3.5,
    "java": 3.5,
    "go": 3.7,
    "rust": 3.6,
    "c": 3.6,
    "cpp": 3.5,
    "csharp": 3.5,
    "markdown": 4.2,
    "json": 3.0,
    "yaml": 4.0,
    "html": 3.2,
    "css": 3.3,
    "sql": 3.8,
    "default": 3.8,
}

# File extension to language mapping
EXTENSION_TO_LANGUAGE = {
    ".py": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".jsx": "javascript",
    ".java": "java",
    ".go": "go",
    ".rs": "rust",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".cc": "cpp",
    ".cs": "csharp",
    ".md": "markdown",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".scss": "css",
    ".sql": "sql",
}

# Persistence
MAX_PERSISTED_EVENTS = 1000
EVENT_PRUNE_AGE_SECONDS = 86400  # 24 hours

# HTTP event listener
EVENT_LISTENER_HOST = "127.0.0.1"
EVENT_LISTENER_PORT = 0  # Ephemeral port

# Sidebar refresh interval
SIDEBAR_REFRESH_INTERVAL_MS = 5000

# Minimum tokens for partial file inclusion
MIN_PARTIAL_TOKENS = 500

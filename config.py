"""Configuration management for the application.

All values come from the environment (or a local .env — see .env.example).
No secrets or environment-specific hosts are hard-coded here.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# LLM Configuration (any OpenAI-compatible endpoint: OpenAI, GapGPT, AvalAI, ...)
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "gpt-5-nano")

# Database Configuration (PostgreSQL, read-only user recommended)
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "")
DB_USER = os.getenv("DB_USER", "")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
# Schema the agent reads from. Unqualified table names resolve here, and only
# this schema is exposed to the agent. Defaults to 'public'.
DB_SCHEMA = os.getenv("DB_SCHEMA", "public")

# Application Configuration
APP_HOST = os.getenv("APP_HOST", "0.0.0.0")
APP_PORT = int(os.getenv("APP_PORT", "8000"))
APP_RELOAD = os.getenv("APP_RELOAD", "false").lower() == "true"

# Document Search Configuration
DOCS_DIR = os.getenv("DOCS_DIR", "table-docs")

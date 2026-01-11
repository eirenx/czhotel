"""Database configuration module."""

import os
from dotenv import load_dotenv

load_dotenv()


class DatabaseConfig:
    """PostgreSQL/PostGIS database configuration."""

    def __init__(self):
        self.host = os.getenv("DB_HOST", "localhost")
        self.port = os.getenv("DB_PORT", "5432")
        self.database = os.getenv("DB_NAME", "geofabrik")
        self.user = os.getenv("DB_USER", "postgres")
        self.password = os.getenv("DB_PASSWORD", "")

    def get_connection_string(self):
        """Return database connection string."""
        return f"host={self.host} port={self.port} dbname={self.database} user={self.user} password={self.password}"

    def get_sqlalchemy_url(self):
        """Return SQLAlchemy connection URL."""
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"

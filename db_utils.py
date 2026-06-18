"""Database utilities for connecting to PostgreSQL and executing queries."""

import os
from typing import List, Dict, Any, Optional
import psycopg2
from psycopg2.extras import RealDictCursor
from contextlib import contextmanager
from dotenv import load_dotenv

load_dotenv()


class DatabaseConnection:
    """Manages PostgreSQL database connections."""
    
    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        database: Optional[str] = None,
        user: Optional[str] = None,
        password: Optional[str] = None
    ):
        self.host = host or os.getenv('DB_HOST', 'localhost')
        self.port = port or int(os.getenv('DB_PORT', '5432'))
        self.database = database or os.getenv('DB_NAME', '')
        self.user = user or os.getenv('DB_USER', '')
        self.password = password or os.getenv('DB_PASSWORD', '')
        # Only this schema is exposed to the agent (default 'public').
        self.schema = os.getenv('DB_SCHEMA', 'public')

    @contextmanager
    def get_connection(self):
        """Context manager for database connections."""
        conn = None
        try:
            conn = psycopg2.connect(
                host=self.host,
                port=self.port,
                database=self.database,
                user=self.user,
                password=self.password,
                cursor_factory=RealDictCursor,
                # Pin the search_path to the configured schema ONLY, so unqualified
                # table names always resolve there and the agent never reads another
                # schema's data. (information_schema / pg_catalog stay reachable via
                # explicit schema-qualified names, which is all introspection needs.)
                options=f'-c search_path={self.schema}'
            )
            yield conn
        finally:
            if conn:
                conn.close()
    
    def execute_query(self, query: str, params: Optional[tuple] = None) -> List[Dict[str, Any]]:
        """
        Execute a SQL query and return results as a list of dictionaries.
        
        Args:
            query: SQL query string
            params: Optional query parameters for parameterized queries
            
        Returns:
            List of dictionaries representing query results
            
        Raises:
            psycopg2.Error: If query execution fails
        """
        with self.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(query, params)
                
                # If it's a SELECT query, fetch results
                if cursor.description:
                    results = cursor.fetchall()
                    return [dict(row) for row in results]
                else:
                    # For INSERT, UPDATE, DELETE, etc.
                    conn.commit()
                    return [{"affected_rows": cursor.rowcount}]
    
    def test_connection(self) -> bool:
        """Test if database connection is working."""
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT 1")
                    return True
        except Exception as e:
            print(f"Connection test failed: {e}")
            return False
    
    def get_table_names(self) -> List[str]:
        """Get all table names in the configured schema (the only one exposed)."""
        query = """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = %s
        ORDER BY table_name;
        """
        results = self.execute_query(query, (self.schema,))
        return [row['table_name'] for row in results]

    def get_table_schema(self, table_name: str) -> List[Dict[str, Any]]:
        """Get schema information for a specific table."""
        query = """
        SELECT
            column_name,
            data_type,
            is_nullable,
            column_default
        FROM information_schema.columns
        WHERE table_schema = %s AND table_name = %s
        ORDER BY ordinal_position;
        """
        return self.execute_query(query, (self.schema, table_name))


# Global database instance
db = DatabaseConnection()

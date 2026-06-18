"""Tests for database utilities."""

import pytest
from db_utils import DatabaseConnection


def test_database_connection():
    """Test that we can connect to the database."""
    db = DatabaseConnection()
    assert db.test_connection(), "Failed to connect to database"


def test_get_table_names():
    """Test retrieving table names."""
    db = DatabaseConnection()
    tables = db.get_table_names()
    
    assert isinstance(tables, list), "Should return a list"
    assert len(tables) > 0, "Should have at least one table"
    assert 'actor' in tables, "Should contain 'actor' table"
    assert 'film' in tables, "Should contain 'film' table"


def test_get_table_schema():
    """Test retrieving table schema."""
    db = DatabaseConnection()
    schema = db.get_table_schema('actor')
    
    assert isinstance(schema, list), "Should return a list"
    assert len(schema) > 0, "Should have columns"
    
    # Check that we have expected columns
    column_names = [col['column_name'] for col in schema]
    assert 'actor_id' in column_names
    assert 'first_name' in column_names
    assert 'last_name' in column_names


def test_execute_query():
    """Test executing a simple query."""
    db = DatabaseConnection()
    results = db.execute_query("SELECT 1 as test_value")
    
    assert isinstance(results, list), "Should return a list"
    assert len(results) == 1, "Should return one row"
    assert results[0]['test_value'] == 1, "Should return correct value"


def test_query_with_limit():
    """Test querying with limit."""
    db = DatabaseConnection()
    results = db.execute_query("SELECT * FROM actor LIMIT 5")
    
    assert isinstance(results, list), "Should return a list"
    assert len(results) <= 5, "Should respect LIMIT"
    
    if len(results) > 0:
        assert 'actor_id' in results[0], "Should have actor_id column"
        assert 'first_name' in results[0], "Should have first_name column"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

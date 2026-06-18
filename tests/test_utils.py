"""Tests for utility functions."""

import pytest
from utils import validate_sql_query, format_query_results


def test_validate_sql_query_select():
    """Test that SELECT queries are allowed."""
    valid, msg = validate_sql_query("SELECT * FROM actor LIMIT 10")
    assert valid, "SELECT queries should be allowed"


def test_validate_sql_query_with():
    """Test that WITH (CTE) queries are allowed."""
    valid, msg = validate_sql_query("WITH cte AS (SELECT * FROM actor) SELECT * FROM cte")
    assert valid, "WITH queries should be allowed"


def test_validate_sql_query_dangerous():
    """Test that dangerous queries are blocked."""
    dangerous_queries = [
        "DROP TABLE actor",
        "DELETE FROM actor",
        "UPDATE actor SET first_name = 'Test'",
        "INSERT INTO actor VALUES (1, 'Test', 'User')",
        "TRUNCATE TABLE actor",
        "ALTER TABLE actor ADD COLUMN test VARCHAR(50)",
    ]
    
    for query in dangerous_queries:
        valid, msg = validate_sql_query(query)
        assert not valid, f"Should block dangerous query: {query}"
        assert msg, "Should provide error message"


def test_format_query_results():
    """Test formatting query results."""
    results = [
        {'id': 1, 'name': 'Alice'},
        {'id': 2, 'name': 'Bob'},
        {'id': 3, 'name': 'Charlie'},
    ]
    
    formatted = format_query_results(results)
    assert isinstance(formatted, str), "Should return a string"
    assert 'Alice' in formatted, "Should contain data"
    assert 'Bob' in formatted, "Should contain data"
    assert '3 rows' in formatted, "Should show row count"


def test_format_query_results_empty():
    """Test formatting empty results."""
    formatted = format_query_results([])
    assert 'No results' in formatted, "Should handle empty results"


def test_format_query_results_limit():
    """Test that formatting respects max_rows limit."""
    results = [{'id': i, 'value': f'row_{i}'} for i in range(50)]
    formatted = format_query_results(results, max_rows=10)
    
    assert '50 rows' in formatted, "Should show total count"
    assert 'showing 10' in formatted, "Should show limited count"
    assert '40 more rows' in formatted, "Should indicate truncation"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

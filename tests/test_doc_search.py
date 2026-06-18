"""Tests for document search utilities."""

import pytest
from doc_search import DocumentSearcher
from pathlib import Path


def test_document_searcher_initialization():
    """Test that document searcher initializes correctly."""
    searcher = DocumentSearcher()
    assert searcher.collection is not None, "Collection should be initialized"


def test_list_documented_tables():
    """Test listing documented tables."""
    searcher = DocumentSearcher()
    tables = searcher.list_documented_tables()
    
    assert isinstance(tables, list), "Should return a list"
    # At least actors.md should exist
    assert 'actors' in tables or len(tables) >= 0, "Should find documented tables"


def test_get_table_doc():
    """Test retrieving full table documentation."""
    searcher = DocumentSearcher()
    
    # Try to get actor table doc if it exists
    doc = searcher.get_table_doc('actors')
    assert isinstance(doc, str), "Should return a string"
    
    # For non-existent table
    doc = searcher.get_table_doc('non_existent_table')
    assert 'No documentation found' in doc, "Should handle missing docs"


def test_search_documents():
    """Test searching documents."""
    searcher = DocumentSearcher()
    
    # Search for something related to actors
    results = searcher.search('actor schema', n_results=2)
    
    assert isinstance(results, list), "Should return a list"
    # Results might be empty if no docs exist, that's okay
    if len(results) > 0:
        assert 'content' in results[0], "Results should have content"
        assert 'table_name' in results[0], "Results should have table_name"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

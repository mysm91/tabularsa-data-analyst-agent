"""Utility functions for the application."""

import json
from typing import Any, Dict, List
from pathlib import Path


def format_query_results(results: List[Dict[str, Any]], max_rows: int = 20) -> str:
    """Format query results for display."""
    if not results:
        return "No results found."
    
    total = len(results)
    displayed = min(total, max_rows)
    
    output = []
    output.append(f"Found {total} rows (showing {displayed}):\n")
    
    # Get column names
    if results:
        columns = list(results[0].keys())
        
        # Create header
        header = " | ".join(columns)
        separator = "-" * len(header)
        output.append(header)
        output.append(separator)
        
        # Add rows
        for row in results[:max_rows]:
            row_str = " | ".join(str(row.get(col, "")) for col in columns)
            output.append(row_str)
    
    if total > max_rows:
        output.append(f"\n... and {total - max_rows} more rows")
    
    return "\n".join(output)


def validate_sql_query(query: str) -> tuple[bool, str]:
    """
    Validate that a SQL query is safe to execute.
    
    Returns:
        (is_valid, error_message)
    """
    query_upper = query.strip().upper()
    
    # Allow SELECT and WITH (for CTEs)
    if not (query_upper.startswith('SELECT') or query_upper.startswith('WITH')):
        return False, "Only SELECT queries are allowed"
    
    # Disallow dangerous keywords
    dangerous_keywords = [
        'DROP', 'DELETE', 'TRUNCATE', 'INSERT', 'UPDATE',
        'ALTER', 'CREATE', 'GRANT', 'REVOKE'
    ]
    
    for keyword in dangerous_keywords:
        if keyword in query_upper:
            return False, f"Query contains disallowed keyword: {keyword}"
    
    return True, ""


def load_json_file(file_path: str) -> Dict[str, Any]:
    """Load JSON file safely."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        return {"error": f"Failed to load {file_path}: {e}"}


def save_json_file(data: Dict[str, Any], file_path: str) -> bool:
    """Save data to JSON file."""
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f"Failed to save {file_path}: {e}")
        return False


def get_project_root() -> Path:
    """Get the project root directory."""
    return Path(__file__).parent


def ensure_directory(path: str) -> Path:
    """Ensure a directory exists, create if it doesn't."""
    dir_path = Path(path)
    dir_path.mkdir(parents=True, exist_ok=True)
    return dir_path

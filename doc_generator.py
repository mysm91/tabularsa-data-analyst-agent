"""Documentation generator for database tables."""

import os
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime
from db_utils import db


class DocumentationGenerator:
    """Generate markdown documentation for database tables."""

    def __init__(self, output_dir: str = "table-docs"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)

    def generate_table_doc(self, table_name: str, include_sample_data: bool = True) -> str:
        """
        Generate comprehensive documentation for a table.

        Args:
            table_name: Name of the table to document
            include_sample_data: Whether to include sample rows

        Returns:
            Generated markdown documentation
        """
        doc_parts = []

        # Header
        doc_parts.append(f"## Table Documentation — `{table_name}`")
        doc_parts.append("")
        doc_parts.append(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        doc_parts.append("")

        # 1. Schema Information
        schema = self._get_schema_info(table_name)
        if schema:
            doc_parts.append("### Schema")
            doc_parts.append("")
            doc_parts.append("| Column | Type | Nullable | Default |")
            doc_parts.append("|--------|------|----------|---------|")

            for col in schema:
                nullable = "✓" if col['is_nullable'] == 'YES' else "✗"
                default = col['column_default'] or "—"
                doc_parts.append(
                    f"| `{col['column_name']}` | {col['data_type']} | {nullable} | {default} |"
                )
            doc_parts.append("")

        # 2. Constraints (Primary Keys, Foreign Keys, Indexes)
        constraints = self._get_constraints(table_name)
        if constraints:
            doc_parts.append("### Constraints")
            doc_parts.append("")
            for constraint_type, items in constraints.items():
                if items:
                    doc_parts.append(f"**{constraint_type}:**")
                    for item in items:
                        doc_parts.append(f"- {item}")
                    doc_parts.append("")

        # 3. Statistics
        stats = self._get_table_statistics(table_name)
        if stats:
            doc_parts.append("### Statistics")
            doc_parts.append("")
            doc_parts.append(f"- **Row count:** {stats.get('row_count', 'N/A'):,}")
            doc_parts.append(f"- **Table size:** {stats.get('table_size', 'N/A')}")
            doc_parts.append("")

        # 4. Sample Data
        if include_sample_data:
            sample = self._get_sample_data(table_name, limit=5)
            if sample:
                doc_parts.append("### Sample Data")
                doc_parts.append("")
                doc_parts.append("```json")
                import json
                doc_parts.append(json.dumps(sample, default=str, ensure_ascii=False, indent=2))
                doc_parts.append("```")
                doc_parts.append("")

        # 5. Relationships
        relationships = self._get_relationships(table_name)
        if relationships:
            doc_parts.append("### Relationships")
            doc_parts.append("")
            for rel in relationships:
                doc_parts.append(f"- {rel}")
            doc_parts.append("")

        return "\n".join(doc_parts)

    def _get_schema_info(self, table_name: str) -> List[Dict[str, Any]]:
        """Get schema information for a table."""
        try:
            return db.get_table_schema(table_name)
        except Exception as e:
            print(f"Error getting schema for {table_name}: {e}")
            return []

    def _get_constraints(self, table_name: str) -> Dict[str, List[str]]:
        """Get constraint information for a table."""
        try:
            query = """
            SELECT
                tc.constraint_type,
                tc.constraint_name,
                kcu.column_name,
                ccu.table_name AS foreign_table_name,
                ccu.column_name AS foreign_column_name
            FROM information_schema.table_constraints AS tc
            LEFT JOIN information_schema.key_column_usage AS kcu
                ON tc.constraint_name = kcu.constraint_name
                AND tc.table_schema = kcu.table_schema
            LEFT JOIN information_schema.constraint_column_usage AS ccu
                ON ccu.constraint_name = tc.constraint_name
                AND ccu.table_schema = tc.table_schema
            WHERE tc.table_name = %s AND tc.table_schema = %s
            ORDER BY tc.constraint_type, tc.constraint_name;
            """
            results = db.execute_query(query, (table_name, db.schema))

            constraints = {
                "Primary Keys": [],
                "Foreign Keys": [],
                "Unique Constraints": [],
                "Check Constraints": []
            }

            for row in results:
                constraint_type = row['constraint_type']
                constraint_name = row['constraint_name']
                column = row['column_name']

                if constraint_type == 'PRIMARY KEY':
                    constraints["Primary Keys"].append(f"`{column}` ({constraint_name})")
                elif constraint_type == 'FOREIGN KEY':
                    ref_table = row.get('foreign_table_name')
                    ref_column = row.get('foreign_column_name')
                    constraints["Foreign Keys"].append(
                        f"`{column}` → `{ref_table}.{ref_column}` ({constraint_name})"
                    )
                elif constraint_type == 'UNIQUE':
                    constraints["Unique Constraints"].append(f"`{column}` ({constraint_name})")
                elif constraint_type == 'CHECK':
                    constraints["Check Constraints"].append(f"{constraint_name}")

            return {k: v for k, v in constraints.items() if v}

        except Exception as e:
            print(f"Error getting constraints for {table_name}: {e}")
            return {}

    def _get_table_statistics(self, table_name: str) -> Dict[str, Any]:
        """Get statistics for a table."""
        try:
            # Row count
            count_query = f'SELECT COUNT(*) as count FROM "{table_name}"'
            count_result = db.execute_query(count_query)
            row_count = count_result[0]['count'] if count_result else 0

            # Table size
            size_query = """
            SELECT pg_size_pretty(pg_total_relation_size(%s)) as table_size
            """
            size_result = db.execute_query(size_query, (table_name,))
            table_size = size_result[0]['table_size'] if size_result else 'N/A'

            return {
                'row_count': row_count,
                'table_size': table_size
            }
        except Exception as e:
            print(f"Error getting statistics for {table_name}: {e}")
            return {}

    def _get_sample_data(self, table_name: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Get sample data from a table."""
        try:
            query = f'SELECT * FROM "{table_name}" LIMIT {limit}'
            return db.execute_query(query)
        except Exception as e:
            print(f"Error getting sample data for {table_name}: {e}")
            return []

    def _get_relationships(self, table_name: str) -> List[str]:
        """Get relationship information for a table."""
        try:
            # Outgoing foreign keys
            query_out = """
            SELECT
                kcu.column_name,
                ccu.table_name AS foreign_table_name,
                ccu.column_name AS foreign_column_name
            FROM information_schema.table_constraints AS tc
            JOIN information_schema.key_column_usage AS kcu
                ON tc.constraint_name = kcu.constraint_name
                AND tc.table_schema = kcu.table_schema
            JOIN information_schema.constraint_column_usage AS ccu
                ON ccu.constraint_name = tc.constraint_name
                AND ccu.table_schema = tc.table_schema
            WHERE tc.constraint_type = 'FOREIGN KEY'
                AND tc.table_name = %s
                AND tc.table_schema = %s;
            """

            # Incoming foreign keys
            query_in = """
            SELECT
                tc.table_name AS referencing_table,
                kcu.column_name AS referencing_column,
                ccu.column_name AS referenced_column
            FROM information_schema.table_constraints AS tc
            JOIN information_schema.key_column_usage AS kcu
                ON tc.constraint_name = kcu.constraint_name
                AND tc.table_schema = kcu.table_schema
            JOIN information_schema.constraint_column_usage AS ccu
                ON ccu.constraint_name = tc.constraint_name
                AND ccu.table_schema = tc.table_schema
            WHERE tc.constraint_type = 'FOREIGN KEY'
                AND ccu.table_name = %s
                AND tc.table_schema = %s;
            """

            relationships = []

            # Outgoing (this table references others)
            out_results = db.execute_query(query_out, (table_name, db.schema))
            for row in out_results:
                relationships.append(
                    f"**References:** `{row['foreign_table_name']}.{row['foreign_column_name']}` "
                    f"via `{row['column_name']}`"
                )

            # Incoming (other tables reference this)
            in_results = db.execute_query(query_in, (table_name, db.schema))
            for row in in_results:
                relationships.append(
                    f"**Referenced by:** `{row['referencing_table']}.{row['referencing_column']}` "
                    f"(via `{row['referenced_column']}`)"
                )

            return relationships

        except Exception as e:
            print(f"Error getting relationships for {table_name}: {e}")
            return []

    def save_table_doc(self, table_name: str, include_sample_data: bool = True) -> Path:
        """Generate and save documentation for a table."""
        doc_content = self.generate_table_doc(table_name, include_sample_data)

        output_path = self.output_dir / f"{table_name}.md"
        output_path.write_text(doc_content, encoding='utf-8')

        print(f"✓ Generated documentation: {output_path}")
        return output_path

    def generate_all_docs(self, include_sample_data: bool = True) -> List[Path]:
        """Generate documentation for all tables in the database."""
        try:
            tables = db.get_table_names()
            generated_files = []

            print(f"Generating documentation for {len(tables)} tables...")

            for table in tables:
                try:
                    path = self.save_table_doc(table, include_sample_data)
                    generated_files.append(path)
                except Exception as e:
                    print(f"✗ Failed to generate doc for {table}: {e}")

            print(f"\n✓ Successfully generated {len(generated_files)} documentation files")
            return generated_files

        except Exception as e:
            print(f"Error generating documentation: {e}")
            return []


# CLI interface
if __name__ == "__main__":
    import sys

    generator = DocumentationGenerator()

    if len(sys.argv) > 1:
        if sys.argv[1] == "--all":
            generator.generate_all_docs()
        else:
            table_name = sys.argv[1]
            generator.save_table_doc(table_name)
    else:
        print("Usage:")
        print("  python doc_generator.py <table_name>  # Generate doc for one table")
        print("  python doc_generator.py --all         # Generate docs for all tables")

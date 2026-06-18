"""Document search utilities for table documentation using RAG."""

import os
from typing import List, Dict, Any
from pathlib import Path
import chromadb
from chromadb.config import Settings


class DocumentSearcher:
    """Handles semantic search over table documentation using ChromaDB."""

    def __init__(self, docs_dir: str = "table-docs"):
        self.docs_dir = Path(docs_dir)
        self.client = chromadb.Client(Settings(
            anonymized_telemetry=False,
            allow_reset=True
        ))
        self.collection_name = "table_docs"
        self.collection = None
        # self.encoder = SentenceTransformer('all-MiniLM-L6-v2')

        # Initialize or load collection
        self._initialize_collection()

    def _initialize_collection(self):
        """Initialize or get existing collection."""
        try:
            self.collection = self.client.get_collection(name=self.collection_name)
        except:
            self.collection = self.client.create_collection(
                name=self.collection_name,
                metadata={"description": "Table documentation for Tabularsa database"}
            )
            # Load documents if collection is new
            self._load_documents()

    def _load_documents(self):
        """Load all markdown documents from the docs directory."""
        if not self.docs_dir.exists():
            print(f"Warning: {self.docs_dir} does not exist")
            return

        documents = []
        metadatas = []
        ids = []

        for doc_file in self.docs_dir.glob("*.md"):
            if doc_file.name == "README.md":
                continue

            content = doc_file.read_text(encoding='utf-8')
            if not content.strip():
                continue

            # Split document into sections (by headers)
            sections = self._split_into_sections(content, doc_file.stem)

            for idx, (section_title, section_content) in enumerate(sections):
                doc_id = f"{doc_file.stem}_section_{idx}"
                documents.append(section_content)
                metadatas.append({
                    "table_name": doc_file.stem,
                    "section": section_title,
                    "file": str(doc_file.name)
                })
                ids.append(doc_id)

        if documents:
            self.collection.add(
                documents=documents,
                metadatas=metadatas,
                ids=ids
            )
            print(f"Loaded {len(documents)} document sections")

    def _split_into_sections(self, content: str, table_name: str) -> List[tuple]:
        """Split markdown content into sections by headers."""
        sections = []
        current_section = ""
        current_title = f"{table_name}_overview"

        for line in content.split('\n'):
            if line.startswith('##'):
                # Save previous section
                if current_section.strip():
                    sections.append((current_title, current_section.strip()))
                # Start new section
                current_title = line.strip('# ').strip()
                current_section = line + '\n'
            else:
                current_section += line + '\n'

        # Add last section
        if current_section.strip():
            sections.append((current_title, current_section.strip()))

        return sections if sections else [(table_name, content)]

    def search(self, query: str, n_results: int = 3) -> List[Dict[str, Any]]:
        """
        Search for relevant documentation sections.

        Args:
            query: Search query
            n_results: Number of results to return

        Returns:
            List of dictionaries with 'content', 'table_name', 'section', 'score'
        """
        if not self.collection:
            return []

        results = self.collection.query(
            query_texts=[query],
            n_results=n_results
        )

        if not results['documents'] or not results['documents'][0]:
            return []

        formatted_results = []
        for idx, doc in enumerate(results['documents'][0]):
            formatted_results.append({
                'content': doc,
                'table_name': results['metadatas'][0][idx].get('table_name', 'unknown'),
                'section': results['metadatas'][0][idx].get('section', 'unknown'),
                'file': results['metadatas'][0][idx].get('file', 'unknown'),
                'distance': results['distances'][0][idx] if 'distances' in results else 0
            })

        return formatted_results

    def get_table_doc(self, table_name: str) -> str:
        """Get full documentation for a specific table."""
        doc_path = self.docs_dir / f"{table_name}.md"
        if doc_path.exists():
            return doc_path.read_text(encoding='utf-8')
        return f"No documentation found for table: {table_name}"

    def list_documented_tables(self) -> List[str]:
        """Get list of tables that have documentation."""
        if not self.docs_dir.exists():
            return []
        return [f.stem for f in self.docs_dir.glob("*.md") if f.name != "README.md"]

    def refresh_documents(self):
        """Reload all documents from disk."""
        self.client.delete_collection(name=self.collection_name)
        self._initialize_collection()


# Global document searcher instance
doc_searcher = DocumentSearcher()

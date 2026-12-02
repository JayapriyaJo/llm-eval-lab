"""Find the help pages most relevant to a question, using TF-IDF.

TF-IDF gives each word in a page a weight: high if the word appears often in
that page (term frequency) but rarely across all pages (inverse document
frequency). Each page becomes a vector of these weights. We turn the question
into a vector the same way and rank pages by cosine similarity: 1.0 means the
same direction (very similar), 0.0 means no words in common.
"""

from dataclasses import dataclass
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


@dataclass(frozen=True)
class Document:
    doc_id: str  # file name, e.g. "password-reset.md" - this is what we cite as a source
    title: str   # the first "# " heading in the file
    text: str    # the full Markdown content


def load_documents(docs_dir: Path) -> list[Document]:
    """Load every .md file in docs_dir, sorted by name so results are repeatable."""
    documents = []
    for path in sorted(docs_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        title = next(
            (line[2:].strip() for line in text.splitlines() if line.startswith("# ")),
            path.stem,
        )
        documents.append(Document(doc_id=path.name, title=title, text=text))
    return documents


class Retriever:
    def __init__(self, documents: list[Document]):
        if not documents:
            raise ValueError("No documents to search - is data/docs/ empty?")
        self.documents = documents
        # stop_words="english" ignores filler words like "the", "how", "my".
        self.vectorizer = TfidfVectorizer(stop_words="english")
        # fit_transform learns the vocabulary and builds one vector per page (done once).
        self.doc_vectors = self.vectorizer.fit_transform(d.text for d in documents)

    def search(self, query: str, k: int = 3) -> list[tuple[Document, float]]:
        """Return the k most similar pages as (document, score), best first."""
        query_vector = self.vectorizer.transform([query])
        scores = cosine_similarity(query_vector, self.doc_vectors)[0]
        # Sort page indexes by score, highest first; ties keep file-name order.
        ranked = sorted(range(len(scores)), key=lambda i: -scores[i])
        return [(self.documents[i], float(scores[i])) for i in ranked[:k]]


from search.semantic_search_service import search_document_content


QUERIES = [
    "Factors influencing teenage exercise habits",
    "Machine learning applications in healthcare",
]


for query in QUERIES:
    print("\n" + "=" * 100)
    print(f"QUERY: {query}")
    print("=" * 100)

    results = search_document_content(
        query=query,
        chunk_limit=50,
        table_limit=20,
        candidate_limit=250,
    )

    print("\nTOP RETRIEVED CHUNKS")
    print("-" * 100)

    for index, chunk in enumerate(results["chunks"][:20], start=1):
        print(f"\n#{index}")
        print(f"Paper: {chunk.get('title')}")
        print(f"Section: {chunk.get('section_title')}")
        print(f"Similarity: {chunk.get('similarity_score')}")
        print(f"Cosine distance: {chunk.get('cosine_distance')}")
        print(f"Lexical score: {chunk.get('lexical_score')}")
        print(f"Lexical matches: {chunk.get('lexical_match_count')}")
        print(f"Lexical coverage: {chunk.get('lexical_coverage')}")
        print(f"Semantic rank: {chunk.get('semantic_rank')}")
        print(f"Lexical rank: {chunk.get('lexical_rank')}")
        print(f"Hybrid score: {chunk.get('hybrid_score')}")
        print(f"Hybrid rank: {chunk.get('hybrid_rank')}")
        print(f"Content: {(chunk.get('content') or '')[:500]}")

    print("\nTOP RETRIEVED TABLES")
    print("-" * 100)

    for index, table in enumerate(results["tables"][:20], start=1):
        print(f"\n#{index}")
        print(f"Paper: {table.get('title')}")
        print(f"Table title: {table.get('table_title')}")
        print(f"Section: {table.get('section_title')}")
        print(f"Similarity: {table.get('similarity_score')}")
        print(f"Cosine distance: {table.get('cosine_distance')}")
        print(f"Headers: {table.get('column_headers')}")
        print(f"Table content: {(table.get('table_text') or '')[:500]}")

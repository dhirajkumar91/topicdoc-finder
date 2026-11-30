
from chunking.text_chunker import (
    split_into_sections,
    chunk_sections,
)

pages = [
    {
        "page_number": 1,
        "text": (
            "Introduction\n"
            "This is introductory content on page one. "
            "It explains the background of the research."
        ),
    },
    {
        "page_number": 2,
        "text": (
            "The research continues on page two. "
            "This page contains additional introductory information."
        ),
    },
    {
        "page_number": 3,
        "text": (
            "Results\n"
            "The first result appears on page three. "
            "This section discusses the experimental findings."
        ),
    },
]

headings = [
    {"text": "Introduction"},
    {"text": "Results"},
]

sections = split_into_sections(pages, headings)

chunks = chunk_sections(
    sections,
    chunk_size=100,
    overlap=20,
)

for chunk in chunks:
    print("\n------------------------")
    print("Chunk:", chunk["chunk_index"])
    print("Section:", chunk["section_title"])
    print("Page range:", chunk["page_start"], "-", chunk["page_end"])
    print("Source pages:", chunk["source_pages"])
    print("Content offsets:", chunk["content_start"], "-", chunk["content_end"])
    print("Content:", chunk["content"])

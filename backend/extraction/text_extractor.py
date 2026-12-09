
"""
PDF Research Paper Analyzer
Uses Groq API instead of OpenAI API.

Input:
    downloads/sample.pdf

Output:
    extracted_data/text/summary.txt

Install:
    python -m pip install --upgrade pymupdf groq
"""

import os
import re
import json
import time
import logging
from pathlib import Path
from unittest import result

import pymupdf
from groq import Groq
from groq import (
    RateLimitError,
    APIConnectionError,
    APITimeoutError,
    APIStatusError,
)


# ============================================================
# 1. CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

PDF_PATH = BASE_DIR / "downloads" / "sample.pdf"

OUTPUT_DIR = BASE_DIR / "extracted_data" / "text"
SUMMARY_FILE = OUTPUT_DIR / "summary.txt"

# Current Groq model. Check Groq's model page if this changes.
MODEL_NAME = "openai/gpt-oss-20b"

# Chunk size is measured in characters, not tokens.
CHUNK_SIZE = 4000
CHUNK_OVERLAP = 300

# Number of chunk analyses combined in one consolidation request.
CONSOLIDATION_BATCH_SIZE = 2

MAX_RETRIES = 3
REQUEST_DELAY = 30

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s"
)

logger = logging.getLogger(__name__)


# ============================================================
# 2. INITIALIZE GROQ CLIENT
# ============================================================

def create_client():

    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise EnvironmentError(
            "\nGROQ_API_KEY is not set.\n"
            "Set it in PowerShell using:\n"
            '$env:GROQ_API_KEY="YOUR_GROQ_API_KEY"\n'
        )

    return Groq(
        api_key=api_key,
        max_retries=0,
        timeout=120.0
    )


client = create_client()


# ============================================================
# 3. EXTRACT TEXT FROM PDF
# ============================================================

def extract_pdf_text(pdf_path):

    if not pdf_path.exists():
        raise FileNotFoundError(
            f"PDF file not found: {pdf_path}\n"
            "Place your PDF inside the downloads folder "
            "or update PDF_PATH."
        )

    logger.info("Opening PDF: %s", pdf_path.name)

    document = pymupdf.open(str(pdf_path))

    pages = []
    total_pages = len(document)

    for page_number, page in enumerate(document, start=1):

        page_text = page.get_text("text")

        page_text = re.sub(
            r"[ \t]+",
            " ",
            page_text
        )

        page_text = re.sub(
            r"\n{3,}",
            "\n\n",
            page_text
        )

        page_text = page_text.strip()

        if page_text:
            pages.append(
                f"\n[PDF PAGE {page_number}]\n{page_text}"
            )

        logger.info(
            "Extracted page %s/%s",
            page_number,
            total_pages
        )

    document.close()

    full_text = "\n".join(pages).strip()

    if len(full_text) < 100:
        raise ValueError(
            "Very little text was extracted from this PDF. "
            "It may be scanned or image-based. "
            "OCR support is not included in this version."
        )

    logger.info(
        "Text extraction completed. Characters: %s",
        len(full_text)
    )

    return full_text, total_pages


# ============================================================
# 4. SPLIT DOCUMENT INTO OVERLAPPING CHUNKS
# ============================================================

def create_chunks(text):

    chunks = []

    start = 0
    text_length = len(text)

    while start < text_length:

        end = min(
            start + CHUNK_SIZE,
            text_length
        )

        # Try to end at a paragraph boundary.
        if end < text_length:

            boundary = text.rfind(
                "\n\n",
                start,
                end
            )

            if boundary > start + CHUNK_SIZE // 2:
                end = boundary

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= text_length:
            break

        start = max(
            end - CHUNK_OVERLAP,
            start + 1
        )

    logger.info(
        "Document divided into %s chunks",
        len(chunks)
    )

    return chunks


# ============================================================
# 5. GROQ API REQUEST WITH ERROR HANDLING
# ============================================================



def ask_groq(system_prompt, user_prompt, max_tokens=3000):

    for attempt in range(MAX_RETRIES + 1):

        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,

                messages=[
                    {
                        "role": "system",
                        "content": system_prompt
                    },
                    {
                        "role": "user",
                        "content": user_prompt
                    }
                ],

                response_format={
                    "type": "json_object"
                },

                max_completion_tokens=max_tokens,

                reasoning_effort="low",

                temperature=0.1
            )

            choice = response.choices[0]
            content = choice.message.content

            # 1. Check whether response was truncated
            if choice.finish_reason == "length":
                raise RuntimeError(
                    "AI response was cut off because the "
                    "completion token limit was reached. "
                    "Increase max_tokens or reduce prompt size."
                )

            # 2. Check for empty response
            if not content:
                raise ValueError(
                    "Groq returned an empty response."
                )

            # 3. Parse JSON
            result = json.loads(content)

            # 4. Validate JSON type
            if not isinstance(result, dict):
                raise ValueError(
                    f"Expected JSON object, received "
                    f"{type(result).__name__}"
                )

            return result

        except RateLimitError as error:

            if attempt >= MAX_RETRIES:
                raise RuntimeError(
                    "Groq usage limit reached after retries. "
                    "Check your model usage and quota at "
                    "https://console.groq.com/settings/limits"
                ) from error

            wait_time = 60 * (attempt + 1)

            try:
                retry_after = error.response.headers.get(
                    "retry-after"
                )

                if retry_after:
                    wait_time = max(
                        wait_time,
                        int(float(retry_after))
                    )

            except (AttributeError, TypeError, ValueError):
                pass

            print(
                f"\nGroq rate limit reached."
                f"\nWaiting {wait_time} seconds before retry..."
            )

            time.sleep(wait_time)

        except (APIConnectionError, APITimeoutError) as error:

            if attempt >= MAX_RETRIES:
                raise RuntimeError(
                    "Groq connection failed. Check your internet."
                ) from error

            time.sleep(10 * (attempt + 1))

        except (json.JSONDecodeError, ValueError) as error:

            if attempt >= MAX_RETRIES:
                raise RuntimeError(
                    f"Groq returned invalid or unexpected JSON: {error}"
                ) from error

            print(
                f"Invalid JSON response. Retrying "
                f"({attempt + 1}/{MAX_RETRIES})..."
            )

            time.sleep(5)

        except RuntimeError as error:

            if attempt >= MAX_RETRIES:
                raise

            print(f"{error} Retrying...")
            time.sleep(5)

    raise RuntimeError("Groq request failed.")


# ============================================================
# 6. ANALYZE EACH DOCUMENT CHUNK
# ============================================================

def analyze_chunk(chunk, chunk_number, total_chunks):

    print(f"\nProcessing chunk {chunk_number}/{total_chunks}")

    logger.info(
        "AI analyzing chunk %s/%s",
        chunk_number,
        total_chunks
    )

    
    system_prompt = """
You are an expert academic research paper analyst.

Analyze the supplied part of a research paper carefully.

Your objective is to identify meaningful research information
and explain it in sufficient detail.

ANALYSIS REQUIREMENTS:

1. Identify the actual work performed by the researchers.
2. Understand the context of paragraphs instead of relying
   only on keywords or section headings.
3. Identify information even when it is indirectly explained.
4. Preserve important technical details, approaches and methods.
5. Distinguish the current research from previously published work.
6. Identify proposed techniques and explain their purpose.
7. Capture experiments, comparisons and evaluation methods.
8. Preserve actual numerical results and performance metrics.
9. Identify limitations and unresolved research problems.
10. Do not invent information or experimental results.
11. Do not include PDF page numbers or line references.
12. Avoid repeating the same information.

DETAIL LEVEL:

- Provide up to 3 important findings per category.
- Explain each finding in approximately 40-60 words.
- Include technical details wherever relevant.
- Explain what was done, how it was done and why it matters.
- Do not produce extremely short or generic statements.
- Keep evidence concise and do not include page references.
- Clearly classify findings as explicit or inferred.

Return valid JSON only:

{
  "findings": {
    "background": [],
    "research_problem": [],
    "objectives": [],
    "existing_research": [],
    "innovation_novelty": [],
    "methodology": [],
    "implementation": [],
    "results_achievements": [],
    "key_contributions": [],
    "limitations_challenges": [],
    "research_gaps": [],
    "future_scope": [],
    "important_numerical_results": [],
    "other_relevant_findings": []
  }
}

Each finding should follow this structure:

{
  "finding": "Detailed explanation of the finding",
  "evidence": "Short supporting information",
  "type": "explicit or inferred"
}

Use empty arrays only when no relevant information is
available in the supplied text.
"""

    user_prompt = f"""
Analyze this part of the research paper.

CHUNK NUMBER: {chunk_number}

DOCUMENT TEXT:

{chunk}
"""

    result = ask_groq(
        system_prompt,
        user_prompt,
        max_tokens=3000
    )

    return result.get("findings", {})


# ============================================================
# 7. ANALYZE COMPLETE DOCUMENT
# ============================================================

def analyze_document(chunks):

    all_findings = []

    for index, chunk in enumerate(chunks, start=1):

        findings = analyze_chunk(
            chunk,
            index,
            len(chunks)
        )

        all_findings.append(findings)

        # Avoid sending requests too quickly.
        if index < len(chunks):
            time.sleep(REQUEST_DELAY )

    return all_findings


# ============================================================
# 8. CONSOLIDATE FINDINGS
# ============================================================

def consolidate_batch(findings_batch, batch_number):
    print(f"\nConsolidating batch {batch_number}")
    logger.info(
        "Consolidating findings batch %s",
        batch_number
    )

    # Remove empty findings before sending them to Groq
    valid_findings = []

    for item in findings_batch:
        if isinstance(item, dict) and any(
            value for value in item.values()
        ):
            valid_findings.append(item)

    if not valid_findings:
        logger.warning(
            "Batch %s contains no useful findings. Skipping.",
             batch_number
        )
        return {}
    
    system_prompt = """
You are an academic research analyst.

You are given findings collected from different parts
of the same research paper.

Your task is to consolidate these findings without
losing important research information.

INSTRUCTIONS:

1. Combine duplicate findings.
2. Preserve different technical contributions.
3. Maintain important details about proposed approaches.
4. Preserve methodology, implementation and experiments.
5. Retain numerical results and performance comparisons.
6. Combine related findings into meaningful explanations.
7. Preserve the distinction between explicit facts and inference.
8. Do not invent missing information.
9. Do not include page numbers.
10. Do not oversimplify detailed research findings.
11. Do not return an empty JSON array as the response.
12. The top-level JSON response MUST be an object.
13. Always include the key "findings".
14. If there is no useful information, return an empty object
    under "findings", not an empty array.
15. Return valid JSON only. Do not include Markdown or explanations.

DETAIL LEVEL:

- This is an intermediate consolidation stage.
- Keep each finding approximately 20-35 words.
- Preserve important technical details and numerical results.
- Combine genuinely duplicate findings.
- Preserve distinct research contributions.
- Do not repeat the same information.
- Include only relevant findings in each category.
- Do not generate unnecessary explanations.
- Do not invent missing information.

OUTPUT LIMITS:

1. Return no more than 2 important findings per category.
2. Each finding should be concise but informative.
3. Preserve important numerical results and comparisons.
4. Do not create empty explanatory paragraphs.
5. Always return the complete required JSON structure.
6. Never stop in the middle of a JSON response.

REQUIRED JSON STRUCTURE:

{
    "findings": {
        "background": [],
        "research_problem": [],
        "objectives": [],
        "existing_research": [],
        "innovation": [],
        "methodology": [],
        "implementation": [],
        "results": [],
        "contributions": [],
        "limitations": [],
        "research_gaps": [],
        "future_scope": [],
        "numerical_results": [],
        "conclusion": []
    }
}
"""


    


    user_prompt = f"""
Consolidate these findings from one research paper:

{json.dumps(valid_findings, ensure_ascii=False)}
"""

    result = ask_groq(
        system_prompt,
        user_prompt,
        max_tokens=3000
    )

    # Validate the findings structure
    if not isinstance(result, dict):
        raise ValueError(
            "Consolidation response must be a JSON object."
        )

    if "findings" not in result:
        raise ValueError(
            "Consolidation response is missing the 'findings' key."
        )

    findings = result["findings"]

    if not isinstance(findings, dict):
        raise ValueError(
            "The 'findings' value must be a JSON object."
        )

    return findings


def consolidate_findings(all_findings):

    batches = []

    for start in range(
        0,
        len(all_findings),
        CONSOLIDATION_BATCH_SIZE
    ):

        batch = all_findings[
            start:start + CONSOLIDATION_BATCH_SIZE
        ]

        batches.append(
            consolidate_batch(
                batch,
                len(batches) + 1
            )
        )

        time.sleep(REQUEST_DELAY)

    # If several consolidated batches remain, consolidate again.
    while len(batches) > 1:

        next_batches = []

        for start in range(
            0,
            len(batches),
            CONSOLIDATION_BATCH_SIZE
        ):

            current_batch = batches[
                start:start + CONSOLIDATION_BATCH_SIZE
            ]

            next_batches.append(
                consolidate_batch(
                    current_batch,
                    len(next_batches) + 1
                )
            )

            time.sleep(REQUEST_DELAY)

        batches = next_batches

    return batches[0] if batches else {}


# ============================================================
# 9. GENERATE FINAL RESEARCH ANALYSIS
# ============================================================

def generate_final_analysis(findings, pdf_name, total_pages):
    print("\nGenerating final research analysis...")
    logger.info("Generating final research analysis...")

    
    
    system_prompt = """
You are an expert academic researcher and research paper evaluator.

Prepare a moderately detailed, comprehensive and meaningful
analysis of the complete research paper using the supplied
consolidated findings.

The report should explain the actual research performed
rather than simply summarize the abstract.

DETAIL LEVEL:

Write approximately 4-6 meaningful sentences for each
major section wherever the available information supports it.

For list-based sections, provide 2-4 detailed points where
sufficient information is available.

Each point should generally contain 40-70 words.

Do not artificially repeat information to increase length.

REQUIRED ANALYSIS:

1. BACKGROUND AND OVERVIEW
Explain the research domain, background, existing situation
and why the topic is important.

2. RESEARCH PROBLEM
Explain the specific problem addressed by the researchers,
why it exists and what challenges make it difficult.

3. RESEARCH OBJECTIVES
Explain the major goals of the study and what the researchers
intended to achieve.

4. EXISTING RESEARCH AND RELATED WORK
Discuss the previous approaches, techniques and methods
mentioned in the paper. Explain their limitations and how
they relate to the current study.

5. INNOVATION AND NOVELTY
Explain what is new in the proposed research, how it differs
from previous approaches and what improvement it attempts
to introduce.

6. RESEARCH METHODOLOGY
Explain the complete research process, techniques,
algorithms, models, datasets and procedures used.
Describe the important stages in their correct sequence.

7. IMPLEMENTATION AND EXPERIMENTAL SETUP
Explain how the proposed approach was implemented,
which tools or technologies were used and how the
experiments or evaluation were conducted.

8. RESULTS AND ACHIEVEMENTS
Explain the actual outcomes of the research, experimental
observations, comparisons and reported performance metrics.
Include numerical results and explain their significance.

9. KEY CONTRIBUTIONS
Explain the important technical, practical or theoretical
contributions made by the research.

10. LIMITATIONS AND CHALLENGES
Identify the weaknesses, constraints and challenges of
the proposed approach. Distinguish limitations of the
current study from limitations of previous studies.

11. RESEARCH GAPS
Explain which problems remain unresolved or insufficiently
investigated based on the paper's discussion and findings.

12. FUTURE SCOPE
Describe the improvements and further research directions
suggested by the authors or reasonably supported by the study.

13. CONCLUSION
Explain the overall outcome, significance and effectiveness
of the research.

14. OVERALL RESEARCH ASSESSMENT
Provide a balanced evaluation of the work, its strengths,
contributions and remaining challenges.

IMPORTANT RULES:

- Analyse information from all supplied document sections.
- Identify information even if it is not under a specific heading.
- Connect related findings across different sections.
- Distinguish explicit information from contextual inference.
- Do not invent methods, technologies, experiments or results.
- Do not create numerical values that are not reported.
- Do not claim that an approach is novel without supporting
  information from the paper.
- Do not confuse limitations, research gaps and future scope.
- Do not include PDF page numbers, line numbers or evidence
  references in the final report.
- Avoid generic statements and unnecessary repetition.
- If information is partially available, explain what can
  reasonably be understood from the paper.
- If information is genuinely unavailable, explain this briefly
  rather than repeatedly writing a generic missing-information message.

RETURN VALID JSON ONLY.

Use this structure:

{
  "background": "",
  "research_problem": "",
  "objectives": [],
  "existing_research": [],
  "innovation_novelty": [],
  "methodology": [],
  "implementation": [],
  "results_achievements": [],
  "key_contributions": [],
  "limitations_challenges": [],
  "research_gaps": [],
  "future_scope": [],
  "important_numerical_results": [],
  "conclusion": "",
  "overall_assessment": ""
}

For list sections, use:

{
  "point": "Detailed explanation of the research finding",
  "type": "explicit or inferred"
}

Each point should be sufficiently detailed and informative.

Always return a complete, valid JSON object.
"""


    user_prompt = f"""
Prepare the final analysis of this research paper.

PDF NAME: {pdf_name}
TOTAL PDF PAGES: {total_pages}

CONSOLIDATED FINDINGS:

{json.dumps(findings, ensure_ascii=False)}
"""

    return ask_groq(
        system_prompt,
        user_prompt,
        max_tokens=4000
    )


# ============================================================
# 10. FORMAT FINAL SUMMARY
# ============================================================



def format_item(item):

    if isinstance(item, str):
        return f"- {item.strip()}"

    if not isinstance(item, dict):
        return f"- {str(item)}"

    point = item.get(
        "point",
        item.get("finding", "")
    )

    finding_type = item.get("type", "")

    output = f"- {point.strip()}"

    if finding_type == "inferred":
        output += " (Contextual inference)"

    return output


def format_section(title, content):

    lines = [
        "",
        title.upper(),
        ""
    ]

    if isinstance(content, list):

        if not content:
            lines.append(
                "The available research findings do not "
                "provide sufficient information for a detailed "
                "conclusion in this area."
            )

        else:
            for item in content:
                lines.append(format_item(item))
                lines.append("")

    elif isinstance(content, str):

        if content.strip():
            lines.append(content.strip())
        else:
            lines.append(
                "The available research findings do not "
                "provide sufficient information for a detailed "
                "explanation in this area."
            )

    else:
        lines.append(
            "The available research findings are insufficient "
            "to explain this aspect of the study."
        )

    return "\n".join(lines)


def format_summary(analysis, pdf_name, total_pages):

    summary = []

    summary.append("RESEARCH PAPER ANALYSIS REPORT")
    summary.append("=" * 35)

    summary.append(f"\nResearch Paper: {pdf_name}")

    sections = [
        ("Background and Overview", "background"),
        ("Research Problem", "research_problem"),
        ("Research Objectives", "objectives"),
        ("Existing Research and Related Work", "existing_research"),
        ("Innovation and Novelty", "innovation_novelty"),
        ("Research Methodology", "methodology"),
        ("Implementation and Experimental Setup", "implementation"),
        ("Results and Achievements", "results_achievements"),
        ("Key Contributions", "key_contributions"),
        ("Limitations and Challenges", "limitations_challenges"),
        ("Research Gaps", "research_gaps"),
        ("Future Scope", "future_scope"),
        ("Important Numerical Results", "important_numerical_results"),
        ("Conclusion", "conclusion"),
        ("Overall Research Assessment", "overall_assessment")
    ]

    for title, key in sections:

        summary.append(
            format_section(
                title,
                analysis.get(key, [])
            )
        )

    summary.append("\nEND OF REPORT")

    return "\n".join(summary)


# ============================================================
# 11. SAVE SUMMARY
# ============================================================

def save_summary(summary):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        SUMMARY_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        file.write(summary)

    logger.info(
        "Summary saved successfully: %s",
        SUMMARY_FILE
    )


# ============================================================
# 12. MAIN FUNCTION
# ============================================================

def main():

    print("\n" + "=" * 65)
    print("       PDF RESEARCH PAPER ANALYZER")
    print("              POWERED BY GROQ")
    print("=" * 65)

    try:

        # Step 1: Extract PDF text.
        full_text, total_pages = extract_pdf_text(
            PDF_PATH
        )

        # Step 2: Divide the document into chunks.
        chunks = create_chunks(full_text)

        if not chunks:
            raise ValueError(
                "No readable text chunks were created."
            )

        # Step 3: Analyze each chunk using the LLM.
        all_findings = analyze_document(chunks)

        # Step 4: Consolidate findings from the whole PDF.
        consolidated = consolidate_findings(
            all_findings
        )

        # Step 5: Generate final structured analysis.
        final_analysis = generate_final_analysis(
            consolidated,
            PDF_PATH.name,
            total_pages
        )

        # Step 6: Format report.
        summary = format_summary(
            final_analysis,
            PDF_PATH.name,
            total_pages
        )

        # Step 7: Save only the summary.
        save_summary(summary)

        print("\n" + "=" * 65)
        print("ANALYSIS COMPLETED SUCCESSFULLY")
        print("=" * 65)

        print(f"\nPDF: {PDF_PATH.name}")
        print(f"Pages: {total_pages}")
        print(f"Chunks analyzed: {len(chunks)}")
        print(f"\nSummary saved at:\n{SUMMARY_FILE}")

    except Exception as error:

        logger.error("%s", error)

        print("\nANALYSIS FAILED")
        print("Error:", error)


if __name__ == "__main__":
    main()

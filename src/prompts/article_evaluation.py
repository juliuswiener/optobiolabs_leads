from __future__ import annotations

from pydantic import BaseModel, Field


class ArticleRelevanceEvaluation(BaseModel):
    """Represents the extracted relevance data points for an article."""

    is_direct_application: bool = Field(
        ...,
        description="True if the topic is a core method or primary subject of the article; otherwise false.",
    )
    mentions_topic: bool = Field(
        ...,
        description="True if the topic or related keywords are mentioned anywhere in the text; otherwise false.",
    )
    primary_field_is_related: bool = Field(
        ...,
        description="True if the article's main field is closely related to the topic even if it doesn't use it directly; otherwise false.",
    )
    mentions_mesh_heading: bool = Field(
        ...,
        description="True if the topic or related terms are present in the MeSH headings; otherwise false.",
    )
    relevance_reasoning: str = Field(
        ...,
        description="A brief (1-2 sentence) explanation of the article's relevance.",
    )


def build_prompt(
    topic: str,
    title: str,
    abstract: str,
    tldr: str = "",
    openalex_topics: str = "",
    openalex_primary_topic: str = "",
    openalex_concepts: str = "",
    mesh_headings: str = "",
    article_type: str = "",
) -> str:
    """
    Builds a prompt for the LLM to extract structured relevance data from an article.
    """
    # Build enriched input section
    input_data = f"""**Input Data:**
* Topic: "{topic}"
* Article Title: "{title}"
* Article Abstract: "{abstract}\""""

    if tldr:
        input_data += f"""
* TLDR (Short Summary): "{tldr}\""""

    if article_type:
        input_data += f"""
* Article Type: "{article_type}\""""

    if openalex_topics:
        input_data += f"""
* OpenAlex Topics: "{openalex_topics}\""""

    if openalex_primary_topic:
        input_data += f"""
* OpenAlex Primary Topic: "{openalex_primary_topic}\""""

    if openalex_concepts:
        input_data += f"""
* OpenAlex Concepts: "{openalex_concepts}\""""

    if mesh_headings:
        input_data += f"""
* MeSH Headings: "{mesh_headings}\""""

    return f"""
You are an expert research analyst. Your task is to extract key data points from a scientific article to determine its relevance to a given topic.

{input_data}

**Output Format:**
Provide a structured JSON object with boolean fields for relevance criteria and a brief reasoning.

**Examples:**

**Example 1: High Relevance**
* Topic: "Optogenetics"
* Article Title: "Optogenetic Control of Neural Activity"
* Article Abstract: "Here we describe the use of optogenetic tools to manipulate neural circuits. We demonstrate their effectiveness in controlling neuron firing rates in vivo, a key step toward understanding brain function. This study provides a novel framework for analyzing complex neural networks."
* MeSH Headings: "Optogenetics, Neural Networks, in vivo studies"
```json
{{
  "is_direct_application": true,
  "mentions_topic": true,
  "primary_field_is_related": true,
  "mentions_mesh_heading": true,
  "relevance_reasoning": "The article's title and abstract explicitly state the use of optogenetics to control neural activity, which is a direct application of the topic. The MeSH headings also confirm its relevance."
}}
```

**Example 2: Medium Relevance**

  * Topic: "Optogenetics"
  * Article Title: "A New Light-Sensitive Protein for Biological Imaging"
  * Article Abstract: "We have isolated a novel light-sensitive protein that responds to red light. Our findings suggest this protein could be a valuable tool for biological imaging and potentially future applications in optogenetic systems, although we did not test this application directly."
  * MeSH Headings: "Light-Sensitive Proteins, Biological Imaging, Photoreceptors"

<!-- end list -->

```json
{{
  "is_direct_application": false,
  "mentions_topic": true,
  "primary_field_is_related": true,
  "mentions_mesh_heading": false,
  "relevance_reasoning": "The article's primary focus is on a light-sensitive protein, but it only mentions optogenetics as a potential future application, not a direct use. The MeSH headings do not include the topic."
}}
```

**Example 3: Low Relevance**

  * Topic: "Optogenetics"
  * Article Title: "The Evolution of Vision in Marine Species"
  * Article Abstract: "We investigated the visual pigments of several deep-sea fish, analyzing how they adapted to low-light environments. Our research provides insights into the evolution of vision, but does not use any tools for artificial control."
  * MeSH Headings: "Vision, Animal; Marine Biology; Evolution; Visual Pigments"

<!-- end list -->

```json
{{
  "is_direct_application": false,
  "mentions_topic": false,
  "primary_field_is_related": false,
  "mentions_mesh_heading": false,
  "relevance_reasoning": "This article focuses on the natural evolution of vision in marine animals, with no mention or application of optogenetics in the text or MeSH headings."
}}
```

Based on these examples, provide a JSON object for the following article:

{input_data}

```json
"""

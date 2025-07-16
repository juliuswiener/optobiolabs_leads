import json
import logging
from typing import Any, Dict, List, Optional

from src.shared import config  # Assuming config is needed for model name etc.
from src.shared.llm_service import (  # Assuming _call_gemini_api is the correct function to use
    _call_gemini_api,
)
from src.shared.pydantic_models import (  # Example Pydantic model for parsing
    ArticleEvaluation,
)

# Setup logging for this module
logger = logging.getLogger(__name__)


def calculate_fit_score(
    data: Dict[str, Any], questions: List[Dict[str, Any]], llm_service
) -> float:
    """
    Calculates a fit score based on LLM evaluation of data against predefined questions.

    Iterates through a list of questions, constructs prompts for the LLM using
    the provided data, sends prompts via the llm_service, parses responses,
    assigns points based on LLM answers and question weights, sums weighted
    scores, and normalizes the score to 0-100. Includes error handling.

    Args:
        data: A dictionary containing the data to be evaluated.
        questions: A list of dictionaries, each defining a question, weight,
                   and expected output format for the LLM.
        llm_service: An instance of the LLM service client.

    Returns:
        A float representing the normalized fit score (0-100).
    """
    if not questions:
        logger.warning("Questions list is empty. Returning score of 0.")
        return 0.0

    total_possible_score = sum(q.get("weight", 0) for q in questions)
    if total_possible_score == 0:
        logger.warning(
            "Total possible score is zero (all question weights are zero). Returning score of 0."
        )
        return 0.0

    achieved_score = 0.0
    evaluated_questions = []

    for question_config in questions:
        question_text = question_config.get("question")
        weight = question_config.get("weight", 0)
        expected_output_format = question_config.get("expected_output_format")
        answer_type = question_config.get(
            "answer_type", "boolean"
        )  # 'boolean' or 'numerical'
        prompt_template = question_config.get(
            "prompt_template"
        )  # Optional: use a specific template

        if not question_text or weight == 0 or not expected_output_format:
            logger.warning(
                f"Skipping question due to missing info or zero weight: {question_config}"
            )
            continue

        # Construct prompt for the LLM
        # This is a simplified example. A real implementation might need more sophisticated
        # prompt construction based on the specific question and data structure.
        if prompt_template:
            prompt = prompt_template.format(data=json.dumps(data, indent=2))
        else:
            prompt = f"""
            Analyze the following data and answer the question:

            Data:
            {json.dumps(data, indent=2)}

            Question: "{question_text}"

            Provide your response in the following JSON format:
            {json.dumps(expected_output_format, indent=2)}
            """

        try:
            logger.debug(f"Sending fit score question to LLM: {question_text[:100]}...")
            # Use the provided llm_service instance to call the API
            # Assuming llm_service has a method like call_api or similar
            # For now, using the imported _call_gemini_api as a placeholder based on llm_service.py
            # A better approach would be to pass a callable or an object with a defined interface
            json_response_text = _call_gemini_api(config.GEMINI_MODEL_NAME, prompt)

            if json_response_text:
                # Clean the JSON response text before parsing
                json_response_text = json_response_text.strip()
                if json_response_text.startswith("```json"):
                    json_response_text = json_response_text[7:]
                if json_response_text.endswith("```"):
                    json_response_text = json_response_text[:-3]
                json_response_text = json_response_text.strip()

                # Parse LLM response
                try:
                    llm_answer = json.loads(json_response_text)
                    logger.debug(
                        f"LLM response for '{question_text[:50]}...': {llm_answer}"
                    )

                    # Assign points based on LLM answer and question type
                    score_for_question = 0.0
                    if answer_type == "boolean":
                        # Assuming the expected_output_format has a key like "is_true" or similar
                        # and the LLM response contains a boolean value for it.
                        # This needs to be adapted based on actual expected_output_format structure.
                        # Example: {"is_relevant": true}
                        answer_key = (
                            list(expected_output_format.keys())[0]
                            if expected_output_format
                            else None
                        )
                        if answer_key and llm_answer.get(answer_key) is True:
                            score_for_question = weight
                            logger.debug(
                                f"Boolean question '{question_text[:50]}...' answered True. Awarding {weight} points."
                            )
                        else:
                            logger.debug(
                                f"Boolean question '{question_text[:50]}...' answered False or invalid. Awarding 0 points."
                            )

                    elif answer_type == "numerical":
                        # Assuming the expected_output_format has a key like "score" or similar
                        # and the LLM response contains a numerical value for it.
                        # Example: {"score": 4}
                        answer_key = (
                            list(expected_output_format.keys())[0]
                            if expected_output_format
                            else None
                        )
                        if answer_key and isinstance(
                            llm_answer.get(answer_key), (int, float)
                        ):
                            # Scale numerical score based on expected range if needed, or use directly
                            # For simplicity, assuming LLM provides a score that can be directly scaled by weight
                            # A more complex scenario might involve mapping LLM score range to weight.
                            llm_value = float(llm_answer.get(answer_key))
                            # Simple scaling: assuming LLM returns a value between 0 and 1 or 0 and MaxPossibleScore
                            # Need clarification on expected numerical range from LLM.
                            # For now, let's assume LLM returns a value that represents a proportion of the weight.
                            # E.g., if weight is 20 and LLM returns 0.8, score is 20 * 0.8 = 16.
                            # Or if LLM returns a score out of 5, and weight is 20, score is (LLM_score/5) * 20.
                            # Let's assume the LLM returns a score between 0 and 1 for simplicity, representing the proportion.
                            # If the LLM is expected to return a score in a different range (e.g., 1-5),
                            # this logic needs adjustment: score_for_question = (llm_value / max_llm_score) * weight
                            # Without a defined max_llm_score for numerical answers, this is ambiguous.
                            # Let's assume for now the LLM returns a score that is directly proportional to the weight,
                            # or a value that can be directly used. If the LLM returns a score out of 100,
                            # and the weight is 20, maybe score_for_question = (llm_value / 100) * weight.
                            # Let's use a placeholder assumption: LLM returns a score between 0 and 100.
                            # This needs clarification from the Implementation Guide or user.
                            # Placeholder logic: Assume LLM returns a score between 0 and 100.
                            max_expected_llm_score = (
                                100.0  # Placeholder - NEEDS CLARIFICATION
                            )
                            if max_expected_llm_score > 0:
                                score_for_question = (
                                    llm_value / max_expected_llm_score
                                ) * weight
                                logger.debug(
                                    f"Numerical question '{question_text[:50]}...' answered with {llm_value}. Awarding {score_for_question:.2f} points."
                                )
                            else:
                                logger.warning(
                                    f"Numerical question '{question_text[:50]}...' has max_expected_llm_score 0. Awarding 0 points."
                                )
                        else:
                            logger.warning(
                                f"LLM response for numerical question '{question_text[:50]}...' is not a valid number or format. Awarding 0 points."
                            )

                    achieved_score += score_for_question
                    evaluated_questions.append(
                        {
                            "question": question_text,
                            "answer": llm_answer,
                            "score": score_for_question,
                        }
                    )

                except json.JSONDecodeError as e:
                    logger.error(
                        f"Failed to parse LLM JSON response for question '{question_text[:50]}...': {e}"
                    )
                    logger.debug(f"Faulty JSON response: {json_response_text}")
                except Exception as e:
                    logger.error(
                        f"Error processing LLM response for question '{question_text[:50]}...': {e}"
                    )

        except Exception as e:  # Catches errors from _call_gemini_api after retries
            logger.error(
                f"Error calling LLM service for question '{question_text[:50]}...' (after retries): {e}"
            )

    # Sum weighted scores and normalize to 0-100
    normalized_score = (
        (achieved_score / total_possible_score) * 100.0
        if total_possible_score > 0
        else 0.0
    )

    logger.debug(f"Fit score calculated: {normalized_score:.2f}")
    logger.debug(f"Evaluated questions summary: {evaluated_questions}")

    return normalized_score


if __name__ == "__main__":
    # Example Usage:
    # This requires a mock LLM service or a real one configured.
    # For demonstration, we'll use a placeholder mock service.

    class MockLLMService:
        def call_api(self, model_name, prompt):
            # Simulate LLM response based on prompt content
            if "Is this person a researcher?" in prompt:
                return '{"is_researcher": true, "reasoning": "Based on publications"}'
            elif "Rate the relevance" in prompt:
                return '{"score": 4, "reasoning": "Relevant keywords found"}'
            else:
                return '{"answer": "Could not determine"}'

    mock_llm_service = MockLLMService()

    sample_data = {
        "name": "Jane Doe",
        "publications": ["Article 1", "Article 2"],
        "research_interests": "Neuroscience",
    }

    sample_questions = [
        {
            "question": "Is this person actively publishing research?",
            "weight": 40,
            "answer_type": "boolean",
            "expected_output_format": {"is_publishing": bool, "reasoning": str},
        },
        {
            "question": "Rate the relevance of their research interests to 'Optogenetics' on a scale of 1-5.",
            "weight": 60,
            "answer_type": "numerical",
            "expected_output_format": {"score": int, "reasoning": str},
        },
    ]

    # Note: The actual implementation of calling the LLM service within calculate_fit_score
    # needs to be aligned with how the llm_service object is designed to be used.
    # The current placeholder uses _call_gemini_api directly, which might not be the intended
    # way if llm_service is meant to be an instance with its own methods.
    # For this example, we'll call the function directly, bypassing the mock service instance.
    # In a real scenario, you'd use `llm_service.some_method(prompt)`

    # To run this example, you would need to replace `_call_gemini_api` with a mock or
    # ensure the real LLM service is configured and passed correctly.
    # This example block is primarily for structure and demonstrating the function call.

    # Example call (will not work without a proper LLM service or mock):
    # fit_score = calculate_fit_score(sample_data, sample_questions, mock_llm_service)
    # print(f"Sample Data Fit Score: {fit_score:.2f}")

    print("Example usage requires a configured LLM service or mock.")

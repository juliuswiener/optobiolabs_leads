import logging
from typing import Any, Dict

# Setup logging for this module
logger = logging.getLogger(__name__)


def calculate_completeness_score(
    data: Dict[str, Any], weights: Dict[str, float]
) -> float:
    """
    Calculates a data completeness score based on provided weights.

    Iterates through the weights dictionary and checks if corresponding keys
    exist and have non-empty values in the data dictionary. Calculates a
    weighted score based on data presence for each field and normalizes
    the score to be between 0 and 100.

    Args:
        data: A dictionary containing the data to be scored.
        weights: A dictionary mapping data keys to their respective weights.

    Returns:
        A float representing the normalized completeness score (0-100).
    """
    if not weights:
        logger.warning("Weights dictionary is empty. Returning score of 0.")
        return 0.0

    total_possible_score = sum(weights.values())
    if total_possible_score == 0:
        logger.warning(
            "Total possible score is zero (all weights are zero). Returning score of 0."
        )
        return 0.0

    achieved_score = 0.0
    present_fields = []
    missing_fields = []

    for field, weight in weights.items():
        # Check if the field exists and has a non-empty value (considering various types)
        if field in data and data[field] is not None and data[field] != "":
            # Handle list/dict types: check if they are non-empty
            if isinstance(data[field], (list, dict)):
                if data[field]:
                    achieved_score += weight
                    present_fields.append(field)
                else:
                    missing_fields.append(field)
            else:
                achieved_score += weight
                present_fields.append(field)
        else:
            missing_fields.append(field)

    # Normalize the score to be between 0 and 100
    normalized_score = (achieved_score / total_possible_score) * 100.0

    logger.debug(f"Completeness score calculated: {normalized_score:.2f}")
    logger.debug(f"Present fields: {present_fields}")
    logger.debug(f"Missing fields: {missing_fields}")

    return normalized_score


if __name__ == "__main__":
    # Example Usage:
    sample_data = {
        "name": "John Doe",
        "email": "john.doe@example.com",
        "linkedin_url": None,
        "research_fields": ["Biology", "Genetics"],
        "publications": [],
        "address": "",
    }

    sample_weights = {
        "name": 10,
        "email": 20,
        "linkedin_url": 15,
        "research_fields": 25,
        "publications": 30,
        "address": 5,
    }

    completeness = calculate_completeness_score(sample_data, sample_weights)
    print(f"Sample Data Completeness Score: {completeness:.2f}")

    sample_data_empty = {}
    completeness_empty = calculate_completeness_score(sample_data_empty, sample_weights)
    print(f"Empty Data Completeness Score: {completeness_empty:.2f}")

    sample_weights_empty = {}
    completeness_weights_empty = calculate_completeness_score(
        sample_data, sample_weights_empty
    )
    print(f"Empty Weights Completeness Score: {completeness_weights_empty:.2f}")

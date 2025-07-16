#!/usr/bin/env python3
"""
Affiliation Analysis Script

This script analyzes 100 sample affiliation records from the leads collection to identify:
1. Common affiliation components (institutions, departments, locations, etc.)
2. Multiple affiliation formatting patterns (comma-separated, semicolon-separated, etc.)
3. Edge cases and variations
4. Recommendations for StructuredAffiliation Pydantic model design

Usage:
    python scripts/analyze_sample_affiliations.py

Requirements:
    - MongoDB connection configured in config.py
    - Access to leads collection with affiliation data
"""

import logging
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple

# Add src to path for imports
sys.path.insert(0, "src")

from shared.config import config
from shared.logging_setup import setup_logging
from shared.mongo_handler import get_leads_by_filter, get_leads_collection

# Setup logging
setup_logging(log_file="logs/affiliation_analysis.log", level=logging.INFO)
logger = logging.getLogger(__name__)


class AffiliationAnalyzer:
    """Analyzes affiliation strings to identify patterns and components."""

    def __init__(self):
        """Initialize the analyzer with pattern collections."""
        self.sample_size = 100
        self.analysis_results = {
            "total_analyzed": 0,
            "with_affiliations": 0,
            "without_affiliations": 0,
            "component_patterns": defaultdict(int),
            "delimiter_patterns": defaultdict(int),
            "component_types": defaultdict(set),
            "sample_affiliations": [],
            "edge_cases": [],
            "recommendations": [],
        }

        # Common patterns for component identification
        self.university_indicators = [
            r"\buniversity\b",
            r"\buniv\b",
            r"\bcollege\b",
            r"\binstitute\b",
            r"\binst\b",
            r"\bschool\b",
            r"\bacademy\b",
            r"\bcenter\b",
            r"\bcentre\b",
            r"\blaboratory\b",
            r"\blab\b",
        ]

        self.department_indicators = [
            r"\bdepartment\b",
            r"\bdept\b",
            r"\bdivision\b",
            r"\bfaculty\b",
            r"\bgroup\b",
            r"\bsection\b",
            r"\bunit\b",
        ]

        self.location_indicators = [
            r"\b[A-Z][a-z]+,\s*[A-Z]{2}\b",  # City, ST format
            r"\b[A-Z][a-z]+,\s*[A-Z][a-z]+\b",  # City, Country format
            r"\b\d{5}(?:-\d{4})?\b",  # ZIP codes
        ]

        self.delimiters = [";", ",", "|", "&", " and ", " AND ", "\n", "\r\n"]

    def fetch_sample_leads(self) -> List[Dict]:
        """Fetch sample leads with affiliation data from the database."""
        logger.info(f"Fetching {self.sample_size} sample leads with affiliations...")

        try:
            # Query for leads that have affiliation data (either string or array format)
            query_filter = {
                "$or": [
                    {"affiliation": {"$exists": True, "$ne": None, "$ne": ""}},
                    {"affiliations": {"$exists": True, "$not": {"$size": 0}}},
                ]
            }

            leads = get_leads_by_filter(query_filter, limit=self.sample_size)
            logger.info(
                f"Successfully fetched {len(leads)} leads with affiliation data"
            )
            return leads

        except Exception as e:
            logger.error(f"Error fetching sample leads: {e}")
            return []

    def extract_affiliation_strings(self, leads: List[Dict]) -> List[str]:
        """Extract affiliation strings from lead documents."""
        affiliations = []

        for lead in leads:
            self.analysis_results["total_analyzed"] += 1

            # Check for string affiliation field (current format)
            if lead.get("affiliation"):
                affiliation_str = lead["affiliation"].strip()
                if affiliation_str:
                    affiliations.append(affiliation_str)
                    self.analysis_results["with_affiliations"] += 1
                else:
                    self.analysis_results["without_affiliations"] += 1

            # Check for array affiliations field (new format)
            elif lead.get("affiliations"):
                for affiliation in lead["affiliations"]:
                    if affiliation and affiliation.strip():
                        affiliations.append(affiliation.strip())
                        self.analysis_results["with_affiliations"] += 1
                    else:
                        self.analysis_results["without_affiliations"] += 1
            else:
                self.analysis_results["without_affiliations"] += 1

        logger.info(f"Extracted {len(affiliations)} affiliation strings for analysis")
        return affiliations

    def analyze_components(self, affiliation: str) -> Dict[str, List[str]]:
        """Analyze components within a single affiliation string."""
        components = {
            "institutions": [],
            "departments": [],
            "locations": [],
            "emails": [],
            "other": [],
        }

        affiliation_lower = affiliation.lower()

        # Find institutional indicators
        for pattern in self.university_indicators:
            matches = re.findall(pattern, affiliation_lower, re.IGNORECASE)
            if matches:
                components["institutions"].extend(matches)

        # Find department indicators
        for pattern in self.department_indicators:
            matches = re.findall(pattern, affiliation_lower, re.IGNORECASE)
            if matches:
                components["departments"].extend(matches)

        # Find location patterns
        for pattern in self.location_indicators:
            matches = re.findall(pattern, affiliation, re.IGNORECASE)
            if matches:
                components["locations"].extend(matches)

        # Find email addresses
        email_pattern = r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"
        emails = re.findall(email_pattern, affiliation)
        if emails:
            components["emails"].extend(emails)

        return components

    def identify_delimiters(self, affiliation: str) -> List[str]:
        """Identify delimiters used to separate multiple affiliations."""
        found_delimiters = []

        for delimiter in self.delimiters:
            if delimiter in affiliation:
                found_delimiters.append(delimiter)

        return found_delimiters

    def analyze_affiliations(self, affiliations: List[str]) -> None:
        """Perform comprehensive analysis of affiliation strings."""
        logger.info("Starting comprehensive affiliation analysis...")

        for i, affiliation in enumerate(affiliations):
            # Store sample affiliations (first 20 for documentation)
            if len(self.analysis_results["sample_affiliations"]) < 20:
                self.analysis_results["sample_affiliations"].append(
                    {
                        "index": i + 1,
                        "text": affiliation,
                        "length": len(affiliation),
                        "word_count": len(affiliation.split()),
                    }
                )

            # Analyze components
            components = self.analyze_components(affiliation)
            for component_type, items in components.items():
                if items:
                    self.analysis_results["component_patterns"][component_type] += 1
                    self.analysis_results["component_types"][component_type].update(
                        items
                    )

            # Analyze delimiters for multiple affiliations
            delimiters = self.identify_delimiters(affiliation)
            for delimiter in delimiters:
                self.analysis_results["delimiter_patterns"][delimiter] += 1

            # Identify edge cases
            if len(affiliation) > 500:
                self.analysis_results["edge_cases"].append(
                    {
                        "type": "very_long",
                        "text": affiliation[:200] + "..."
                        if len(affiliation) > 200
                        else affiliation,
                        "length": len(affiliation),
                    }
                )

            if len(delimiters) >= 3:
                self.analysis_results["edge_cases"].append(
                    {
                        "type": "multiple_delimiters",
                        "text": affiliation[:200] + "..."
                        if len(affiliation) > 200
                        else affiliation,
                        "delimiters": delimiters,
                    }
                )

            # Check for unusual patterns
            if re.search(r"[^\x00-\x7F]+", affiliation):
                self.analysis_results["edge_cases"].append(
                    {
                        "type": "non_ascii_characters",
                        "text": affiliation[:200] + "..."
                        if len(affiliation) > 200
                        else affiliation,
                    }
                )

    def generate_recommendations(self) -> List[str]:
        """Generate recommendations for StructuredAffiliation Pydantic model."""
        recommendations = []

        # Component structure recommendations
        if self.analysis_results["component_patterns"]["institutions"] > 0:
            recommendations.append(
                "Include 'institution_name' field for university/organization names"
            )

        if self.analysis_results["component_patterns"]["departments"] > 0:
            recommendations.append(
                "Include 'department' field for departmental information"
            )

        if self.analysis_results["component_patterns"]["locations"] > 0:
            recommendations.append(
                "Include location fields: 'city', 'state', 'country', 'postal_code'"
            )

        if self.analysis_results["component_patterns"]["emails"] > 0:
            recommendations.append(
                "Include 'contact_email' field for institutional email addresses"
            )

        # Multiple affiliation recommendations
        common_delimiters = sorted(
            self.analysis_results["delimiter_patterns"].items(),
            key=lambda x: x[1],
            reverse=True,
        )[:3]

        if common_delimiters:
            delimiter_list = ", ".join(
                [f"'{d[0]}' ({d[1]} occurrences)" for d in common_delimiters]
            )
            recommendations.append(
                f"Common delimiters for multiple affiliations: {delimiter_list}"
            )

        # Data quality recommendations
        edge_case_types = Counter(
            [case["type"] for case in self.analysis_results["edge_cases"]]
        )
        if edge_case_types:
            recommendations.append(f"Handle edge cases: {dict(edge_case_types)}")

        # AI processing recommendations
        recommendations.extend(
            [
                "Include 'confidence_score' field for AI extraction confidence",
                "Include 'raw_text' field to preserve original affiliation string",
                "Include 'extraction_method' field to track processing approach",
                "Consider 'is_current' boolean field for current vs. past affiliations",
            ]
        )

        return recommendations

    def generate_report(self) -> str:
        """Generate a comprehensive analysis report."""
        report_lines = [
            "# Affiliation Analysis Report",
            f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "## Summary Statistics",
            f"- Total leads analyzed: {self.analysis_results['total_analyzed']}",
            f"- Leads with affiliations: {self.analysis_results['with_affiliations']}",
            f"- Leads without affiliations: {self.analysis_results['without_affiliations']}",
            f"- Coverage: {(self.analysis_results['with_affiliations'] / max(self.analysis_results['total_analyzed'], 1)) * 100:.1f}%",
            "",
            "## Component Analysis",
        ]

        for component_type, count in self.analysis_results[
            "component_patterns"
        ].items():
            percentage = (
                count / max(self.analysis_results["with_affiliations"], 1)
            ) * 100
            report_lines.append(
                f"- {component_type.title()}: {count} ({percentage:.1f}%)"
            )

        report_lines.extend(
            [
                "",
                "## Common Component Examples",
            ]
        )

        for component_type, items in self.analysis_results["component_types"].items():
            if items:
                examples = list(items)[:5]  # Show top 5 examples
                report_lines.append(
                    f"- {component_type.title()}: {', '.join(examples)}"
                )

        report_lines.extend(
            [
                "",
                "## Multiple Affiliation Delimiters",
            ]
        )

        for delimiter, count in sorted(
            self.analysis_results["delimiter_patterns"].items(),
            key=lambda x: x[1],
            reverse=True,
        ):
            percentage = (
                count / max(self.analysis_results["with_affiliations"], 1)
            ) * 100
            delimiter_display = (
                repr(delimiter) if delimiter in ["\n", "\r\n"] else f"'{delimiter}'"
            )
            report_lines.append(f"- {delimiter_display}: {count} ({percentage:.1f}%)")

        report_lines.extend(
            [
                "",
                "## Sample Affiliations",
            ]
        )

        for sample in self.analysis_results["sample_affiliations"]:
            report_lines.append(
                f"**Sample {sample['index']}** (Length: {sample['length']}, Words: {sample['word_count']})"
            )
            report_lines.append(f"```")
            report_lines.append(sample["text"])
            report_lines.append(f"```")
            report_lines.append("")

        if self.analysis_results["edge_cases"]:
            report_lines.extend(
                [
                    "## Edge Cases",
                ]
            )

            edge_case_groups = defaultdict(list)
            for case in self.analysis_results["edge_cases"]:
                edge_case_groups[case["type"]].append(case)

            for case_type, cases in edge_case_groups.items():
                report_lines.append(f"### {case_type.replace('_', ' ').title()}")
                for case in cases[:3]:  # Show up to 3 examples per type
                    report_lines.append(f"- {case['text']}")
                if len(cases) > 3:
                    report_lines.append(f"- ... and {len(cases) - 3} more")
                report_lines.append("")

        report_lines.extend(
            [
                "## Recommendations for StructuredAffiliation Model",
            ]
        )

        recommendations = self.generate_recommendations()
        for rec in recommendations:
            report_lines.append(f"- {rec}")

        self.analysis_results["recommendations"] = recommendations

        return "\n".join(report_lines)

    def save_report(
        self, report: str, filename: str = "affiliation_analysis_report.md"
    ) -> None:
        """Save the analysis report to a file."""
        try:
            with open(filename, "w", encoding="utf-8") as f:
                f.write(report)
            logger.info(f"Analysis report saved to {filename}")
        except Exception as e:
            logger.error(f"Error saving report to {filename}: {e}")


def main():
    """Main function to run the affiliation analysis."""
    logger.info("Starting affiliation analysis...")

    try:
        # Initialize analyzer
        analyzer = AffiliationAnalyzer()

        # Fetch sample data
        leads = analyzer.fetch_sample_leads()
        if not leads:
            logger.error("No leads found with affiliation data. Exiting.")
            return

        # Extract affiliation strings
        affiliations = analyzer.extract_affiliation_strings(leads)
        if not affiliations:
            logger.error("No affiliation strings found. Exiting.")
            return

        # Perform analysis
        analyzer.analyze_affiliations(affiliations)

        # Generate and save report
        report = analyzer.generate_report()
        analyzer.save_report(report)

        # Print summary to console
        print("\n" + "=" * 50)
        print("AFFILIATION ANALYSIS SUMMARY")
        print("=" * 50)
        print(f"Total leads analyzed: {analyzer.analysis_results['total_analyzed']}")
        print(
            f"Leads with affiliations: {analyzer.analysis_results['with_affiliations']}"
        )
        print(
            f"Leads without affiliations: {analyzer.analysis_results['without_affiliations']}"
        )
        print(f"Unique affiliation strings: {len(affiliations)}")
        print(f"Edge cases identified: {len(analyzer.analysis_results['edge_cases'])}")
        print(
            f"Recommendations generated: {len(analyzer.analysis_results['recommendations'])}"
        )
        print("\nDetailed report saved to: affiliation_analysis_report.md")
        print("=" * 50)

        logger.info("Affiliation analysis completed successfully")

    except Exception as e:
        logger.error(f"Error during affiliation analysis: {e}")
        raise


if __name__ == "__main__":
    main()

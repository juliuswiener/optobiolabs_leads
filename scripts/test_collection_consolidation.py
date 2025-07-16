#!/usr/bin/env python3
"""
Test Script for MongoDB Collection Consolidation

This script validates the collection consolidation process and provides detailed
analysis of the current database state before and after migration.

Usage:
    python scripts/test_collection_consolidation.py [--detailed]
"""

import argparse
import logging
import os
import sys
from typing import Any, Dict, List

# Add project root to path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(project_root)

from src.services.database_analysis import DatabaseAnalysisService
from src.shared.mongo_handler import get_mongo_client

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class ConsolidationTester:
    """Tests and analyzes the MongoDB collection consolidation."""

    def __init__(self):
        self.analysis_service = DatabaseAnalysisService()

    def run_analysis(self, detailed: bool = False) -> Dict[str, Any]:
        """Run comprehensive analysis of the database state."""
        logger.info("Starting MongoDB collection analysis...")

        analysis = {
            "connection_status": self._test_connection(),
            "current_collections": self.analysis_service.analyze_collections(),
            "redundancy_analysis": self.analysis_service.analyze_data_redundancy(),
            "index_analysis": self.analysis_service.analyze_indexes(),
            "data_quality": self.analysis_service.analyze_data_quality(),
            "migration_readiness": {},
        }

        if detailed:
            analysis["sample_data"] = self.analysis_service.get_sample_data()
            analysis["schema_analysis"] = self.analysis_service.get_collection_schemas()

        # Assess migration readiness
        source_collections = [
            "scientific_articles",
            "research_articles",
            "researchers_input",
            "extracted_personnel_data",
            "scientific_authors",
        ]
        target_collections = ["articles", "leads", "organizations"]
        analysis[
            "migration_readiness"
        ] = self.analysis_service.assess_migration_readiness(
            source_collections, target_collections
        )

        self._print_analysis_report(analysis)
        return analysis

    def _test_connection(self) -> Dict[str, Any]:
        """Test MongoDB connection."""
        try:
            client = get_mongo_client()
            client.admin.command("ping")
            server_info = client.server_info()
            db = self.analysis_service.db
            return {
                "status": "connected",
                "server_version": server_info.get("version", "unknown"),
                "database_name": db.name,
            }
        except Exception as e:
            return {"status": "failed", "error": str(e)}

    # The analysis methods are now handled by DatabaseAnalysisService
    # This script primarily handles the CLI interface and result formatting

    def _print_analysis_report(self, analysis: Dict[str, Any]):
        """Print a formatted analysis report."""
        print("\n" + "=" * 80)
        print("MongoDB COLLECTION CONSOLIDATION ANALYSIS REPORT")
        print("=" * 80)

        # Connection Status
        conn = analysis["connection_status"]
        print(f"\n📡 CONNECTION STATUS")
        print(f"   Status: {conn['status']}")
        if conn["status"] == "connected":
            print(f"   Database: {conn['database_name']}")
            print(f"   MongoDB Version: {conn['server_version']}")

        # Current Collections
        collections = analysis["current_collections"]
        print(f"\n📊 CURRENT COLLECTIONS ({len(collections)} total)")
        for name, info in collections.items():
            print(
                f"   {name:25} | {info['document_count']:8,} docs | {info['storage_size_mb']:6.1f} MB | {info['indexes']} indexes"
            )

        # Redundancy Analysis
        redundancy = analysis["redundancy_analysis"]
        print(f"\n🔄 REDUNDANCY ANALYSIS")

        if redundancy["articles_redundancy"]:
            print("   Articles Collections:")
            for name, info in redundancy["articles_redundancy"].items():
                print(
                    f"     {name:20} | {info['total_count']:6,} total | {info['unique_dois']:6,} unique DOIs"
                )

        if redundancy["personnel_redundancy"]:
            print("   Personnel Collections:")
            for name, info in redundancy["personnel_redundancy"].items():
                print(
                    f"     {name:20} | {info['total_count']:6,} total | {info['unique_emails']:6,} unique emails"
                )

        # Data Quality
        quality = analysis["data_quality"]
        print(f"\n✅ DATA QUALITY ASSESSMENT")
        for collection_name, metrics in quality.items():
            print(f"   {collection_name}:")
            for field, completeness in metrics["completeness"].items():
                print(f"     {field:15} | {completeness:6.1%} complete")
            if metrics["issues"]:
                print(f"     Issues: {', '.join(metrics['issues'])}")

        # Migration Readiness
        readiness = analysis["migration_readiness"]
        print(f"\n🚀 MIGRATION READINESS")
        print(f"   Overall Status: {readiness['overall_status'].upper()}")

        if readiness.get("estimated_documents_to_migrate"):
            print(
                f"   Documents to migrate: {readiness['estimated_documents_to_migrate']:,}"
            )

        if readiness["blocking_issues"]:
            print("   ❌ BLOCKING ISSUES:")
            for issue in readiness["blocking_issues"]:
                print(f"      - {issue}")

        if readiness["warnings"]:
            print("   ⚠️  WARNINGS:")
            for warning in readiness["warnings"]:
                print(f"      - {warning}")

        if readiness["recommendations"]:
            print("   💡 RECOMMENDATIONS:")
            for rec in readiness["recommendations"]:
                print(f"      - {rec}")

        print("\n" + "=" * 80)

        # Migration command suggestion
        status = readiness["overall_status"]
        if status in ["ready", "ready_with_warnings"]:
            print("✅ READY FOR CONSOLIDATION!")
            print("\nNext steps:")
            print(
                "1. Test migration:     python scripts/mongodb_collection_consolidation.py --dry-run"
            )
            print(
                "2. Run migration:      python scripts/mongodb_collection_consolidation.py"
            )
        else:
            print("❌ NOT READY FOR CONSOLIDATION")
            print("Please address the blocking issues above before proceeding.")

        print("=" * 80 + "\n")


def main():
    """Main function to run the consolidation test."""
    parser = argparse.ArgumentParser(
        description="Test MongoDB Collection Consolidation"
    )
    parser.add_argument(
        "--detailed",
        action="store_true",
        help="Include detailed analysis with sample data and schemas",
    )

    args = parser.parse_args()

    try:
        tester = ConsolidationTester()
        analysis = tester.run_analysis(detailed=args.detailed)

        # Return appropriate exit code
        migration_readiness = analysis.get("migration_readiness", {})
        if migration_readiness.get("overall_status") == "ready":
            return 0
        elif migration_readiness.get("blocking_issues"):
            return 1
        else:
            return 0  # Warnings only

    except Exception as e:
        logger.error(f"Analysis failed: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    exit(main())

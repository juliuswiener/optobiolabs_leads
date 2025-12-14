"""
Semantic Scholar Dataset Downloader.

This module provides functions to download and maintain Semantic Scholar datasets
locally to avoid API rate limits.

Available datasets:
- papers: Paper metadata (title, abstract, authors, citations, etc.)
- authors: Author metadata (name, affiliations, h-index, etc.)
- citations: Citation relationships between papers
- abstracts: Paper abstracts
- paper-ids: Mappings between different paper ID systems
- embeddings: Paper embeddings (SPECTER)
- tldrs: AI-generated paper summaries
"""

import os
import logging
import requests
from typing import Dict, List, Any, Optional
from pathlib import Path
import json
from datetime import datetime

logger = logging.getLogger(__name__)


class DatasetDownloader:
    """Download and manage Semantic Scholar datasets."""

    BASE_URL = "https://api.semanticscholar.org/datasets/v1/release/"

    def __init__(self, storage_path: str, api_key: Optional[str] = None):
        """
        Initialize dataset downloader.

        Args:
            storage_path: Path to store datasets (e.g., /home/julius/98_storage/s2_datasets)
            api_key: Semantic Scholar API key (if not provided, reads from SEMANTIC_SCHOLAR_API_KEY env var)
        """
        self.storage_path = Path(storage_path)

        # Use provided API key or load from environment
        if api_key is None:
            api_key = os.getenv("SEMANTIC_SCHOLAR_API_KEY")
            if api_key:
                logger.debug("Using Semantic Scholar API key from environment")

        self.api_key = api_key
        self.headers = {"x-api-key": api_key} if api_key else {}

        # Create storage directory if it doesn't exist
        self.storage_path.mkdir(parents=True, exist_ok=True)

        # Track downloaded datasets
        self.manifest_path = self.storage_path / "manifest.json"
        self.manifest = self._load_manifest()

    def _load_manifest(self) -> Dict[str, Any]:
        """Load manifest of downloaded datasets."""
        if self.manifest_path.exists():
            with open(self.manifest_path, 'r') as f:
                return json.load(f)
        return {
            "datasets": {},
            "last_updated": None
        }

    def _save_manifest(self):
        """Save manifest of downloaded datasets."""
        with open(self.manifest_path, 'w') as f:
            json.dump(self.manifest, f, indent=2)

    def list_available_releases(self) -> List[str]:
        """
        Get list of available dataset release dates.

        Returns:
            List of release dates (e.g., ['2024-01-02', '2024-02-06', ...])
        """
        try:
            response = requests.get(self.BASE_URL)
            response.raise_for_status()
            releases = response.json()
            logger.info(f"Found {len(releases)} available releases")
            return releases
        except Exception as e:
            logger.error(f"Error fetching releases: {e}")
            return []

    def get_latest_release(self) -> Optional[str]:
        """
        Get the latest release date.

        Returns:
            Latest release date string (e.g., '2024-02-06') or None
        """
        releases = self.list_available_releases()
        return releases[-1] if releases else None

    def list_datasets_in_release(self, release_id: str = "latest") -> Dict[str, Any]:
        """
        List all datasets available in a specific release.

        Args:
            release_id: Release date (e.g., '2024-02-06') or 'latest'

        Returns:
            Dict with release info and list of datasets
        """
        try:
            url = f"{self.BASE_URL}{release_id}"
            response = requests.get(url)
            response.raise_for_status()
            data = response.json()

            logger.info(f"Release {data['release_id']} contains {len(data['datasets'])} datasets:")
            for dataset in data['datasets']:
                logger.info(f"  - {dataset['name']}: {dataset['description']}")

            return data
        except Exception as e:
            logger.error(f"Error fetching datasets for release {release_id}: {e}")
            return {}

    def get_download_links(
        self,
        dataset_name: str,
        release_id: str = "latest"
    ) -> Optional[Dict[str, Any]]:
        """
        Get download links for a specific dataset.

        Args:
            dataset_name: Name of dataset (e.g., 'papers', 'authors')
            release_id: Release date or 'latest'

        Returns:
            Dict with dataset info and download links, or None if error
        """
        if not self.api_key:
            logger.error("API key required for downloading datasets")
            return None

        try:
            url = f"{self.BASE_URL}{release_id}/dataset/{dataset_name}"
            response = requests.get(url, headers=self.headers)
            response.raise_for_status()
            data = response.json()

            logger.info(f"Dataset '{dataset_name}' has {len(data['files'])} files")
            return data
        except Exception as e:
            logger.error(f"Error fetching download links for {dataset_name}: {e}")
            return None

    def download_dataset(
        self,
        dataset_name: str,
        release_id: str = "latest",
        max_files: Optional[int] = None
    ) -> bool:
        """
        Download a complete dataset.

        Args:
            dataset_name: Name of dataset to download
            release_id: Release date or 'latest'
            max_files: Optional limit on number of files to download (for testing)

        Returns:
            True if successful, False otherwise
        """
        logger.info(f"Downloading dataset '{dataset_name}' from release {release_id}")

        # Get download links
        dataset_info = self.get_download_links(dataset_name, release_id)
        if not dataset_info:
            return False

        # Create dataset directory
        dataset_dir = self.storage_path / dataset_name / release_id
        dataset_dir.mkdir(parents=True, exist_ok=True)

        # Download each file
        files = dataset_info['files']
        if max_files:
            files = files[:max_files]
            logger.info(f"Limiting download to {max_files} files (for testing)")

        success_count = 0
        for i, file_info in enumerate(files, 1):
            filename = file_info['name']
            download_url = file_info['url']
            file_path = dataset_dir / filename

            # Skip if already downloaded
            if file_path.exists():
                logger.info(f"[{i}/{len(files)}] Skipping {filename} (already exists)")
                success_count += 1
                continue

            try:
                logger.info(f"[{i}/{len(files)}] Downloading {filename}...")
                response = requests.get(download_url, stream=True)
                response.raise_for_status()

                # Download with progress
                with open(file_path, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)

                logger.info(f"[{i}/{len(files)}] Downloaded {filename}")
                success_count += 1

            except Exception as e:
                logger.error(f"Error downloading {filename}: {e}")
                continue

        # Update manifest
        if success_count > 0:
            self.manifest["datasets"][dataset_name] = {
                "release_id": release_id if release_id != "latest" else dataset_info.get("release_id"),
                "downloaded_at": datetime.utcnow().isoformat(),
                "files_count": success_count,
                "path": str(dataset_dir)
            }
            self.manifest["last_updated"] = datetime.utcnow().isoformat()
            self._save_manifest()

        logger.info(f"Download complete: {success_count}/{len(files)} files successful")
        return success_count > 0

    def get_incremental_diffs(
        self,
        dataset_name: str,
        start_release: str,
        end_release: str = "latest"
    ) -> Optional[List[Dict[str, Any]]]:
        """
        Get incremental diffs to update a dataset from one release to another.

        Args:
            dataset_name: Name of dataset
            start_release: Starting release date
            end_release: Ending release date or 'latest'

        Returns:
            List of diffs, each containing update and delete file lists
        """
        if not self.api_key:
            logger.error("API key required for getting incremental diffs")
            return None

        try:
            url = f"{self.BASE_URL}diffs/{start_release}/to/{end_release}/{dataset_name}"
            response = requests.get(url, headers=self.headers)
            response.raise_for_status()
            data = response.json()

            diffs = data.get('diffs', [])
            logger.info(f"Found {len(diffs)} diffs from {start_release} to {end_release}")
            return diffs
        except Exception as e:
            logger.error(f"Error fetching diffs: {e}")
            return None

    def get_dataset_path(self, dataset_name: str) -> Optional[Path]:
        """
        Get path to a downloaded dataset.

        Args:
            dataset_name: Name of dataset

        Returns:
            Path to dataset directory or None if not downloaded
        """
        if dataset_name not in self.manifest["datasets"]:
            logger.warning(f"Dataset '{dataset_name}' not found in manifest")
            return None

        path_str = self.manifest["datasets"][dataset_name]["path"]
        return Path(path_str)

    def is_dataset_downloaded(self, dataset_name: str) -> bool:
        """Check if a dataset has been downloaded."""
        return dataset_name in self.manifest["datasets"]

    def get_manifest(self) -> Dict[str, Any]:
        """Get manifest of all downloaded datasets."""
        return self.manifest.copy()


def download_essential_datasets(
    storage_path: str,
    api_key: str,
    max_files_per_dataset: Optional[int] = None
) -> Dict[str, bool]:
    """
    Download essential datasets for paper enrichment.

    Args:
        storage_path: Path to store datasets
        api_key: Semantic Scholar API key
        max_files_per_dataset: Optional limit for testing

    Returns:
        Dict mapping dataset name to success status
    """
    downloader = DatasetDownloader(storage_path, api_key)

    # Essential datasets for paper enrichment
    essential_datasets = [
        "papers",      # Paper metadata
        "authors",     # Author metadata
        # "citations", # Citation relationships (very large, optional)
        # "abstracts", # Paper abstracts (may be included in papers)
    ]

    results = {}
    for dataset_name in essential_datasets:
        logger.info(f"\n{'='*60}")
        logger.info(f"Downloading dataset: {dataset_name}")
        logger.info(f"{'='*60}")
        success = downloader.download_dataset(
            dataset_name,
            release_id="latest",
            max_files=max_files_per_dataset
        )
        results[dataset_name] = success

    return results

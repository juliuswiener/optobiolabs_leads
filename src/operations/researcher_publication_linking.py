"""
Link researchers to their publications via ObjectIds.

This module provides functionality to:
1. Match articles to researchers based on identifiers (Semantic Scholar, ORCID, OpenAlex)
2. Populate the publication_ids field in researcher documents
3. Keep the links updated when new articles are added
"""

from __future__ import annotations

import logging
from typing import Dict, Any, List, Set, Optional
from datetime import datetime
from bson import ObjectId

from db.connection import get_db

logger = logging.getLogger(__name__)


def match_author_to_researcher(
    author: Dict[str, Any],
    db
) -> Optional[ObjectId]:
    """
    Match an article author to a researcher in the database.

    Matching priority:
    1. Semantic Scholar ID
    2. ORCID
    3. OpenAlex ID
    4. Name + affiliation (if confident match)

    Args:
        author: Author dict from article document
        db: MongoDB database connection

    Returns:
        ObjectId of matched researcher, or None if no match
    """
    researchers_coll = db.researchers

    # Extract identifiers from author
    author_ids = author.get('identifiers', {})

    # 1. Try Semantic Scholar ID (most reliable)
    s2_id = author_ids.get('semantic_scholar_id')
    if s2_id:
        # Check all possible locations in researcher documents
        researcher = researchers_coll.find_one({
            '$or': [
                {'authorId': s2_id},  # Top-level field (current schema)
                {'semantic_scholar.authorId': s2_id},  # Nested field
                {'identifiers.semantic_scholar': s2_id},  # Future schema
                {'identifiers.semantic_scholar_id': s2_id},  # Alternative
                {'academic.semantic_scholar.authorId': s2_id},  # Another alternative
            ]
        })
        if researcher:
            logger.debug(f"Matched via Semantic Scholar ID: {s2_id}")
            return researcher['_id']

    # 2. Try ORCID
    orcid = author_ids.get('orcid')
    if orcid:
        # Normalize ORCID (remove URL prefix if present)
        orcid_clean = orcid.replace('https://orcid.org/', '').replace('http://orcid.org/', '')
        researcher = researchers_coll.find_one({
            '$or': [
                {'orcid': {'$regex': orcid_clean, '$options': 'i'}},  # Top-level field
                {'semantic_scholar.externalIds.ORCID': {'$regex': orcid_clean, '$options': 'i'}},  # S2 nested
                {'openalex.orcid': {'$regex': orcid_clean, '$options': 'i'}},  # OpenAlex nested
                {'identifiers.orcid': {'$regex': orcid_clean, '$options': 'i'}},  # Future schema
            ]
        })
        if researcher:
            logger.debug(f"Matched via ORCID: {orcid}")
            return researcher['_id']

    # 3. Try OpenAlex ID
    openalex = author_ids.get('openalex_id')
    if openalex:
        researcher = researchers_coll.find_one({
            '$or': [
                {'openalex.id': openalex},  # Current schema
                {'identifiers.openalex': openalex},  # Future schema
                {'identifiers.openalex_id': openalex},  # Alternative
            ]
        })
        if researcher:
            logger.debug(f"Matched via OpenAlex: {openalex}")
            return researcher['_id']

    # 4. Try name matching (less reliable, only if no identifiers worked)
    author_name = author.get('name')
    if author_name:
        # Try exact name match first
        researcher = researchers_coll.find_one({
            '$or': [
                {'name': author_name},
                {'name_variants': author_name},
            ]
        })
        if researcher:
            logger.debug(f"Matched via exact name: {author_name}")
            return researcher['_id']

    logger.debug(f"No match found for author: {author_name}")
    return None


def link_article_to_researchers(
    article_id: ObjectId,
    article: Dict[str, Any],
    db
) -> int:
    """
    Link an article to all matching researchers.

    Args:
        article_id: ObjectId of the article
        article: Article document
        db: MongoDB database connection

    Returns:
        Number of researchers linked
    """
    researchers_coll = db.researchers
    authors = article.get('authors', [])

    linked_count = 0

    for author in authors:
        researcher_id = match_author_to_researcher(author, db)

        if researcher_id:
            # Add article_id to researcher's publication_ids (avoiding duplicates)
            result = researchers_coll.update_one(
                {'_id': researcher_id},
                {
                    '$addToSet': {'publication_ids': article_id},
                    '$set': {'updated_at': datetime.utcnow()},
                }
            )
            if result.modified_count > 0:
                linked_count += 1
                logger.info(f"Linked article {article_id} to researcher {researcher_id}")

    return linked_count


def migrate_all_publication_links(db, dry_run: bool = False) -> Dict[str, int]:
    """
    Migrate all existing articles to link them to researchers.

    This is a one-time migration to populate publication_ids for all existing articles.

    Args:
        db: MongoDB database connection
        dry_run: If True, only report what would be done without making changes

    Returns:
        Dict with statistics: {
            'articles_processed': int,
            'researchers_linked': int,
            'links_created': int,
        }
    """
    articles_coll = db.articles
    researchers_coll = db.researchers

    stats = {
        'articles_processed': 0,
        'researchers_linked': 0,
        'links_created': 0,
    }

    # First, clear existing publication_ids if not dry_run
    if not dry_run:
        logger.info("Clearing existing publication_ids...")
        researchers_coll.update_many(
            {},
            {'$set': {'publication_ids': []}}
        )

    # Process all articles
    total_articles = articles_coll.count_documents({})
    logger.info(f"Processing {total_articles} articles...")

    researchers_linked: Set[ObjectId] = set()

    for article in articles_coll.find({}):
        article_id = article['_id']
        stats['articles_processed'] += 1

        authors = article.get('authors', [])

        for author in authors:
            researcher_id = match_author_to_researcher(author, db)

            if researcher_id:
                researchers_linked.add(researcher_id)
                stats['links_created'] += 1

                if not dry_run:
                    researchers_coll.update_one(
                        {'_id': researcher_id},
                        {
                            '$addToSet': {'publication_ids': article_id},
                            '$set': {'updated_at': datetime.utcnow()},
                        }
                    )

        if stats['articles_processed'] % 100 == 0:
            logger.info(f"Processed {stats['articles_processed']}/{total_articles} articles...")

    stats['researchers_linked'] = len(researchers_linked)

    return stats


def get_researcher_publications(
    researcher_id: ObjectId,
    db,
    include_details: bool = False
) -> List[Dict[str, Any]]:
    """
    Get all publications for a researcher.

    Args:
        researcher_id: ObjectId of the researcher
        db: MongoDB database connection
        include_details: If True, return full article documents. If False, just IDs.

    Returns:
        List of article documents or ObjectIds
    """
    researchers_coll = db.researchers
    articles_coll = db.articles

    researcher = researchers_coll.find_one({'_id': researcher_id})
    if not researcher:
        return []

    publication_ids = researcher.get('publication_ids', [])

    if not publication_ids:
        return []

    if include_details:
        articles = list(articles_coll.find({'_id': {'$in': publication_ids}}))
        return articles
    else:
        return publication_ids


def update_researcher_publication_stats(
    researcher_id: ObjectId,
    db
) -> Dict[str, Any]:
    """
    Update publication statistics for a researcher based on linked articles.

    Updates:
    - academic.linked_paper_count: Number of linked articles
    - academic.latest_publication: Most recent publication date

    Args:
        researcher_id: ObjectId of the researcher
        db: MongoDB database connection

    Returns:
        Updated stats dict
    """
    researchers_coll = db.researchers
    articles_coll = db.articles

    researcher = researchers_coll.find_one({'_id': researcher_id})
    if not researcher:
        return {}

    publication_ids = researcher.get('publication_ids', [])

    # Get publication dates
    articles = articles_coll.find(
        {'_id': {'$in': publication_ids}},
        {'publication.date': 1, 'publication.year': 1}
    )

    dates = []
    for article in articles:
        pub_data = article.get('publication', {})
        if pub_data.get('date'):
            dates.append(pub_data['date'])

    stats = {
        'linked_paper_count': len(publication_ids),
        'latest_publication': max(dates) if dates else None,
    }

    # Update researcher document
    researchers_coll.update_one(
        {'_id': researcher_id},
        {
            '$set': {
                'academic.linked_paper_count': stats['linked_paper_count'],
                'academic.latest_publication': stats['latest_publication'],
                'updated_at': datetime.utcnow(),
            }
        }
    )

    return stats


"""
SocialWatch - Base Collector Framework

Provides a common interface and standard data structure
for Telegram, X and YouTube collectors.

No API credentials or external packages are required.
"""

import re

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


SUPPORTED_PLATFORMS = {"telegram", "x", "youtube"}
SUPPORTED_COLLECTION_MODES = {"targeted", "discovery"}


@dataclass
class CollectionRequest:
    """Parameters supplied for a social media investigation."""

    topic: str
    keywords: list[str]
    start_date: str
    end_date: str
    platform: str

    # Optional regex patterns.
    regex_patterns: list[str] = field(default_factory=list)

    # targeted: collect from user-selected sources.
    # discovery: discover relevant sources automatically.
    collection_mode: str = "targeted"

    # User-selected channels, accounts or source identifiers.
    sources: list[str] = field(default_factory=list)

    # Maximum number of sources to discover.
    max_sources: int = 20

    def validate(self):
        """Validate and normalise the investigation request."""

        if not isinstance(self.topic, str) or not self.topic.strip():
            raise ValueError("Investigation topic cannot be empty.")

        self.topic = self.topic.strip()

        if not isinstance(self.platform, str):
            raise ValueError("Platform must be a string.")

        platform = self.platform.lower().strip()

        if platform not in SUPPORTED_PLATFORMS:
            raise ValueError(f"Unsupported platform: {self.platform}")

        try:
            start = datetime.strptime(
                self.start_date, "%Y-%m-%d"
            ).date()

            end = datetime.strptime(
                self.end_date, "%Y-%m-%d"
            ).date()

        except (ValueError, TypeError):
            raise ValueError("Dates must use YYYY-MM-DD format.")

        if start > end:
            raise ValueError("Start date cannot be after end date.")

        self.platform = platform

        # Validate collection mode.
        if not isinstance(self.collection_mode, str):
            raise ValueError("Collection mode must be a string.")

        self.collection_mode = self.collection_mode.lower().strip()

        if self.collection_mode not in SUPPORTED_COLLECTION_MODES:
            raise ValueError(
                "Collection mode must be 'targeted' or 'discovery'."
            )

        # Validate and normalise selected sources.
        if not isinstance(self.sources, list):
            raise ValueError("Sources must be supplied as a list.")

        self.sources = list(dict.fromkeys(
            source.strip()
            for source in self.sources
            if isinstance(source, str) and source.strip()
        ))

        # Validate maximum source limit.
        if (
            not isinstance(self.max_sources, int)
            or isinstance(self.max_sources, bool)
            or not 1 <= self.max_sources <= 100
        ):
            raise ValueError(
                "Maximum sources must be between 1 and 100."
            )

        # Validate and normalise keywords.
        if not isinstance(self.keywords, list):
            raise ValueError("Keywords must be supplied as a list.")

        self.keywords = list(dict.fromkeys(
            keyword.strip()
            for keyword in self.keywords
            if isinstance(keyword, str) and keyword.strip()
        ))

        # Validate and normalise regex patterns.
        if not isinstance(self.regex_patterns, list):
            raise ValueError("Regex patterns must be supplied as a list.")

        self.regex_patterns = list(dict.fromkeys(
            pattern.strip()
            for pattern in self.regex_patterns
            if isinstance(pattern, str) and pattern.strip()
        ))

        for pattern in self.regex_patterns:

            if len(pattern) > 250:
                raise ValueError(
                    "Regex patterns cannot exceed 250 characters."
                )

            try:
                re.compile(pattern, re.IGNORECASE)

            except re.error as error:
                raise ValueError(
                    f"Invalid regex pattern '{pattern}': {error}"
                )


@dataclass
class CollectedPost:
    """Standard representation of a collected social media post."""

    platform: str
    external_post_id: str
    username: str
    text: str
    published_at: str

    external_account_id: str | None = None
    display_name: str | None = None
    post_url: str | None = None

    likes: int = 0
    shares: int = 0
    views: int = 0
    comments: int = 0

    media_type: str | None = None
    media_urls: list[str] = field(default_factory=list)

    language: str | None = None
    source_type: str = "live"

    raw_metadata: dict[str, Any] = field(default_factory=dict)

    def validate(self):
        """Validate an individual collected post."""

        if not isinstance(self.platform, str):
            raise ValueError("Post platform must be a string.")

        if self.platform.lower() not in SUPPORTED_PLATFORMS:
            raise ValueError("Invalid post platform.")

        if not self.external_post_id:
            raise ValueError("External post ID is required.")

        if not self.published_at:
            raise ValueError("Post publication date is required.")

        if self.source_type not in {"live", "synthetic", "imported"}:
            raise ValueError("Invalid source type.")


@dataclass
class CollectionResult:
    """Result returned by every platform collector."""

    platform: str
    status: str

    posts: list[CollectedPost] = field(default_factory=list)

    collected_count: int = 0
    error_count: int = 0
    errors: list[str] = field(default_factory=list)

    # Platform-specific collection statistics.
    # Telegram uses this to report statistics for each channel.
    channel_stats: dict[str, dict[str, Any]] = field(default_factory=dict)

    def update_counts(self):
        """Update collection and error counts."""

        self.collected_count = len(self.posts)
        self.error_count = len(self.errors)


class BaseCollector(ABC):
    """Abstract base class for all SocialWatch collectors."""

    def __init__(self, platform: str):

        platform = platform.lower().strip()

        if platform not in SUPPORTED_PLATFORMS:
            raise ValueError(f"Unsupported platform: {platform}")

        self.platform = platform

    @abstractmethod
    def collect(self, request: CollectionRequest) -> CollectionResult:
        """
        Collect posts from the selected platform.

        Individual platform collectors must implement this method.
        """
        raise NotImplementedError

    def validate_request(self, request: CollectionRequest):
        """Validate request and ensure platform compatibility."""

        request.validate()

        if request.platform != self.platform:
            raise ValueError(
                f"This collector supports {self.platform}, "
                f"not {request.platform}."
            )

    def validate_posts(self, posts: list[CollectedPost]):
        """Validate posts and separate invalid records."""

        valid_posts = []
        errors = []

        for index, post in enumerate(posts, start=1):

            try:
                post.validate()

                if post.platform.lower() != self.platform:
                    raise ValueError("Post platform mismatch.")

                valid_posts.append(post)

            except (ValueError, AttributeError) as error:
                errors.append(f"Post {index}: {error}")

        return valid_posts, errors

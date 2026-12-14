
"""
SocialWatch - Common Source Selection Engine

Supports:
1. Targeted source selection.
2. Platform-specific source discovery through provider interfaces.

Supported platforms:
- Telegram
- X
- YouTube

The engine standardises sources.
It does not perform platform API calls itself.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse
import re


SUPPORTED_PLATFORMS = {"telegram", "x", "youtube"}
SUPPORTED_MODES = {"targeted", "discovery"}

YOUTUBE_CHANNEL_ID_PATTERN = re.compile(r"^UC[a-zA-Z0-9_-]{22}$")
YOUTUBE_HANDLE_PATTERN = re.compile(r"^@[\w.-]{3,30}$")


@dataclass
class Source:
    """Standard representation of a social media source."""

    platform: str
    source_id: str
    source_type: str

    username: str | None = None
    display_name: str | None = None
    source_url: str | None = None

    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class SourceSelectionResult:
    """Standard result returned by the source-selection engine."""

    platform: str
    mode: str
    status: str

    sources: list[Source] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def update_counts(self):
        """Remove duplicate sources and maintain a consistent result."""

        unique_sources = []
        seen = set()

        for source in self.sources:
            key = (
                source.platform.lower(),
                source.source_id.casefold()
            )

            if key not in seen:
                seen.add(key)
                unique_sources.append(source)

        self.sources = unique_sources

    @property
    def source_count(self):
        return len(self.sources)


class SourceDiscoveryProvider(ABC):
    """
    Interface for platform-specific source discovery.

    Each platform must implement its own authorised discovery
    capability before it can support discovery mode.
    """

    @abstractmethod
    def discover(self, request) -> list[Source]:
        """Discover sources relevant to the investigation."""
        raise NotImplementedError


class SourceSelectionEngine:
    """Common source-selection engine for SocialWatch."""

    def __init__(self):
        self.discovery_providers = {}

    def register_discovery_provider(
        self,
        platform: str,
        provider: SourceDiscoveryProvider
    ):
        """Register a discovery provider for a platform."""

        if not isinstance(platform, str):
            raise ValueError("Platform must be a string.")

        platform = platform.lower().strip()

        if platform not in SUPPORTED_PLATFORMS:
            raise ValueError(f"Unsupported platform: {platform}")

        if not isinstance(provider, SourceDiscoveryProvider):
            raise TypeError(
                "Provider must implement SourceDiscoveryProvider."
            )

        self.discovery_providers[platform] = provider

    @staticmethod
    def normalize_source(platform: str, value: str) -> Source:
        """Normalise a user-provided source identifier."""

        if not isinstance(platform, str):
            raise ValueError("Platform must be a string.")

        platform = platform.lower().strip()

        if platform not in SUPPORTED_PLATFORMS:
            raise ValueError(f"Unsupported platform: {platform}")

        if not isinstance(value, str) or not value.strip():
            raise ValueError("Source identifier cannot be empty.")

        original_value = value.strip()
        source_id = original_value.rstrip("/")

        username = None
        metadata = {}

        # --------------------------------------------------
        # TELEGRAM
        # --------------------------------------------------

        if platform == "telegram":

            parsed = urlparse(source_id)

            if parsed.scheme and parsed.netloc:
                if parsed.netloc.lower() not in {
                    "t.me", "www.t.me",
                    "telegram.me", "www.telegram.me"
                }:
                    raise ValueError("Invalid Telegram channel URL.")

                source_id = parsed.path.strip("/").split("/")[0]

            if source_id.startswith("@"):
                source_id = source_id[1:]

            if not source_id:
                raise ValueError("Invalid Telegram channel identifier.")

            source_type = "channel"
            username = source_id

        # --------------------------------------------------
        # X
        # --------------------------------------------------

        elif platform == "x":

            parsed = urlparse(source_id)

            if parsed.scheme and parsed.netloc:
                if parsed.netloc.lower() not in {
                    "x.com", "www.x.com",
                    "twitter.com", "www.twitter.com"
                }:
                    raise ValueError("Invalid X profile URL.")

                source_id = parsed.path.strip("/").split("/")[0]

            if source_id.startswith("@"):
                source_id = source_id[1:]

            if not source_id:
                raise ValueError("Invalid X account identifier.")

            source_type = "account"
            username = source_id

        # --------------------------------------------------
        # YOUTUBE
        # --------------------------------------------------

        else:

            parsed = urlparse(source_id)

            if parsed.scheme and parsed.netloc:

                if parsed.netloc.lower() not in {
                    "youtube.com",
                    "www.youtube.com",
                    "m.youtube.com"
                }:
                    raise ValueError("Invalid YouTube channel URL.")

                path_parts = [
                    part for part in parsed.path.split("/")
                    if part
                ]

                if not path_parts:
                    raise ValueError(
                        "YouTube URL does not contain a channel identifier."
                    )

                prefix = path_parts[0]
                identifier = (
                    path_parts[1] if len(path_parts) > 1 else None
                )

                if prefix == "channel" and identifier:
                    source_id = identifier

                    if not YOUTUBE_CHANNEL_ID_PATTERN.fullmatch(source_id):
                        raise ValueError("Invalid YouTube channel ID.")

                    source_type = "channel_id"

                elif prefix.startswith("@") and len(prefix) > 1:
                    source_id = prefix
                    username = prefix
                    source_type = "handle"

                elif prefix == "user" and identifier:
                    source_id = identifier
                    username = identifier
                    source_type = "legacy_username"

                elif prefix == "c" and identifier:
                    source_id = identifier
                    username = identifier
                    source_type = "custom_url"

                else:
                    raise ValueError(
                        "Unsupported YouTube URL format. "
                        "Use a channel URL, handle URL, /user/ or /c/ URL."
                    )

            elif source_id.startswith("@"):

                if not YOUTUBE_HANDLE_PATTERN.fullmatch(source_id):
                    raise ValueError("Invalid YouTube handle.")

                username = source_id
                source_type = "handle"

            elif YOUTUBE_CHANNEL_ID_PATTERN.fullmatch(source_id):

                source_type = "channel_id"

            else:

                raise ValueError(
                    "Invalid YouTube source. Provide a channel ID, "
                    "@handle, channel URL, /user/ URL or /c/ URL."
                )

            metadata["identifier_type"] = source_type

        return Source(
            platform=platform,
            source_id=source_id,
            source_type=source_type,
            username=username,
            source_url=original_value,
            metadata=metadata
        )

    def select(self, request) -> SourceSelectionResult:
        """
        Select sources according to the collection request.

        Targeted mode uses request.sources.
        Discovery mode uses a registered platform provider.
        """

        platform = request.platform.lower().strip()
        mode = request.collection_mode.lower().strip()

        result = SourceSelectionResult(
            platform=platform,
            mode=mode,
            status="running"
        )

        if platform not in SUPPORTED_PLATFORMS:
            result.status = "failed"
            result.errors.append(
                f"Unsupported platform: {platform}"
            )
            return result

        if mode not in SUPPORTED_MODES:
            result.status = "failed"
            result.errors.append(
                f"Unsupported collection mode: {mode}"
            )
            return result

        try:

            if mode == "targeted":

                if not request.sources:
                    result.status = "failed"
                    result.errors.append(
                        "No targeted sources were provided."
                    )
                    return result

                for value in request.sources:
                    try:
                        source = self.normalize_source(platform, value)
                        result.sources.append(source)

                    except ValueError as error:
                        result.errors.append(
                            f"Invalid source '{value}': {error}"
                        )

                result.update_counts()

                if not result.sources:
                    result.status = "failed"
                    return result

            elif mode == "discovery":

                provider = self.discovery_providers.get(platform)

                if provider is None:
                    result.status = "failed"
                    result.errors.append(
                        f"Source discovery is not yet implemented "
                        f"for platform: {platform}"
                    )
                    return result

                discovered_sources = provider.discover(request)

                if not isinstance(discovered_sources, list):
                    raise ValueError(
                        "Discovery provider must return a list."
                    )

                result.sources = [
                    source for source in discovered_sources
                    if isinstance(source, Source)
                    and source.platform == platform
                    and source.source_id
                ]

                result.update_counts()

                result.sources = result.sources[:request.max_sources]

                if not result.sources:
                    result.status = "failed"
                    result.errors.append(
                        "No relevant sources were discovered."
                    )
                    return result

            result.status = (
                "completed" if result.sources else "failed"
            )

        except Exception as error:

            result.status = "failed"
            result.errors.append(
                f"Source selection error: "
                f"{type(error).__name__}: {error}"
            )

        return result


"""
SocialWatch - YouTube Targeted Collector

Synthetic-only YouTube collector for testing targeted collection.
Uses the common SourceSelectionEngine and BaseCollector framework.

No YouTube API credentials or external packages are required.
"""

import re
from dataclasses import replace
from datetime import datetime, timezone

from collectors.base_collector import (
    BaseCollector,
    CollectionResult,
    CollectedPost,
)

from collectors.source_selection import SourceSelectionEngine

from collectors.youtube_synthetic_generator import generate_demo_data


class YouTubeCollector(BaseCollector):
    """Collect synthetic YouTube videos from selected channels."""

    def __init__(self, seed=42):
        super().__init__("youtube")
        self.seed = seed
        self.source_engine = SourceSelectionEngine()

    @staticmethod
    def _extract_synthetic_channel_id(value):
        """
        Extract a synthetic channel ID from:
        - SIM-YT-CHANNEL-001
        - https://www.youtube.com/channel/SIM-YT-CHANNEL-001
        """

        if not isinstance(value, str):
            return None

        value = value.strip().rstrip("/")

        pattern = r"SIM-YT-CHANNEL-\d{3}"

        if re.fullmatch(pattern, value, re.IGNORECASE):
            return value.upper()

        match = re.search(
            r"/channel/(SIM-YT-CHANNEL-\d{3})(?:/|$)",
            value,
            re.IGNORECASE,
        )

        if match:
            return match.group(1).upper()

        return None

    @staticmethod
    def _parse_published_at(value):
        """Convert an ISO timestamp into a timezone-aware datetime."""

        timestamp = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)

        return timestamp.astimezone(timezone.utc)

    @staticmethod
    def _matches_filters(video, keywords, regex_patterns):
        """
        Match title and description using OR logic.

        A video matches when:
        - At least one keyword matches, OR
        - At least one regex pattern matches.

        If no filters are provided, all videos match.
        """

        searchable_text = (
            f"{video.get('title', '')}\n"
            f"{video.get('description', '')}\n"
            f"{video.get('text', '')}"
        )

        searchable_lower = searchable_text.casefold()

        keyword_matches = [
            keyword
            for keyword in keywords
            if keyword.casefold() in searchable_lower
        ]

        regex_matches = [
            pattern
            for pattern in regex_patterns
            if re.search(
                pattern,
                searchable_text,
                re.IGNORECASE,
            )
        ]

        matched = (
            not keywords and not regex_patterns
        ) or bool(keyword_matches or regex_matches)

        return matched, keyword_matches, regex_matches

    def _prepare_sources(self, request, channels):
        """
        Convert supported synthetic channel IDs into handles.

        The common source engine already supports YouTube handles.
        This adapter allows our synthetic channel IDs to work
        without changing the shared source-selection engine.
        """

        channel_by_id = {
            channel["channel_id"].casefold(): channel
            for channel in channels
        }

        prepared_sources = []

        for value in request.sources:

            synthetic_id = self._extract_synthetic_channel_id(value)

            if synthetic_id:
                channel = channel_by_id.get(synthetic_id.casefold())

                if channel:
                    prepared_sources.append(channel["username"])
                else:
                    # Preserve an unknown synthetic ID so that
                    # it can be reported as an invalid source.
                    prepared_sources.append(value)

            else:
                prepared_sources.append(value)

        return prepared_sources

    def collect(self, request):
        """Collect videos from the selected synthetic YouTube channels."""

        self.validate_request(request)

        result = CollectionResult(
            platform="youtube",
            status="running",
        )

        if request.collection_mode != "targeted":
            result.status = "failed"
            result.errors.append(
                "YouTube synthetic collector currently supports "
                "targeted collection only."
            )
            result.update_counts()
            return result

        try:
            # Generate deterministic synthetic data.
            data = generate_demo_data(
                topic=request.topic,
                start_date=request.start_date,
                end_date=request.end_date,
                seed=self.seed,
            )

            channels = data["channels"]
            videos = data["videos"]

            # Convert synthetic IDs to handles before using
            # the common source-selection engine.
            prepared_sources = self._prepare_sources(
                request,
                channels,
            )

            selection_request = replace(
                request,
                sources=prepared_sources,
            )

            selection = self.source_engine.select(
                selection_request
            )

            result.errors.extend(selection.errors)

            if selection.status != "completed":
                result.status = "failed"
                result.update_counts()
                return result

            # Resolve selected handles to synthetic channels.
            channel_by_username = {
                channel["username"].casefold(): channel
                for channel in channels
            }

            selected_channels = []

            for source in selection.sources:

                username = source.username or source.source_id

                channel = channel_by_username.get(
                    username.casefold()
                )

                if channel is None:
                    result.errors.append(
                        f"Selected source '{source.source_id}' "
                        "does not exist in the synthetic dataset."
                    )
                    continue

                selected_channels.append(channel)

            if not selected_channels:
                result.status = "failed"
                result.update_counts()
                return result

            selected_channel_ids = {
                channel["channel_id"]
                for channel in selected_channels
            }

            start_date = datetime.strptime(
                request.start_date,
                "%Y-%m-%d",
            ).date()

            end_date = datetime.strptime(
                request.end_date,
                "%Y-%m-%d",
            ).date()

            # Prepare per-channel statistics.
            for channel in selected_channels:
                result.channel_stats[channel["username"]] = {
                    "channel_id": channel["channel_id"],
                    "display_name": channel["display_name"],
                    "videos_available": 0,
                    "videos_examined": 0,
                    "videos_matched": 0,
                }

            # Process videos.
            for video in videos:

                if video["channel_id"] not in selected_channel_ids:
                    continue

                published_at = self._parse_published_at(
                    video["published_at"]
                )

                if not (
                    start_date
                    <= published_at.date()
                    <= end_date
                ):
                    continue

                channel_stats = result.channel_stats[
                    video["username"]
                ]

                channel_stats["videos_available"] += 1
                channel_stats["videos_examined"] += 1

                matched, keyword_matches, regex_matches = (
                    self._matches_filters(
                        video,
                        request.keywords,
                        request.regex_patterns,
                    )
                )

                if not matched:
                    continue

                channel_stats["videos_matched"] += 1

                metadata = video.get("metadata", {})

                post = CollectedPost(
                    platform="youtube",
                    external_post_id=video["video_id"],
                    external_account_id=video["channel_id"],
                    username=video["username"],
                    display_name=video["display_name"],
                    text=video["text"],
                    published_at=video["published_at"],
                    post_url=video["video_url"],
                    likes=video.get("likes", 0),
                    shares=video.get("shares", 0),
                    views=video.get("views", 0),
                    comments=video.get("comments", 0),
                    media_type=video.get("media_type", "video"),
                    media_urls=video.get("media_urls", []),
                    language=video.get("language", "en"),
                    source_type="synthetic",
                    raw_metadata={
                        "title": video["title"],
                        "description": video["description"],
                        "video_id": video["video_id"],
                        "channel_id": video["channel_id"],
                        "channel_subscribers": metadata.get(
                            "channel_subscribers"
                        ),
                        "channel_account_created_at": metadata.get(
                            "channel_account_created_at"
                        ),
                        "coordination_group": metadata.get(
                            "coordination_group"
                        ),
                        "video_category": metadata.get(
                            "video_category"
                        ),
                        "synthetic": True,
                        "match_type": (
                            "keyword_and_regex"
                            if keyword_matches and regex_matches
                            else "keyword"
                            if keyword_matches
                            else "regex"
                            if regex_matches
                            else "no_filter"
                        ),
                        "keyword_matches": keyword_matches,
                        "regex_matches": regex_matches,
                    },
                )

                result.posts.append(post)

            # Validate all collected records.
            valid_posts, post_errors = self.validate_posts(
                result.posts
            )

            result.posts = valid_posts
            result.errors.extend(post_errors)

            result.update_counts()

            if result.errors and result.posts:
                result.status = "partial"
            elif result.errors:
                result.status = "failed"
            else:
                result.status = "completed"

            return result

        except Exception as error:
            result.errors.append(
                f"YouTube collection error: "
                f"{type(error).__name__}: {error}"
            )

            result.status = "failed"
            result.update_counts()

            return result

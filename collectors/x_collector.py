"""
SocialWatch - X Synthetic Sample Collector

Uses SocialWatch's existing synthetic data generator.
This collector does NOT access X or collect real posts.

It uses the shared SourceSelectionEngine to select X accounts,
then filters synthetic X posts by selected accounts, date,
keywords and regex patterns.
"""

import re
from datetime import datetime, time, timezone

from collectors.base_collector import (
    BaseCollector,
    CollectionRequest,
    CollectionResult,
    CollectedPost,
)
from collectors.source_selection import SourceSelectionEngine
from collectors.synthetic_generator import generate_demo_data


class XCollector(BaseCollector):
    """Collect controlled synthetic X posts for pipeline testing."""

    def __init__(self, seed=42):
        super().__init__("x")
        self.seed = seed
        self.source_selection_engine = SourceSelectionEngine()

    @staticmethod
    def match_keywords(text, keywords):
        """Match complete keywords or phrases with flexible whitespace."""
        if not text or not keywords:
            return []

        matches = []
        for keyword in keywords:
            keyword = keyword.strip()
            if not keyword:
                continue

            escaped = re.escape(keyword).replace(r"\ ", r"\s+")
            pattern = re.compile(
                rf"(?<!\w){escaped}(?!\w)",
                re.IGNORECASE | re.UNICODE,
            )
            if pattern.search(text):
                matches.append(keyword)

        return matches

    @staticmethod
    def match_regex(text, compiled_patterns):
        """Return regex patterns that match the supplied text."""
        if not text:
            return []

        return [
            pattern_text
            for pattern_text, compiled_pattern in compiled_patterns
            if compiled_pattern.search(text)
        ]

    @staticmethod
    def parse_timestamp(value):
        """Parse an ISO timestamp and normalise it to UTC."""
        timestamp = datetime.fromisoformat(value)
        if timestamp.tzinfo is None:
            return timestamp.replace(tzinfo=timezone.utc)
        return timestamp.astimezone(timezone.utc)

    @staticmethod
    def normalise_account_identifier(value):
        """Normalise a username or account ID for comparison."""
        if value is None:
            return ""

        value = str(value).strip()
        if value.startswith("@"):
            value = value[1:]

        return value.casefold()

    def collect(self, request: CollectionRequest) -> CollectionResult:
        """Generate, select, filter and standardise synthetic X posts."""
        self.validate_request(request)

        result = CollectionResult(platform="x", status="running")
        result.match_stats = {
            "synthetic_x_available": 0,
            "selected_account_count": 0,
            "scanned": 0,
            "matched": 0,
            "keyword_only": 0,
            "regex_only": 0,
            "both_matches": 0,
        }

        # Resolve targeted X sources through the shared source engine.
        selection = self.source_selection_engine.select(request)
        if selection.status != "completed":
            result.status = "failed"
            result.errors.extend(selection.errors)
            result.update_counts()
            return result

        selected_identifiers = {
            self.normalise_account_identifier(source.source_id)
            for source in selection.sources
        }

        if not selected_identifiers:
            result.status = "failed"
            result.errors.append("No valid X accounts were selected.")
            result.update_counts()
            return result

        if not request.keywords and not request.regex_patterns:
            result.status = "failed"
            result.errors.append(
                "At least one keyword or regex pattern is required."
            )
            result.update_counts()
            return result

        compiled_patterns = [
            (pattern, re.compile(pattern, re.IGNORECASE))
            for pattern in request.regex_patterns
        ]

        try:
            # The shared generator expects date objects, while the request
            # stores dates as YYYY-MM-DD strings.
            request_start_date = datetime.strptime(
                request.start_date, "%Y-%m-%d"
            ).date()
            request_end_date = datetime.strptime(
                request.end_date, "%Y-%m-%d"
            ).date()

            generated = generate_demo_data(
                topic=request.topic,
                start_date=request_start_date,
                end_date=request_end_date,
                seed=self.seed,
            )

            accounts = {
                str(account["external_account_id"]): account
                for account in generated["accounts"]
                if account.get("external_account_id") is not None
            }

            x_posts = [
                post
                for post in generated["posts"]
                if str(post.get("platform", "")).lower() == "x"
            ]
            result.match_stats["synthetic_x_available"] = len(x_posts)

            # Resolve selected accounts using the identifiers available
            # on generated X posts. This supports usernames even if the
            # generator's account records do not contain a username field.
            selected_account_ids = set()
            for sample in x_posts:
                account_id = str(sample.get("external_account_id") or "")
                username_key = self.normalise_account_identifier(
                    sample.get("username")
                )
                account_id_key = self.normalise_account_identifier(account_id)

                if (
                    username_key in selected_identifiers
                    or account_id_key in selected_identifiers
                ):
                    if account_id:
                        selected_account_ids.add(account_id)

            # Keep only posts belonging to selected accounts.
            selected_x_posts = [
                post
                for post in x_posts
                if str(post.get("external_account_id") or "")
                in selected_account_ids
            ]
            result.match_stats["selected_account_count"] = len(
                selected_account_ids
            )

            if not selected_account_ids:
                result.status = "completed"
                result.errors.append(
                    "No generated synthetic X accounts matched the selected "
                    "usernames or account IDs. Check the selected sources "
                    "against the synthetic account data."
                )
                result.update_counts()
                return result

            start_date = datetime.combine(
                request_start_date,
                time.min,
                tzinfo=timezone.utc,
            )
            end_date = datetime.combine(
                request_end_date,
                time.max,
                tzinfo=timezone.utc,
            )

            for sample in selected_x_posts:
                published_at = self.parse_timestamp(sample["published_at"])
                if published_at < start_date or published_at > end_date:
                    continue

                result.match_stats["scanned"] += 1
                text = sample.get("text") or ""
                if not text.strip():
                    continue

                keyword_matches = self.match_keywords(text, request.keywords)
                regex_matches = self.match_regex(text, compiled_patterns)

                # OR logic: keyword OR regex match is sufficient.
                if not keyword_matches and not regex_matches:
                    continue

                account_id = str(sample.get("external_account_id") or "")
                account = accounts.get(account_id, {})
                match_type = (
                    "both"
                    if keyword_matches and regex_matches
                    else "keyword"
                    if keyword_matches
                    else "regex"
                )

                post = CollectedPost(
                    platform="x",
                    external_post_id=str(sample["external_post_id"]),
                    external_account_id=account_id,
                    username=sample.get("username") or account.get("username") or "unknown",
                    display_name=account.get("display_name"),
                    text=text,
                    published_at=published_at.isoformat(),
                    post_url=sample.get("url"),
                    likes=sample.get("likes", 0) or 0,
                    shares=sample.get("shares", 0) or 0,
                    views=sample.get("views", 0) or 0,
                    comments=sample.get("comments", 0) or 0,
                    media_type=sample.get("media_type"),
                    media_urls=[],
                    language=sample.get("language"),
                    source_type="synthetic",
                    raw_metadata={
                        "collector": "XCollector",
                        "data_origin": "SocialWatch synthetic generator",
                        "selected_source_ids": sorted(selected_identifiers),
                        "keyword_matches": keyword_matches,
                        "regex_matches": regex_matches,
                        "match_type": match_type,
                        "media_downloaded": False,
                    },
                )

                result.posts.append(post)
                result.match_stats["matched"] += 1

                if keyword_matches and regex_matches:
                    result.match_stats["both_matches"] += 1
                elif keyword_matches:
                    result.match_stats["keyword_only"] += 1
                else:
                    result.match_stats["regex_only"] += 1

            valid_posts, validation_errors = self.validate_posts(result.posts)
            result.posts = valid_posts
            result.errors.extend(validation_errors)

            result.status = (
                "completed_with_errors" if result.errors else "completed"
            )

        except Exception as error:
            result.errors.append(
                f"X synthetic collection error: "
                f"{type(error).__name__}: {error}"
            )
            result.status = (
                "completed_with_errors" if result.posts else "failed"
            )

        result.update_counts()
        return result

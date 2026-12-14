"""
SocialWatch - Database Repository

Handles persistence of investigations, accounts and posts.
Supports Telegram, X and YouTube, including unified investigations.
"""

import json

from database.db import get_connection


SUPPORTED_PLATFORMS = {"telegram", "x", "youtube"}
SUPPORTED_SOURCE_TYPES = {"live", "synthetic", "imported"}


def validate_collection(request, result):
    """Validate the collection request and result before database writes."""
    request.validate()

    if request.platform not in SUPPORTED_PLATFORMS:
        raise ValueError(f"Unsupported request platform: {request.platform}")

    if result.platform != request.platform:
        raise ValueError(
            f"Collection result platform '{result.platform}' does not match "
            f"requested platform '{request.platform}'."
        )

    if not isinstance(result.posts, (list, tuple)):
        raise ValueError("Collection result posts must be a list or tuple.")

    for index, post in enumerate(result.posts):
        post.validate()

        if post.platform != request.platform:
            raise ValueError(
                f"Post {index} platform '{post.platform}' does not match "
                f"requested platform '{request.platform}'."
            )

        if post.platform not in SUPPORTED_PLATFORMS:
            raise ValueError(f"Unsupported post platform: {post.platform}")

        if post.source_type not in SUPPORTED_SOURCE_TYPES:
            raise ValueError(f"Unsupported source type: {post.source_type}")

        if not isinstance(post.text, str) or not post.text.strip():
            raise ValueError(f"Post {post.external_post_id} has empty text.")

        if post.external_account_id is not None:
            if not str(post.external_account_id).strip():
                raise ValueError(
                    f"Post {post.external_post_id} has an empty account ID."
                )

        if post.media_urls is not None and not isinstance(
            post.media_urls, (list, tuple)
        ):
            raise ValueError(
                f"Post {post.external_post_id}: media_urls must be a list."
            )

        if post.raw_metadata is not None and not isinstance(
            post.raw_metadata, dict
        ):
            raise ValueError(
                f"Post {post.external_post_id}: raw_metadata must be a dictionary."
            )


def _account_profile_values(post):
    """Extract account-level attributes carried in post.raw_metadata."""
    metadata = post.raw_metadata or {}

    followers = metadata.get("channel_subscribers")
    account_created_at = metadata.get("channel_account_created_at")
    profile_image_url = metadata.get("profile_image_url")

    try:
        followers = int(followers) if followers is not None else None
        if followers is not None and followers < 0:
            followers = None
    except (TypeError, ValueError):
        followers = None

    if account_created_at is not None:
        account_created_at = str(account_created_at).strip() or None

    if profile_image_url is not None:
        profile_image_url = str(profile_image_url).strip() or None

    return followers, account_created_at, profile_image_url


def _upsert_account(connection, post, summary):
    """Create or enrich an account without overwriting known values with NULL."""
    if post.external_account_id is None:
        return None

    external_account_id = str(post.external_account_id)
    followers, account_created_at, profile_image_url = _account_profile_values(post)

    account = connection.execute(
        """
        SELECT account_id, followers, account_created_at, profile_image_url
        FROM accounts
        WHERE platform = ? AND external_account_id = ?
        """,
        (post.platform, external_account_id),
    ).fetchone()

    if account:
        account_id = account["account_id"]
        connection.execute(
            """
            UPDATE accounts
            SET
                username = COALESCE(NULLIF(?, ''), username),
                display_name = COALESCE(NULLIF(?, ''), display_name),
                followers = CASE
                    WHEN ? IS NOT NULL THEN ?
                    ELSE followers
                END,
                account_created_at = COALESCE(?, account_created_at),
                profile_image_url = COALESCE(?, profile_image_url)
            WHERE account_id = ?
            """,
            (
                post.username,
                post.display_name,
                followers,
                followers,
                account_created_at,
                profile_image_url,
                account_id,
            ),
        )
        return account_id

    account_metadata = {
        "display_name": post.display_name,
        "collector": post.platform,
    }

    raw_metadata = post.raw_metadata or {}
    for key in (
        "channel_subscribers",
        "channel_account_created_at",
        "coordination_group",
        "synthetic",
    ):
        if key in raw_metadata:
            account_metadata[key] = raw_metadata[key]

    cursor = connection.execute(
        """
        INSERT INTO accounts (
            platform,
            external_account_id,
            username,
            display_name,
            account_created_at,
            profile_image_url,
            followers,
            source_type,
            metadata_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            post.platform,
            external_account_id,
            post.username,
            post.display_name,
            account_created_at,
            profile_image_url,
            followers if followers is not None else 0,
            post.source_type,
            json.dumps(account_metadata, ensure_ascii=False, default=str),
        ),
    )

    summary["accounts_saved"] += 1
    return cursor.lastrowid


def _empty_summary(investigation_id=None):
    return {
        "investigation_id": investigation_id,
        "accounts_saved": 0,
        "posts_saved": 0,
        "posts_reused": 0,
        "posts_skipped": 0,
        "errors": [],
    }


def _save_posts_to_investigation(connection, investigation_id, request, result):
    """Persist a validated collection into an existing investigation."""
    summary = _empty_summary(investigation_id)

    for index, post in enumerate(result.posts):
        savepoint = f"post_save_{index}"
        connection.execute(f"SAVEPOINT {savepoint}")

        try:
            account_id = _upsert_account(connection, post, summary)

            external_post_id = (
                str(post.external_post_id)
                if post.external_post_id is not None
                else None
            )

            existing_post = None
            if external_post_id:
                is_legacy_synthetic = (
                    post.source_type == "synthetic"
                    and external_post_id.startswith("SIM-POST-")
                    and external_post_id.removeprefix("SIM-POST-").isdigit()
                )

                if is_legacy_synthetic:
                    existing_post = connection.execute(
                        """
                        SELECT post_id, account_id, text, published_at
                        FROM posts
                        WHERE investigation_id = ?
                          AND platform = ?
                          AND external_post_id = ?
                        LIMIT 1
                        """,
                        (investigation_id, post.platform, external_post_id),
                    ).fetchone()
                else:
                    existing_post = connection.execute(
                        """
                        SELECT post_id, account_id, text, published_at
                        FROM posts
                        WHERE platform = ?
                          AND external_post_id = ?
                        ORDER BY post_id
                        LIMIT 1
                        """,
                        (post.platform, external_post_id),
                    ).fetchone()

            if existing_post:
                same_content = (
                    existing_post["text"] == post.text
                    and existing_post["published_at"] == post.published_at
                    and existing_post["account_id"] == account_id
                )

                if not same_content:
                    raise ValueError(
                        f"Post ID collision detected: "
                        f"{post.platform}/{external_post_id}. "
                        "Existing post has different content, "
                        "timestamp, or account identity."
                    )

                existing_post_id = existing_post["post_id"]
                link_cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO investigation_posts (
                        investigation_id, post_id
                    )
                    VALUES (?, ?)
                    """,
                    (investigation_id, existing_post_id),
                )

                if link_cursor.rowcount == 1:
                    summary["posts_reused"] += 1
                else:
                    summary["posts_skipped"] += 1

                connection.execute(f"RELEASE SAVEPOINT {savepoint}")
                continue

            post_cursor = connection.execute(
                """
                INSERT INTO posts (
                    investigation_id,
                    platform,
                    external_post_id,
                    account_id,
                    username,
                    text,
                    published_at,
                    url,
                    likes,
                    shares,
                    views,
                    comments,
                    media_type,
                    media_urls_json,
                    language,
                    source_type,
                    raw_metadata_json
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?
                )
                """,
                (
                    investigation_id,
                    post.platform,
                    external_post_id,
                    account_id,
                    post.username,
                    post.text,
                    post.published_at,
                    post.post_url,
                    post.likes,
                    post.shares,
                    post.views,
                    post.comments,
                    post.media_type,
                    json.dumps(post.media_urls or [], ensure_ascii=False),
                    post.language,
                    post.source_type,
                    json.dumps(
                        post.raw_metadata or {},
                        ensure_ascii=False,
                        default=str,
                    ),
                ),
            )

            new_post_id = post_cursor.lastrowid
            connection.execute(
                """
                INSERT OR IGNORE INTO investigation_posts (
                    investigation_id, post_id
                )
                VALUES (?, ?)
                """,
                (investigation_id, new_post_id),
            )

            summary["posts_saved"] += 1
            connection.execute(f"RELEASE SAVEPOINT {savepoint}")

        except Exception as error:
            connection.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
            connection.execute(f"RELEASE SAVEPOINT {savepoint}")
            summary["errors"].append(
                f"Post {getattr(post, 'external_post_id', 'unknown')}: "
                f"{type(error).__name__}: {error}"
            )

    return summary


def create_investigation(topic, start_date, end_date, platforms):
    """
    Create one running investigation for one or more selected platforms.

    Returns the new investigation_id.
    """
    if not isinstance(topic, str) or not topic.strip():
        raise ValueError("Investigation topic must be a non-empty string.")

    if not isinstance(start_date, str) or not start_date.strip():
        raise ValueError("start_date must be a non-empty YYYY-MM-DD string.")

    if not isinstance(end_date, str) or not end_date.strip():
        raise ValueError("end_date must be a non-empty YYYY-MM-DD string.")

    if not isinstance(platforms, (list, tuple)) or not platforms:
        raise ValueError("At least one platform must be selected.")

    normalised_platforms = []
    for platform in platforms:
        if not isinstance(platform, str):
            raise ValueError("Each platform must be a string.")
        platform = platform.strip().lower()
        if platform not in SUPPORTED_PLATFORMS:
            raise ValueError(f"Unsupported platform: {platform}")
        if platform not in normalised_platforms:
            normalised_platforms.append(platform)

    # Validate date format and ordering.
    from datetime import datetime
    try:
        start = datetime.strptime(start_date, "%Y-%m-%d").date()
        end = datetime.strptime(end_date, "%Y-%m-%d").date()
    except ValueError as error:
        raise ValueError("Dates must use YYYY-MM-DD format.") from error

    if start > end:
        raise ValueError("start_date cannot be later than end_date.")

    connection = get_connection()
    try:
        with connection:
            cursor = connection.execute(
                """
                INSERT INTO investigations
                (topic, start_date, end_date, platforms, status)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    topic.strip(),
                    start_date,
                    end_date,
                    json.dumps(normalised_platforms),
                    "running",
                ),
            )
            return cursor.lastrowid
    finally:
        connection.close()


def add_collection_to_investigation(investigation_id, request, result):
    """
    Add one platform's collection result to an existing investigation.

    The investigation must have been created with that platform in its
    platforms list. The caller finalizes the investigation after all
    selected platforms have been attempted.
    """
    validate_collection(request, result)

    connection = get_connection()
    try:
        with connection:
            investigation = connection.execute(
                """
                SELECT topic, start_date, end_date, platforms, status
                FROM investigations
                WHERE investigation_id = ?
                """,
                (investigation_id,),
            ).fetchone()

            if investigation is None:
                raise ValueError(
                    f"Investigation {investigation_id} does not exist."
                )

            if investigation["status"] != "running":
                raise ValueError(
                    "Collections can only be added to a running investigation."
                )

            try:
                planned_platforms = json.loads(investigation["platforms"])
            except (TypeError, json.JSONDecodeError) as error:
                raise ValueError(
                    "Investigation has an invalid platforms value."
                ) from error

            if request.platform not in planned_platforms:
                raise ValueError(
                    f"Platform '{request.platform}' was not selected "
                    "for this investigation."
                )

            if request.topic != investigation["topic"]:
                raise ValueError("Request topic does not match the investigation.")

            if (
                request.start_date != investigation["start_date"]
                or request.end_date != investigation["end_date"]
            ):
                raise ValueError(
                    "Request date range does not match the investigation."
                )

            summary = _save_posts_to_investigation(
                connection,
                investigation_id,
                request,
                result,
            )

            return summary
    finally:
        connection.close()


def finalize_investigation(investigation_id, collection_results):
    """
    Finalize a unified investigation after all selected platform attempts.

    collection_results is a mapping: platform -> CollectionResult.
    Any failed/partial platform or persistence error results in
    completed_with_errors.
    """
    if not isinstance(collection_results, dict):
        raise ValueError("collection_results must be a platform-to-result dictionary.")

    connection = get_connection()
    try:
        with connection:
            investigation = connection.execute(
                """
                SELECT platforms, status
                FROM investigations
                WHERE investigation_id = ?
                """,
                (investigation_id,),
            ).fetchone()

            if investigation is None:
                raise ValueError(
                    f"Investigation {investigation_id} does not exist."
                )

            if investigation["status"] != "running":
                raise ValueError("Only running investigations can be finalized.")

            planned_platforms = json.loads(investigation["platforms"])
            attempted_platforms = {
                str(platform).strip().lower()
                for platform in collection_results
            }

            missing = set(planned_platforms) - attempted_platforms
            if missing:
                raise ValueError(
                    "Cannot finalize: collection attempts are missing for "
                    + ", ".join(sorted(missing))
                )

            statuses = []
            for platform in planned_platforms:
                result = collection_results[platform]
                if getattr(result, "platform", None) != platform:
                    raise ValueError(
                        f"Result platform mismatch for '{platform}'."
                    )
                statuses.append(getattr(result, "status", "failed"))

            has_errors = any(
                status not in {"completed"}
                for status in statuses
            )

            final_status = (
                "completed_with_errors" if has_errors else "completed"
            )

            connection.execute(
                """
                UPDATE investigations
                SET status = ?
                WHERE investigation_id = ?
                """,
                (final_status, investigation_id),
            )

            return final_status
    finally:
        connection.close()


def save_collection(request, result):
    """
    Backwards-compatible single-platform save workflow.

    Creates a new one-platform investigation and persists the result.
    Reliable IDs are globally deduplicated; legacy numeric synthetic IDs
    remain investigation-scoped.
    """
    validate_collection(request, result)

    investigation_id = create_investigation(
        topic=request.topic,
        start_date=request.start_date,
        end_date=request.end_date,
        platforms=[request.platform],
    )

    summary = add_collection_to_investigation(
        investigation_id,
        request,
        result,
    )

    # Preserve the legacy behaviour: a persistence error takes precedence;
    # otherwise use the collector's status.
    final_status = (
        "completed_with_errors"
        if summary["errors"] or result.status != "completed"
        else "completed"
    )

    connection = get_connection()
    try:
        with connection:
            connection.execute(
                """
                UPDATE investigations
                SET status = ?
                WHERE investigation_id = ?
                """,
                (final_status, investigation_id),
            )
    finally:
        connection.close()

    return summary

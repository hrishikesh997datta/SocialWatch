
"""
SocialWatch - YouTube Synthetic Data Generator

Purpose:
- Generate fictional YouTube channels and videos.
- Simulate coordinated campaigns and organic discussions.
- Support targeted collection testing.
- Support narrative and coordination analysis.
- Provide ground-truth labels for evaluation.

No YouTube API credentials or external packages are required.
"""

import hashlib
import random

from datetime import datetime, date, time, timedelta, timezone


# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

PLATFORM = "YouTube"

COORDINATED_CHANNELS_PER_GROUP = 3
COORDINATION_GROUPS = 4

ORGANIC_CHANNEL_COUNT = 8

VIDEOS_PER_COORDINATION_GROUP = 20
ORGANIC_VIDEO_COUNT = 120

TOTAL_CHANNELS = (
    COORDINATION_GROUPS * COORDINATED_CHANNELS_PER_GROUP
    + ORGANIC_CHANNEL_COUNT
)

TOTAL_VIDEOS = (
    COORDINATION_GROUPS * VIDEOS_PER_COORDINATION_GROUP
    + ORGANIC_VIDEO_COUNT
)


# ---------------------------------------------------------
# NARRATIVE TEMPLATES
# ---------------------------------------------------------

NARRATIVES = {
    "financial_instability": [
        "{topic} is facing serious financial challenges.",
        "Is {topic} running out of money?",
        "People are questioning the financial stability of {topic}.",
        "Discussion about the financial position of {topic} is increasing."
    ],

    "withdrawal_panic": [
        "Should customers withdraw their deposits from {topic}?",
        "A warning about deposits at {topic} is circulating online.",
        "People are discussing whether to withdraw money from {topic}.",
        "Claims about the safety of deposits at {topic} are spreading."
    ],

    "service_disruption": [
        "{topic} online services are reportedly unavailable.",
        "Customers are discussing login problems with {topic}.",
        "Is {topic} experiencing a service disruption?",
        "Users are reporting problems accessing {topic} services."
    ],

    "customer_support": [
        "Customers are discussing support services at {topic}.",
        "Has anyone received a response from {topic} support?",
        "People are sharing their experiences with {topic}.",
        "Customer service at {topic} is being discussed online."
    ]
}


# ---------------------------------------------------------
# DATE HANDLING
# ---------------------------------------------------------

def normalize_date(value):
    """
    Convert a YYYY-MM-DD string, date or datetime
    into a UTC-aware datetime.
    """

    if isinstance(value, str):
        try:
            value = datetime.strptime(
                value.strip(),
                "%Y-%m-%d"
            ).date()

        except ValueError:
            raise ValueError(
                "Date strings must use YYYY-MM-DD format."
            )

    if isinstance(value, datetime):

        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)

        return value.astimezone(timezone.utc)

    if isinstance(value, date):

        return datetime.combine(
            value,
            time.min,
            tzinfo=timezone.utc
        )

    raise TypeError(
        "Date must be a YYYY-MM-DD string, date or datetime object."
    )


def random_timestamp(start, end, rng=None):
    """
    Generate a random timestamp within the date range.

    IMPORTANT:
    Uses the supplied random generator so timestamps
    remain reproducible when the same seed is used.
    """

    if rng is None:
        rng = random

    seconds = int((end - start).total_seconds())

    if seconds <= 0:
        return start

    return start + timedelta(
        seconds=rng.randint(0, seconds)
    )


# ---------------------------------------------------------
# CHANNEL GENERATION
# ---------------------------------------------------------

def generate_channels_with_rng(rng):
    """
    Generate fictional YouTube channels using the
    supplied random generator.
    """

    channels = []
    channel_lookup = {}

    # Four coordinated campaign groups.
    for group_number in range(1, COORDINATION_GROUPS + 1):

        group_id = f"YT-CL-{group_number:03d}"

        for member in range(
            1,
            COORDINATED_CHANNELS_PER_GROUP + 1
        ):

            channel_number = (
                (group_number - 1)
                * COORDINATED_CHANNELS_PER_GROUP
                + member
            )

            channel_id = (
                f"SIM-YT-CHANNEL-{channel_number:03d}"
            )

            channel = {
                "platform": "youtube",
                "external_account_id": channel_id,
                "channel_id": channel_id,

                "username": (
                    f"@sim_channel_{channel_number:03d}"
                ),

                "display_name": (
                    f"Demo YouTube Channel {channel_number:03d}"
                ),

                "source_type": "synthetic",

                "account_created_at": (
                    date(2025, 1, 1)
                    + timedelta(days=channel_number * 15)
                ).isoformat(),

                "subscribers": rng.randint(100, 50000),

                "channel_url": (
                    f"https://www.youtube.com/"
                    f"@sim_channel_{channel_number:03d}"
                ),

                "coordination_group": group_id,

                "metadata": {
                    "synthetic": True,
                    "channel_category": "general"
                }
            }

            channels.append(channel)
            channel_lookup[channel_id] = channel

    # Eight independent organic channels.
    for number in range(1, ORGANIC_CHANNEL_COUNT + 1):

        channel_number = (
            COORDINATION_GROUPS
            * COORDINATED_CHANNELS_PER_GROUP
            + number
        )

        channel_id = (
            f"SIM-YT-CHANNEL-{channel_number:03d}"
        )

        channel = {
            "platform": "youtube",
            "external_account_id": channel_id,
            "channel_id": channel_id,

            "username": f"@organic_channel_{number:03d}",

            "display_name": (
                f"Organic YouTube Channel {number:03d}"
            ),

            "source_type": "synthetic",

            "account_created_at": (
                date(2024, 1, 1)
                + timedelta(days=number * 30)
            ).isoformat(),

            "subscribers": rng.randint(100, 100000),

            "channel_url": (
                f"https://www.youtube.com/"
                f"@organic_channel_{number:03d}"
            ),

            "coordination_group": None,

            "metadata": {
                "synthetic": True,
                "channel_category": "general"
            }
        }

        channels.append(channel)
        channel_lookup[channel_id] = channel

    return channels, channel_lookup


# Backward-compatible helper.
def generate_channels(seed=42):
    """
    Generate channels independently.

    Existing callers can continue using generate_channels().
    """

    rng = random.Random(seed)

    return generate_channels_with_rng(rng)


# ---------------------------------------------------------
# VIDEO GENERATION
# ---------------------------------------------------------

def generate_demo_data(
    topic,
    start_date,
    end_date,
    seed=42
):
    """
    Generate synthetic YouTube channels and videos.

    Returns:
        channels:
            Synthetic YouTube channel records.

        videos:
            Synthetic YouTube video records.

        ground_truth:
            Narrative and coordination labels.
    """

    if not isinstance(topic, str) or not topic.strip():
        raise ValueError("Topic cannot be empty.")

    topic = topic.strip()

    # Determine whether the end input represents a complete date.
    end_is_date_only = (
        (
            isinstance(end_date, date)
            and not isinstance(end_date, datetime)
        )
        or isinstance(end_date, str)
    )

    start = normalize_date(start_date)
    end = normalize_date(end_date)

    # Include the entire end date for date-only inputs.
    if end_is_date_only:
        end = (
            end
            + timedelta(days=1)
            - timedelta(microseconds=1)
        )

    if start > end:
        raise ValueError(
            "Start date cannot be after end date."
        )

    # Use ONE local random generator for the entire dataset.
    # This ensures reproducibility across repeated runs.
    rng = random.Random(seed)

    channels, channel_lookup = generate_channels_with_rng(rng)

    videos = []
    ground_truth = {}

    # -----------------------------------------------------
    # VIDEO CREATION HELPER
    # -----------------------------------------------------

    def add_video(
        channel,
        title,
        description,
        timestamp,
        narrative,
        group=None
    ):
        """Create one synthetic YouTube video."""

        channel_id = channel["channel_id"]

        # Stable identity: same input data produces same ID.
        identity = (
            f"youtube|"
            f"{channel_id}|"
            f"{timestamp.isoformat()}|"
            f"{title}|"
            f"{description}"
        )

        video_hash = hashlib.sha256(
            identity.encode("utf-8")
        ).hexdigest()[:16]

        video_id = f"SIM-YT-VIDEO-{video_hash}"

        video_url = (
            f"https://www.youtube.com/watch?v={video_id}"
        )

        video = {
            "platform": "youtube",

            "external_post_id": video_id,
            "video_id": video_id,

            "external_account_id": channel_id,
            "channel_id": channel_id,

            "username": channel["username"],
            "display_name": channel["display_name"],

            "title": title,
            "description": description,

            "text": f"{title}\n{description}",

            "published_at": timestamp.isoformat(),

            "url": video_url,
            "video_url": video_url,

            "likes": rng.randint(0, 5000),
            "views": rng.randint(100, 100000),
            "comments": rng.randint(0, 1000),

            "shares": 0,

            "media_type": "video",
            "thumbnail_url": None,
            "media_urls": [],

            "language": "en",
            "source_type": "synthetic",

            "metadata": {
                "synthetic": True,
                "video_category": "discussion",
                "channel_subscribers": channel["subscribers"],
                "channel_account_created_at": channel["account_created_at"],
                "coordination_group": group
            }
        }

        videos.append(video)

        ground_truth[video_id] = {
            "narrative": narrative,
            "coordination_group": group,
            "channel_id": channel_id
        }

    # -----------------------------------------------------
    # COORDINATED CAMPAIGNS
    # -----------------------------------------------------

    for group_number in range(1, COORDINATION_GROUPS + 1):

        group_id = f"YT-CL-{group_number:03d}"

        narrative = list(NARRATIVES.keys())[
            (group_number - 1) % len(NARRATIVES)
        ]

        group_channels = [
            channel for channel in channels
            if channel["coordination_group"] == group_id
        ]

        # IMPORTANT: use local rng, not global random.
        campaign_start = random_timestamp(
            start,
            end,
            rng
        )

        for video_number in range(
            VIDEOS_PER_COORDINATION_GROUP
        ):

            channel = group_channels[
                video_number % len(group_channels)
            ]

            template = rng.choice(
                NARRATIVES[narrative]
            )

            title = template.format(topic=topic)

            description = (
                f"This is a fictional discussion about {topic}. "
                f"The content is generated for SocialWatch testing. "
                f"Campaign reference: {group_id}."
            )

            timestamp = campaign_start + timedelta(
                minutes=video_number * 3
            )

            timestamp = min(timestamp, end)

            add_video(
                channel=channel,
                title=title,
                description=description,
                timestamp=timestamp,
                narrative=narrative,
                group=group_id
            )

    # -----------------------------------------------------
    # ORGANIC DISCUSSIONS
    # -----------------------------------------------------

    organic_channels = [
        channel for channel in channels
        if channel["coordination_group"] is None
    ]

    for _ in range(ORGANIC_VIDEO_COUNT):

        channel = rng.choice(organic_channels)

        narrative = rng.choice(
            list(NARRATIVES.keys())
        )

        template = rng.choice(
            NARRATIVES[narrative]
        )

        title = template.format(topic=topic)

        description = (
            f"An independently generated fictional discussion "
            f"concerning {topic}. "
            f"This video is part of SocialWatch test data."
        )

        # IMPORTANT: use local rng, not global random.
        timestamp = random_timestamp(
            start,
            end,
            rng
        )

        add_video(
            channel=channel,
            title=title,
            description=description,
            timestamp=timestamp,
            narrative=narrative,
            group=None
        )

    # -----------------------------------------------------
    # SORT AND RETURN
    # -----------------------------------------------------

    videos.sort(
        key=lambda item: item["published_at"]
    )

    return {
        "channels": channels,
        "videos": videos,
        "ground_truth": ground_truth
    }


# ---------------------------------------------------------
# BASIC EXECUTION TEST
# ---------------------------------------------------------

if __name__ == "__main__":

    data = generate_demo_data(
        topic="Acme Bank",
        start_date="2026-11-25",
        end_date="2026-12-12",
        seed=42
    )

    print("\n===== YOUTUBE SYNTHETIC DATA GENERATOR =====")

    print("Channels generated:", len(data["channels"]))
    print("Videos generated:", len(data["videos"]))
    print("Ground-truth records:", len(data["ground_truth"]))

    coordinated_count = sum(
        1 for item in data["ground_truth"].values()
        if item["coordination_group"] is not None
    )

    organic_count = sum(
        1 for item in data["ground_truth"].values()
        if item["coordination_group"] is None
    )

    print("Coordinated videos:", coordinated_count)
    print("Organic videos:", organic_count)

    print("\n===== REPRODUCIBILITY CHECK =====")

    second_run = generate_demo_data(
        topic="Acme Bank",
        start_date="2026-11-25",
        end_date="2026-12-12",
        seed=42
    )

    first_ids = [
        video["external_post_id"]
        for video in data["videos"]
    ]

    second_ids = [
        video["external_post_id"]
        for video in second_run["videos"]
    ]

    print("First run video count:", len(first_ids))
    print("Second run video count:", len(second_ids))
    print("Video IDs identical:", first_ids == second_ids)

    print("\n===== SAMPLE CHANNEL =====")
    print(data["channels"][0])

    print("\n===== SAMPLE VIDEO =====")
    print(data["videos"][0])

    print("\n===== SAMPLE GROUND TRUTH =====")
    print(next(iter(data["ground_truth"].items())))

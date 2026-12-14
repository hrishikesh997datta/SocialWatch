
"""
SocialWatch - Synthetic Social Media Data Generator

Creates controlled social media posts for testing:
- Narrative detection
- Coordinated activity detection
- Cross-platform analysis
- Accuracy evaluation

All generated content is fictional.
"""

import hashlib
import random
from datetime import datetime, date, time, timedelta, timezone


PLATFORMS = ["Telegram", "X", "YouTube"]


NARRATIVES = {
    "financial_instability": [
        "{topic} is running out of money.",
        "Is {topic} facing a financial crisis?",
        "Reports about the financial stability of {topic} are spreading.",
        "People are questioning the financial position of {topic}."
    ],
    "withdrawal_panic": [
        "Withdraw your money from {topic} immediately!",
        "Customers should consider withdrawing deposits from {topic}.",
        "Do not keep your savings in {topic}, according to these online claims.",
        "Share this warning about deposits at {topic}."
    ],
    "service_disruption": [
        "{topic} mobile banking services are reportedly unavailable.",
        "I am unable to access {topic} online banking.",
        "Customers are discussing login problems with {topic}.",
        "Has anyone else experienced a service outage at {topic}?"
    ],
    "customer_support": [
        "Has anyone contacted {topic} customer support?",
        "I am waiting for a response from {topic}.",
        "Customer service at {topic} needs improvement.",
        "Looking for help with a {topic} banking issue."
    ],
    "ransomware": [
        "Reports indicate ransomware activity targeting {topic}.",
        "A ransomware group is claiming to have compromised {topic}.",
        "Security teams are investigating ransomware threats involving {topic}.",
        "Online discussions mention a possible ransomware incident at {topic}."
    ],
    "phishing": [
        "A phishing campaign is reportedly targeting customers of {topic}.",
        "Fake login pages impersonating {topic} are being discussed.",
        "Users are reporting suspicious phishing emails mentioning {topic}.",
        "A suspected smishing campaign is using the name of {topic}."
    ],
    "data_breach": [
        "Claims of customer data exposure involving {topic} are circulating.",
        "A possible data breach at {topic} is being discussed online.",
        "Reports mention leaked customer records associated with {topic}.",
        "Security researchers are investigating alleged data exposure at {topic}."
    ],
    "credential_theft": [
        "Stolen credentials associated with {topic} are reportedly circulating.",
        "Discussions mention leaked usernames and passwords linked to {topic}.",
        "An infostealer campaign may have exposed credentials belonging to {topic} users.",
        "Underground discussions mention compromised accounts associated with {topic}."
    ],
    "malware": [
        "A malware campaign is reportedly targeting users of {topic}.",
        "Researchers are discussing a possible infostealer targeting {topic}.",
        "Suspicious malicious attachments mentioning {topic} are being reported.",
        "A remote access trojan campaign may be targeting {topic}."
    ],
    "vulnerability": [
        "A newly disclosed vulnerability may affect services associated with {topic}.",
        "Security researchers are discussing a possible CVE affecting {topic}.",
        "An exposed service linked to {topic} is raising security concerns.",
        "Reports mention possible exploitation of a vulnerability affecting {topic}."
    ],
    "account_takeover": [
        "Reports mention attempted account takeovers involving {topic} customers.",
        "Customers are reporting suspicious login activity associated with {topic}.",
        "A possible credential stuffing campaign is targeting {topic}.",
        "Discussions mention unauthorized access to accounts linked to {topic}."
    ],
    "ddos": [
        "A possible DDoS campaign is targeting online services associated with {topic}.",
        "Reports mention a denial-of-service attack affecting {topic}.",
        "Users are discussing possible service disruption caused by DDoS activity at {topic}.",
        "Security teams are monitoring suspected network flooding targeting {topic}."
    ]
}


def normalize_date(value):
    """Convert date or datetime input into a UTC-aware datetime."""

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

    raise TypeError("Date must be a date or datetime object.")


def random_timestamp(start, end):
    """Generate a random timestamp within the date range."""

    seconds = int((end - start).total_seconds())

    if seconds <= 0:
        return start

    return start + timedelta(
        seconds=random.randint(0, seconds)
    )


def generate_accounts():
    """Create simulated social media accounts."""

    accounts = []
    account_lookup = {}

    # Four controlled coordination groups.
    for group_number in range(1, 5):
        for member in range(1, 6):

            platform = PLATFORMS[
                (group_number + member) % len(PLATFORMS)
            ]

            account = {
                "platform": platform,
                "external_account_id": (
                    f"SIM-{platform.upper()}-G{group_number}-{member}"
                ),
                "username": (
                    f"sim_user_g{group_number}_{member}"
                ),
                "display_name": f"Demo User {group_number}-{member}",
                "account_created_at": (
                    date(2026, 10, group_number + 1).isoformat()
                ),
                "profile_image_url": None,
                "followers": random.randint(50, 5000),
                "source_type": "synthetic",
                "metadata_json": None,
                "coordination_group": f"CL-{group_number:03d}"
            }

            accounts.append(account)
            account_lookup[account["external_account_id"]] = account

    # Forty independent organic accounts.
    for number in range(1, 41):

        platform = PLATFORMS[number % len(PLATFORMS)]

        account = {
            "platform": platform,
            "external_account_id": f"SIM-ORGANIC-{number:03d}",
            "username": f"organic_user_{number}",
            "display_name": f"Organic Demo User {number}",
            "account_created_at": (
                date(2024, 1, 1) + timedelta(days=number * 12)
            ).isoformat(),
            "profile_image_url": None,
            "followers": random.randint(10, 10000),
            "source_type": "synthetic",
            "metadata_json": None,
            "coordination_group": None
        }

        accounts.append(account)
        account_lookup[account["external_account_id"]] = account

    return accounts, account_lookup


def generate_demo_data(topic, start_date, end_date, seed=42):
    """
    Generate synthetic posts and separate ground-truth labels.

    Returns:
        accounts: Simulated account records.
        posts: Simulated social media posts.
        ground_truth: Known narrative and coordination labels.
    """

    if not isinstance(topic, str) or not topic.strip():
        raise ValueError("Topic cannot be empty.")

    start = normalize_date(start_date)
    end = normalize_date(end_date)

    if isinstance(end_date, date) and not isinstance(end_date, datetime):
        end = end + timedelta(days=1) - timedelta(microseconds=1)

    if start > end:
        raise ValueError("Start date cannot be after end date.")

    random.seed(seed)

    accounts, account_lookup = generate_accounts()

    posts = []
    ground_truth = {}

    def add_post(account, text, timestamp, narrative, group=None):

        platform = account["platform"]

        # Generate a deterministic ID from the post's identity.
        identity = (
            f"{platform}|"
            f"{account['external_account_id']}|"
            f"{timestamp.isoformat()}|"
            f"{text}"
        )

        post_hash = hashlib.sha256(
            identity.encode("utf-8")
        ).hexdigest()[:16]

        post_id = f"SIM-POST-{post_hash}"

        post = {
            "external_post_id": post_id,
            "platform": platform,
            "external_account_id": account["external_account_id"],
            "username": account["username"],
            "text": text,
            "published_at": timestamp.isoformat(),
            "url": (
                f"https://demo.socialwatch.local/"
                f"{platform.lower()}/{post_id}"
            ),
            "likes": random.randint(0, 500),
            "shares": random.randint(0, 200),
            "views": random.randint(100, 10000),
            "comments": random.randint(0, 150),
            "media_type": "text",
            "media_urls_json": None,
            "language": "en",
            "source_type": "synthetic",
            "raw_metadata_json": None
        }

        posts.append(post)

        ground_truth[post_id] = {
            "narrative": narrative,
            "coordination_group": group
        }

    # Generate controlled coordinated campaigns.
    for group_number in range(1, 5):

        group_id = f"CL-{group_number:03d}"

        narrative = list(NARRATIVES.keys())[
            (group_number - 1) % len(NARRATIVES)
        ]

        group_accounts = [
            account for account in accounts
            if account["coordination_group"] == group_id
        ]

        campaign_start = random_timestamp(start, end)

        # Eight posts per group, with synchronized publishing.
        for post_number in range(8):

            account = group_accounts[
                post_number % len(group_accounts)
            ]

            # Identical and paraphrased messages are mixed.
            text = random.choice(
                NARRATIVES[narrative]
            ).format(topic=topic)

            timestamp = campaign_start + timedelta(
                minutes=post_number
            )

            timestamp = min(timestamp, end)

            add_post(
                account,
                text,
                timestamp,
                narrative,
                group_id
            )

    # Generate independent organic discussions.
    organic_accounts = [
        account for account in accounts
        if account["coordination_group"] is None
    ]

    for _ in range(168):

        account = random.choice(organic_accounts)

        narrative = random.choice(list(NARRATIVES.keys()))

        text = random.choice(
            NARRATIVES[narrative]
        ).format(topic=topic)

        timestamp = random_timestamp(start, end)

        add_post(
            account,
            text,
            timestamp,
            narrative,
            None
        )

    # Return posts in chronological order.
    posts.sort(key=lambda item: item["published_at"])

    return {
        "accounts": accounts,
        "posts": posts,
        "ground_truth": ground_truth
    }


"""
SocialWatch - Coordination + Visual Intelligence Experiment

Creates a separate synthetic investigation by cloning Investigation 2.

Source:
- 58 accounts
- 206 posts
- 200 posts with coordination ground truth
- 6 additional multilingual posts

Visual experiment:
- Coordinated accounts sharing profile images
- Organic accounts sharing profile images
- Cross-label image reuse
- Unique profile images

Investigation 2 remains unchanged.
"""

import json
import hashlib
from collections import defaultdict
from pathlib import Path

from PIL import (
    Image,
    ImageDraw,
    ImageFilter,
    ImageEnhance
)

from database.db import get_connection


# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

IMAGE_DIR = (
    BASE_DIR
    / "sample_data"
    / "coordination_visual_experiment"
    / "images"
)

GROUND_TRUTH_PATH = (
    BASE_DIR
    / "sample_data"
    / "coordination_visual_ground_truth.json"
)

SOURCE_INVESTIGATION_ID = 2

EXPERIMENT_TOPIC = (
    "SocialWatch Coordination Visual Experiment"
)

RANDOM_SEED = 42


# ---------------------------------------------------------
# IMAGE GENERATION
# ---------------------------------------------------------

def make_source_image(source_id):
    """
    Generate a deterministic, visually distinctive
    synthetic source image.
    """

    seed = int(
        hashlib.sha256(
            source_id.encode("utf-8")
        ).hexdigest()[:8],
        16
    )

    import random

    rng = random.Random(seed)

    background = (
        rng.randint(30, 220),
        rng.randint(30, 220),
        rng.randint(30, 220)
    )

    image = Image.new(
        "RGB",
        (512, 512),
        background
    )

    draw = ImageDraw.Draw(image)

    for index in range(35):

        x1 = rng.randint(10, 430)
        y1 = rng.randint(10, 430)

        x2 = min(
            500,
            x1 + rng.randint(25, 100)
        )

        y2 = min(
            500,
            y1 + rng.randint(25, 100)
        )

        color = (
            rng.randint(0, 255),
            rng.randint(0, 255),
            rng.randint(0, 255)
        )

        shape = index % 4

        if shape == 0:

            draw.rectangle(
                (x1, y1, x2, y2),
                fill=color
            )

        elif shape == 1:

            draw.ellipse(
                (x1, y1, x2, y2),
                fill=color
            )

        elif shape == 2:

            draw.line(
                (x1, y1, x2, y2),
                fill=color,
                width=rng.randint(3, 12)
            )

        else:

            draw.polygon(
                [
                    (x1, y1),
                    (x2, y1),
                    (rng.randint(x1, x2), y2)
                ],
                fill=color
            )

    draw.text(
        (20, 475),
        source_id[:24],
        fill="white"
    )

    return image


def create_image_variant(
    source_image,
    output_path,
    variant
):
    """
    Generate different versions of the same source image.

    Variant 0: Original PNG
    Variant 1: Resized JPEG
    Variant 2: Slight Gaussian blur
    Variant 3: Contrast adjustment
    """

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    if variant == 0:

        final_path = output_path.with_suffix(".png")

        source_image.save(final_path)

        return final_path

    elif variant == 1:

        final_path = output_path.with_suffix(".jpg")

        resized = source_image.resize(
            (384, 384)
        )

        resized.save(
            final_path,
            quality=65
        )

        return final_path

    elif variant == 2:

        final_path = output_path.with_suffix(".png")

        modified = source_image.filter(
            ImageFilter.GaussianBlur(radius=0.8)
        )

        modified.save(final_path)

        return final_path

    else:

        final_path = output_path.with_suffix(".png")

        modified = ImageEnhance.Contrast(
            source_image
        ).enhance(1.15)

        modified.save(final_path)

        return final_path


# ---------------------------------------------------------
# DATABASE RETRIEVAL
# ---------------------------------------------------------

def load_source_data():
    """
    Retrieve source investigation, accounts and posts.
    """

    with get_connection() as connection:

        investigation = connection.execute(
            """
            SELECT *
            FROM investigations
            WHERE investigation_id = ?
            """,
            (SOURCE_INVESTIGATION_ID,)
        ).fetchone()

        if investigation is None:

            raise ValueError(
                "Source investigation not found."
            )

        accounts = connection.execute(
            """
            SELECT DISTINCT a.*
            FROM accounts a
            JOIN posts p
                ON p.account_id = a.account_id
            WHERE p.investigation_id = ?
            ORDER BY a.account_id
            """,
            (SOURCE_INVESTIGATION_ID,)
        ).fetchall()

        posts = connection.execute(
            """
            SELECT *
            FROM posts
            WHERE investigation_id = ?
            ORDER BY post_id
            """,
            (SOURCE_INVESTIGATION_ID,)
        ).fetchall()

    return (
        dict(investigation),
        [dict(account) for account in accounts],
        [dict(post) for post in posts]
    )


# ---------------------------------------------------------
# COORDINATION GROUND TRUTH
# ---------------------------------------------------------

def load_coordination_labels(posts):
    """
    Derive account-level labels using only posts
    explicitly present in ground_truth.json.

    Additional multilingual posts inherit their
    account's label from labelled posts.
    """

    ground_truth_path = (
        BASE_DIR
        / "sample_data"
        / "ground_truth.json"
    )

    with open(
        ground_truth_path,
        "r",
        encoding="utf-8"
    ) as file:

        ground_truth = json.load(file)

    labels_by_account = defaultdict(set)

    for post in posts:

        external_post_id = post["external_post_id"]

        # Ignore posts without individual ground-truth labels.
        if external_post_id not in ground_truth:
            continue

        label = (
            ground_truth[external_post_id].get(
                "coordination_group"
            )
            or "ORGANIC"
        )

        labels_by_account[
            post["account_id"]
        ].add(label)

    account_labels = {}

    for account_id, labels in labels_by_account.items():

        if len(labels) != 1:

            raise ValueError(
                f"Account {account_id} has inconsistent "
                f"coordination labels: {labels}"
            )

        account_labels[account_id] = next(
            iter(labels)
        )

    return account_labels, ground_truth


# ---------------------------------------------------------
# PROFILE IMAGE ASSIGNMENT
# ---------------------------------------------------------

def assign_visual_sources(
    accounts,
    account_labels
):
    """
    Assign controlled visual-source relationships.

    Design:

    1. Two coordinated accounts in each group share
       one visual source.

    2. Six organic accounts form three shared-image pairs.

    3. One coordinated account and one organic account
       deliberately share another visual source.

    4. Remaining accounts receive unique visual sources.
    """

    assignments = {}

    coordinated_groups = defaultdict(list)

    organic_accounts = []

    for account in accounts:

        account_id = account["account_id"]

        label = account_labels[account_id]

        if label == "ORGANIC":

            organic_accounts.append(account_id)

        else:

            coordinated_groups[label].append(
                account_id
            )

    # Assign visual sources to coordinated accounts.
    for group_name, account_ids in sorted(
        coordinated_groups.items()
    ):

        account_ids = sorted(account_ids)

        if len(account_ids) < 2:

            raise ValueError(
                f"Coordination group {group_name} "
                "has fewer than two accounts."
            )

        shared_source = (
            f"COORD_SHARED_{group_name}"
        )

        # First two accounts share an image.
        for account_id in account_ids[:2]:

            assignments[account_id] = shared_source

        # Remaining accounts receive unique images.
        for account_id in account_ids[2:]:

            assignments[account_id] = (
                f"UNIQUE_ACCOUNT_{account_id}"
            )

    # Assign shared images to three organic pairs.
    organic_accounts.sort()

    if len(organic_accounts) < 7:

        raise ValueError(
            "Insufficient organic accounts."
        )

    for index in range(0, 6, 2):

        source_id = (
            f"ORGANIC_SHARED_{index // 2 + 1}"
        )

        for account_id in organic_accounts[
            index:index + 2
        ]:

            assignments[account_id] = source_id

    # Remaining organic accounts receive unique images.
    for account_id in organic_accounts[6:]:

        assignments[account_id] = (
            f"UNIQUE_ACCOUNT_{account_id}"
        )

    # Deliberate cross-label image reuse.
    first_group = sorted(
        coordinated_groups
    )[0]

    coordinated_candidates = sorted(
        coordinated_groups[first_group]
    )

    if len(coordinated_candidates) < 3:

        raise ValueError(
            "Insufficient coordinated accounts "
            "for cross-label test."
        )

    cross_label_source = "CROSS_LABEL_SHARED_01"

    # One coordinated account.
    assignments[
        coordinated_candidates[2]
    ] = cross_label_source

    # One organic account.
    assignments[
        organic_accounts[6]
    ] = cross_label_source

    if set(assignments) != set(account_labels):

        raise ValueError(
            "Visual source assignment is incomplete."
        )

    return assignments


# ---------------------------------------------------------
# PROFILE IMAGE CREATION
# ---------------------------------------------------------

def generate_profile_images(
    accounts,
    assignments
):
    """
    Generate profile images for all 58 accounts.
    """

    IMAGE_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    accounts_by_source = defaultdict(list)

    for account in accounts:

        account_id = account["account_id"]

        source_id = assignments[account_id]

        accounts_by_source[source_id].append(
            account_id
        )

    image_paths = {}

    for source_id, account_ids in sorted(
        accounts_by_source.items()
    ):

        source_image = make_source_image(
            source_id
        )

        for variant, account_id in enumerate(
            sorted(account_ids)
        ):

            output_path = (
                IMAGE_DIR
                / f"account_{account_id}"
            )

            image_path = create_image_variant(
                source_image,
                output_path,
                variant % 4
            )

            image_paths[account_id] = str(
                image_path.relative_to(BASE_DIR)
            )

    return image_paths


# ---------------------------------------------------------
# EXPERIMENT CREATION
# ---------------------------------------------------------

def create_experiment():

    print("\nPreparing coordination visual experiment...")

    # Prevent duplicate experiment creation.
    with get_connection() as connection:

        existing = connection.execute(
            """
            SELECT investigation_id
            FROM investigations
            WHERE topic = ?
            """,
            (EXPERIMENT_TOPIC,)
        ).fetchone()

        if existing:

            raise RuntimeError(
                "Experiment already exists with ID "
                f"{existing['investigation_id']}. "
                "Do not run this generator again."
            )

    # Load original investigation.
    source, accounts, posts = load_source_data()

    print("Source accounts:", len(accounts))
    print("Source posts:", len(posts))

    # Correct validation: Investigation 2 has 206 posts.
    if len(accounts) != 58 or len(posts) != 206:

        raise ValueError(
            f"Unexpected source dataset: "
            f"{len(accounts)} accounts, "
            f"{len(posts)} posts. "
            "Expected 58 accounts and 206 posts."
        )

    # Load labels from the original 200 labelled posts.
    account_labels, post_ground_truth = (
        load_coordination_labels(posts)
    )

    if len(account_labels) != len(accounts):

        raise ValueError(
            "Not all accounts have a ground-truth label. "
            f"Labels: {len(account_labels)}, "
            f"Accounts: {len(accounts)}."
        )

    coordinated_count = sum(
        1
        for label in account_labels.values()
        if label != "ORGANIC"
    )

    organic_count = sum(
        1
        for label in account_labels.values()
        if label == "ORGANIC"
    )

    print("Coordinated accounts:", coordinated_count)
    print("Organic accounts:", organic_count)

    # Assign profile-image relationships.
    assignments = assign_visual_sources(
        accounts,
        account_labels
    )

    # Generate profile images.
    image_paths = generate_profile_images(
        accounts,
        assignments
    )

    if len(image_paths) != len(accounts):

        raise ValueError(
            "Profile image generation incomplete."
        )

    print(
        "Profile images generated:",
        len(image_paths)
    )

    # -----------------------------------------------------
    # DATABASE INSERTION
    # -----------------------------------------------------

    account_id_mapping = {}

    with get_connection() as connection:

        cursor = connection.execute(
            """
            INSERT INTO investigations (
                topic,
                start_date,
                end_date,
                platforms,
                status
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                EXPERIMENT_TOPIC,
                source["start_date"],
                source["end_date"],
                source["platforms"],
                "completed"
            )
        )

        experiment_id = cursor.lastrowid

        # Clone accounts.
        for account in accounts:

            old_id = account["account_id"]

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
                    account["platform"],
                    (
                        f"SW-VISUAL-{experiment_id}-"
                        f"{account['external_account_id']}"
                    ),
                    account["username"],
                    account["display_name"],
                    account["account_created_at"],
                    image_paths[old_id],
                    account["followers"],
                    "synthetic",
                    account["metadata_json"]
                )
            )

            account_id_mapping[old_id] = (
                cursor.lastrowid
            )

        # Clone all 206 posts.
        for post in posts:

            connection.execute(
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
                    ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    experiment_id,
                    post["platform"],
                    post["external_post_id"],
                    account_id_mapping[
                        post["account_id"]
                    ],
                    post["username"],
                    post["text"],
                    post["published_at"],
                    post["url"],
                    post["likes"],
                    post["shares"],
                    post["views"],
                    post["comments"],
                    post["media_type"],
                    post["media_urls_json"],
                    post["language"],
                    "synthetic",
                    post["raw_metadata_json"]
                )
            )

    # -----------------------------------------------------
    # BUILD VISUAL GROUND TRUTH
    # -----------------------------------------------------

    source_to_accounts = defaultdict(list)

    for old_account_id, source_id in assignments.items():

        new_id = account_id_mapping[old_account_id]

        source_to_accounts[source_id].append(
            new_id
        )

    expected_visual_pairs = []

    for source_id, account_ids in source_to_accounts.items():

        account_ids = sorted(account_ids)

        if len(account_ids) < 2:
            continue

        for i in range(len(account_ids)):

            for j in range(i + 1, len(account_ids)):

                expected_visual_pairs.append({
                    "account_a": account_ids[i],
                    "account_b": account_ids[j],
                    "visual_source": source_id
                })

    # Convert coordination labels to new account IDs.
    new_account_labels = {
        str(account_id_mapping[old_id]): label
        for old_id, label in account_labels.items()
    }

    new_visual_sources = {
        str(account_id_mapping[old_id]): source_id
        for old_id, source_id in assignments.items()
    }

    output = {

        "investigation_id": experiment_id,

        "source_investigation_id": (
            SOURCE_INVESTIGATION_ID
        ),

        "dataset_type": (
            "synthetic_controlled_experiment"
        ),

        "random_seed": RANDOM_SEED,

        "description": (
            "Cloned coordination benchmark with controlled "
            "profile-image reuse across coordinated "
            "and organic accounts."
        ),

        "source_statistics": {
            "accounts": len(accounts),
            "posts": len(posts),
            "labelled_posts": len(post_ground_truth),
            "coordinated_accounts": coordinated_count,
            "organic_accounts": organic_count
        },

        "coordination_ground_truth": {

            "post_labels": post_ground_truth,

            "account_labels": new_account_labels
        },

        "visual_ground_truth": {

            "account_visual_sources": new_visual_sources,

            "expected_visual_pairs": expected_visual_pairs
        }
    }

    with open(
        GROUND_TRUTH_PATH,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            output,
            file,
            indent=4,
            ensure_ascii=False
        )

    # -----------------------------------------------------
    # SUMMARY
    # -----------------------------------------------------

    print("\n" + "=" * 60)
    print("COORDINATION VISUAL EXPERIMENT CREATED")
    print("=" * 60)

    print("New investigation ID:", experiment_id)

    print(
        "Source investigation ID:",
        SOURCE_INVESTIGATION_ID
    )

    print("Accounts cloned:", len(accounts))
    print("Posts cloned:", len(posts))

    print(
        "Profile images generated:",
        len(image_paths)
    )

    print(
        "Expected shared-image pairs:",
        len(expected_visual_pairs)
    )

    print(
        "Ground truth:",
        GROUND_TRUTH_PATH
    )

    print(
        "Image directory:",
        IMAGE_DIR
    )

    print("\nOriginal Investigation 2 was not modified.")

    print("=" * 60)


if __name__ == "__main__":

    create_experiment()


"""
SocialWatch - Coordination Detection Evaluation

Compares detected accounts against synthetic ground-truth labels.

Evaluation is performed at account level:
- Positive: account belongs to a known synthetic coordination group.
- Negative: account is an organic synthetic account.

This evaluates account detection, not exact group reconstruction.
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from database.db import get_connection
from detection.coordination_detection import (
    fetch_posts,
    detect_account_relationships
)


BASE_DIR = Path(__file__).resolve().parent.parent
GROUND_TRUTH_PATH = BASE_DIR / "sample_data" / "ground_truth.json"
EXPORT_DIR = BASE_DIR / "exports"


def load_ground_truth():
    """Load synthetic ground-truth labels."""

    if not GROUND_TRUTH_PATH.exists():
        raise FileNotFoundError(
            f"Ground-truth file not found: {GROUND_TRUTH_PATH}"
        )

    with open(GROUND_TRUTH_PATH, "r", encoding="utf-8") as file:
        return json.load(file)


def get_account_mapping(investigation_id):
    """Map external post IDs to database account IDs."""

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT external_post_id, account_id
            FROM posts
            WHERE investigation_id = ?
            """,
            (investigation_id,)
        ).fetchall()

    return {
        row["external_post_id"]: row["account_id"]
        for row in rows
    }


def calculate_metrics(actual_accounts, predicted_accounts, all_accounts):
    """Calculate account-level classification metrics."""

    true_positives = actual_accounts & predicted_accounts

    false_positives = predicted_accounts - actual_accounts

    false_negatives = actual_accounts - predicted_accounts

    true_negatives = (
        all_accounts - actual_accounts - predicted_accounts
    )

    tp = len(true_positives)
    fp = len(false_positives)
    fn = len(false_negatives)
    tn = len(true_negatives)

    precision = tp / (tp + fp) if tp + fp else 0.0

    recall = tp / (tp + fn) if tp + fn else 0.0

    f1_score = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0.0
    )

    accuracy = (
        (tp + tn) / len(all_accounts)
        if all_accounts else 0.0
    )

    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "true_negatives": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1_score, 4),
        "accuracy": round(accuracy, 4),
        "detected_accounts": sorted(predicted_accounts),
        "missed_accounts": sorted(false_negatives),
        "false_positive_accounts": sorted(false_positives)
    }


def run_evaluation(
    investigation_id,
    similarity_threshold=0.30,
    time_window_minutes=15
):
    """Run account-level coordination evaluation."""

    print("\nSOCIALWATCH - COORDINATION EVALUATION")
    print("-------------------------------------")

    ground_truth = load_ground_truth()

    posts = fetch_posts(investigation_id)

    if not posts:
        print("No posts found for this investigation.")
        return

    account_mapping = get_account_mapping(investigation_id)

    # Identify accounts belonging to known coordination groups.
    actual_accounts = set()

    for external_post_id, labels in ground_truth.items():

        group = labels.get("coordination_group")

        if group is None:
            continue

        account_id = account_mapping.get(external_post_id)

        if account_id is not None:
            actual_accounts.add(account_id)

    # Identify all accounts present in this investigation.
    all_accounts = {
        post["account_id"]
        for post in posts
        if post["account_id"] is not None
    }

    # Run the same detection logic used by the main engine.
    components, relationships = detect_account_relationships(
        posts,
        similarity_threshold,
        time_window_minutes
    )

    # Accounts connected by at least one detected relationship.
    predicted_accounts = {
        account_id
        for component in components
        if len(component) >= 2
        for account_id in component
    }

    metrics = calculate_metrics(
        actual_accounts,
        predicted_accounts,
        all_accounts
    )

    # Prepare account-level evaluation details.
    account_details = []

    for account_id in sorted(all_accounts):

        actual = account_id in actual_accounts
        predicted = account_id in predicted_accounts

        if actual and predicted:
            result = "True Positive"
        elif predicted and not actual:
            result = "False Positive"
        elif actual and not predicted:
            result = "False Negative"
        else:
            result = "True Negative"

        account_details.append({
            "account_id": account_id,
            "actual_coordinated": actual,
            "predicted_coordinated": predicted,
            "evaluation_result": result
        })

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    json_path = EXPORT_DIR / (
        f"coordination_evaluation_{investigation_id}.json"
    )

    csv_path = EXPORT_DIR / (
        f"coordination_evaluation_{investigation_id}.csv"
    )

    output = {
        "investigation_id": investigation_id,
        "evaluation_level": "account-level classification",
        "total_accounts": len(all_accounts),
        "ground_truth_coordinated_accounts": len(actual_accounts),
        "predicted_coordinated_accounts": len(predicted_accounts),
        "relationships_detected": len(relationships),
        "similarity_threshold": similarity_threshold,
        "time_window_minutes": time_window_minutes,
        "metrics": metrics,
        "account_details": account_details
    }

    with open(json_path, "w", encoding="utf-8") as file:
        json.dump(output, file, indent=4)

    pd.DataFrame(account_details).to_csv(
        csv_path,
        index=False,
        encoding="utf-8-sig"
    )

    print("\nEVALUATION SUMMARY")
    print("------------------")
    print("Total accounts:", len(all_accounts))
    print("Actual coordinated accounts:", len(actual_accounts))
    print("Predicted coordinated accounts:", len(predicted_accounts))

    print("\nCONFUSION MATRIX")
    print("----------------")
    print("True Positives:", metrics["true_positives"])
    print("False Positives:", metrics["false_positives"])
    print("False Negatives:", metrics["false_negatives"])
    print("True Negatives:", metrics["true_negatives"])

    print("\nPERFORMANCE METRICS")
    print("-------------------")
    print("Precision:", metrics["precision"])
    print("Recall:", metrics["recall"])
    print("F1-score:", metrics["f1_score"])
    print("Accuracy:", metrics["accuracy"])

    print("\nEXPORTS")
    print("-------")
    print("JSON:", json_path)
    print("CSV:", csv_path)

    print("\nEvaluation completed!")


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="SocialWatch Coordination Evaluation"
    )

    parser.add_argument(
        "--investigation-id",
        type=int,
        default=1
    )

    parser.add_argument(
        "--threshold",
        type=float,
        default=0.30
    )

    parser.add_argument(
        "--window",
        type=int,
        default=15
    )

    args = parser.parse_args()

    if not 0 < args.threshold <= 1:
        parser.error("Threshold must be greater than 0 and at most 1.")

    if args.window <= 0:
        parser.error("Time window must be greater than zero.")

    run_evaluation(
        args.investigation_id,
        args.threshold,
        args.window
    )

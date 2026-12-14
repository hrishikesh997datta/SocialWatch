
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from processing.hybrid_search import (
    semantic_search,
    SEMANTIC_THRESHOLD
)


QUERY = "Acme Bank mobile banking payment outage account access"

# Each language has five relevant and five irrelevant examples.
# All examples are fictional test data.

DATASET = {
    "English": [
        (1, "Acme Bank customers report mobile banking payment failures.", 1),
        (2, "Users cannot access their Acme Bank accounts.", 1),
        (3, "Acme Bank mobile application is experiencing an outage.", 1),
        (4, "Customers report failed transactions at Acme Bank.", 1),
        (5, "Acme Bank users report problems accessing digital services.", 1),
        (6, "The river bank is crowded after heavy rainfall.", 0),
        (7, "A new smartphone application was released today.", 0),
        (8, "Technology stocks increased in the financial market.", 0),
        (9, "Football fans discuss the latest match results.", 0),
        (10, "A tutorial explains how to use mobile applications.", 0),
    ],

    "Russian": [
        (11, "Клиенты Acme Bank сообщают о сбоях мобильного банкинга и платежей.", 1),
        (12, "Пользователи не могут получить доступ к своим счетам Acme Bank.", 1),
        (13, "Мобильное приложение Acme Bank временно не работает.", 1),
        (14, "Клиенты Acme Bank сообщают об ошибках при переводах.", 1),
        (15, "Пользователи Acme Bank испытывают проблемы с цифровыми услугами.", 1),
        (16, "На берегу реки сегодня много туристов.", 0),
        (17, "Вышла новая модель смартфона.", 0),
        (18, "Технологические акции выросли на фондовом рынке.", 0),
        (19, "Болельщики обсуждают результаты футбольного матча.", 0),
        (20, "Учебник объясняет использование мобильных приложений.", 0),
    ],

    "Chinese": [
        (21, "Acme Bank客户报告手机银行支付失败和服务中断。", 1),
        (22, "用户无法访问他们的Acme Bank账户。", 1),
        (23, "Acme Bank手机应用程序目前无法正常使用。", 1),
        (24, "客户报告Acme Bank转账交易出现错误。", 1),
        (25, "Acme Bank用户无法正常使用数字银行服务。", 1),
        (26, "今天河岸附近有很多游客。", 0),
        (27, "一款新型智能手机正式发布。", 0),
        (28, "科技股在金融市场上涨。", 0),
        (29, "球迷正在讨论足球比赛结果。", 0),
        (30, "一篇教程介绍如何使用手机应用程序。", 0),
    ],

    "Korean": [
        (31, "Acme Bank 고객들이 모바일 뱅킹 결제 오류와 서비스 중단을 보고했습니다.", 1),
        (32, "사용자들이 Acme Bank 계좌에 접근할 수 없습니다.", 1),
        (33, "Acme Bank 모바일 앱이 현재 작동하지 않습니다.", 1),
        (34, "고객들이 Acme Bank 송금 거래 오류를 보고했습니다.", 1),
        (35, "Acme Bank 사용자들이 디지털 금융 서비스 이용에 문제를 겪고 있습니다.", 1),
        (36, "오늘 강둑에 많은 관광객이 방문했습니다.", 0),
        (37, "새로운 스마트폰 모델이 출시되었습니다.", 0),
        (38, "금융 시장에서 기술주가 상승했습니다.", 0),
        (39, "축구 팬들이 경기 결과에 대해 이야기합니다.", 0),
        (40, "모바일 애플리케이션 사용법을 설명하는 안내서입니다.", 0),
    ],

    "Arabic": [
        (41, "يبلغ عملاء Acme Bank عن فشل المدفوعات وتعطل الخدمات المصرفية عبر الهاتف.", 1),
        (42, "لا يستطيع المستخدمون الوصول إلى حساباتهم في Acme Bank.", 1),
        (43, "تطبيق Acme Bank للهاتف المحمول لا يعمل حالياً.", 1),
        (44, "يبلغ العملاء عن أخطاء في التحويلات المالية لدى Acme Bank.", 1),
        (45, "يواجه مستخدمو Acme Bank مشاكل في الخدمات المصرفية الرقمية.", 1),
        (46, "يوجد الكثير من السياح بالقرب من ضفة النهر اليوم.", 0),
        (47, "تم إطلاق طراز جديد من الهواتف الذكية.", 0),
        (48, "ارتفعت أسهم التكنولوجيا في السوق المالية.", 0),
        (49, "يتحدث مشجعو كرة القدم عن نتائج المباراة.", 0),
        (50, "يشرح دليل تعليمي كيفية استخدام تطبيقات الهاتف المحمول.", 0),
    ],
}


def calculate_metrics(actual, predicted):

    tp = sum(a == 1 and p == 1 for a, p in zip(actual, predicted))
    fp = sum(a == 0 and p == 1 for a, p in zip(actual, predicted))
    fn = sum(a == 1 and p == 0 for a, p in zip(actual, predicted))
    tn = sum(a == 0 and p == 0 for a, p in zip(actual, predicted))

    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0
    )

    accuracy = (tp + tn) / len(actual) if actual else 0

    return {
        "TP": tp,
        "FP": fp,
        "FN": fn,
        "TN": tn,
        "Precision": precision,
        "Recall": recall,
        "F1": f1,
        "Accuracy": accuracy
    }


def main():

    print("=" * 65)
    print("SOCIALWATCH - MULTILINGUAL SEMANTIC EVALUATION")
    print("=" * 65)

    print("Query:", QUERY)
    print("Languages:", len(DATASET))
    print("Semantic threshold:", SEMANTIC_THRESHOLD)

    all_posts = []
    language_map = {}

    for language, records in DATASET.items():

        language_map[language] = records

        for post_id, text, label in records:
            all_posts.append({
                "post_id": post_id,
                "text": text,
                "label": label,
                "language": language
            })

    print("\nTotal posts:", len(all_posts))
    print("\nCalculating semantic similarities...")

    scores = semantic_search(QUERY, all_posts)

    all_results = []

    for post, score in zip(all_posts, scores):

        predicted = int(score >= SEMANTIC_THRESHOLD)

        all_results.append({
            **post,
            "score": float(score),
            "predicted": predicted
        })

    print("\n" + "=" * 65)
    print("LANGUAGE-WISE RESULTS")
    print("=" * 65)

    for language, records in language_map.items():

        language_results = [
            item for item in all_results
            if item["language"] == language
        ]

        actual = [item["label"] for item in language_results]
        predicted = [item["predicted"] for item in language_results]

        metrics = calculate_metrics(actual, predicted)

        print(f"\n{language}")
        print("-" * 45)
        print("TP:", metrics["TP"])
        print("FP:", metrics["FP"])
        print("FN:", metrics["FN"])
        print("TN:", metrics["TN"])
        print(f"Precision: {metrics['Precision']:.4f}")
        print(f"Recall: {metrics['Recall']:.4f}")
        print(f"F1: {metrics['F1']:.4f}")
        print(f"Accuracy: {metrics['Accuracy']:.4f}")

    actual_all = [item["label"] for item in all_results]
    predicted_all = [item["predicted"] for item in all_results]

    overall = calculate_metrics(actual_all, predicted_all)

    print("\n" + "=" * 65)
    print("OVERALL MULTILINGUAL RESULTS")
    print("=" * 65)

    for metric, value in overall.items():

        if isinstance(value, float):
            print(f"{metric}: {value:.4f}")
        else:
            print(f"{metric}: {value}")

    print("\n" + "=" * 65)
    print("FALSE POSITIVE AND FALSE NEGATIVE ANALYSIS")
    print("=" * 65)

    for item in all_results:

        if item["label"] != item["predicted"]:

            error_type = (
                "FALSE POSITIVE"
                if item["predicted"] == 1
                else "FALSE NEGATIVE"
            )

            print(f"\n{error_type}")
            print("Language:", item["language"])
            print("Post ID:", item["post_id"])
            print("Score:", round(item["score"], 4))
            print("Text:", item["text"])

    print("\nEvaluation completed.")


if __name__ == "__main__":
    main()

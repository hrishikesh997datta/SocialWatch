from processing.cross_language_search import run_cross_language_search

posts = [
    {
        "platform": "telegram",
        "username": "cn_test",
        "text": "银行客户数据遭到泄露，攻击者公开了客户个人信息。"
    },
    {
        "platform": "telegram",
        "username": "ru_test",
        "text": "Злоумышленники похитили данные клиентов банка и опубликовали их."
    },
    {
        "platform": "telegram",
        "username": "en_test",
        "text": "The bank announced a new mobile banking application."
    }
]

query = "bank customer data breach and leaked personal information"

results = run_cross_language_search(posts, query)

print("\nCROSS-LANGUAGE TEST RESULTS")
print("Results found:", len(results))

for result in results:
    print(
        result["username"],
        "| Similarity:", result["semantic_similarity"],
        "| Text:", result["text"]
    )

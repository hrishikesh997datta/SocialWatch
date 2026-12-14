from processing.cross_language_search import run_cross_language_search

posts = [
    {"platform": "telegram", "username": "en_test",
     "text": "A bank suffered a customer data breach and personal information was leaked."},
    {"platform": "telegram", "username": "ru_test",
     "text": "Злоумышленники похитили данные клиентов банка и опубликовали их."},
    {"platform": "telegram", "username": "unrelated",
     "text": "The football team won the championship."}
]

query = "银行客户数据泄露"

results = run_cross_language_search(posts, query)

print("\nCHINESE QUERY TEST")
print("Results found:", len(results))

for result in results:
    print(result["username"], result["semantic_similarity"], result["text"])

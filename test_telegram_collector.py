
from collectors.telegram_collector import TelegramCollector
from collectors.base_collector import CollectionRequest

channels_input = input(
    "Enter public Telegram channel username(s), separated by commas: "
)

channels = [
    channel.strip()
    for channel in channels_input.split(",")
    if channel.strip()
]

keywords_input = input("Enter keywords, separated by commas: ")

keywords = [
    keyword.strip()
    for keyword in keywords_input.split(",")
    if keyword.strip()
]

regex_input = input("Enter regex patterns (comma-separated, optional): ")

regex_patterns = [
    pattern.strip()
    for pattern in regex_input.split(",")
    if pattern.strip()
]

request = CollectionRequest(
    platform="telegram",
    topic="SOCMINT investigation",
    start_date=input("Start date (YYYY-MM-DD): "),
    end_date=input("End date (YYYY-MM-DD): "),
    sources=channels,
    keywords=keywords,
    regex_patterns=regex_patterns
)

collector = TelegramCollector(
    batch_size=50,
    max_messages=100
)

result = collector.collect(request)

print("\n========== TELEGRAM RESULTS ==========")
print("STATUS:", result.status)
print("COLLECTED POSTS:", len(result.posts))
print("ERRORS:", result.errors)
print("CHANNEL STATS:", result.channel_stats)

for post in result.posts[:5]:
    print("\nPOST ID:", post.external_post_id)
    print("CHANNEL:", post.username)
    print("DATE:", post.published_at)
    print("TEXT:", post.text[:200])

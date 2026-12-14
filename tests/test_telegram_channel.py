
import asyncio
from telethon import TelegramClient
from telethon.tl.types import Channel, User, Chat
from dotenv import load_dotenv
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

api_id = int(os.getenv("TELEGRAM_API_ID"))
api_hash = os.getenv("TELEGRAM_API_HASH")

async def main():
    channel_input = input(
        "Enter Telegram username or public link: "
    ).strip()

    # Accept @username, username, or https://t.me/username
    channel_input = channel_input.rstrip("/")
    channel_input = channel_input.replace(
        "https://t.me/", ""
    ).replace("http://t.me/", "")

    if channel_input.startswith("@"):
        channel_input = channel_input[1:]

    client = TelegramClient(
        str(BASE_DIR / "telegram_session"),
        api_id,
        api_hash
    )

    try:
        await client.start()

        entity = await client.get_entity(channel_input)

        print("\nEntity identified successfully!")
        print("Entity type:", type(entity).__name__)
        print("Entity ID:", entity.id)
        print("Username:", getattr(entity, "username", None))
        print("Title:", getattr(entity, "title", None))

        if isinstance(entity, Channel):
            print("\nThis is a Telegram channel.")
        elif isinstance(entity, User):
            print("\nThis is a Telegram user or bot, not a channel.")
        elif isinstance(entity, Chat):
            print("\nThis is a Telegram group.")
        else:
            print("\nUnknown Telegram entity type.")

    except Exception as e:
        print("\nUnable to identify entity:", str(e))

    finally:
        await client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())

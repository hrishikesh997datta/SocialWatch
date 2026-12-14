
import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
from telethon import TelegramClient

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

api_id = int(os.getenv("TELEGRAM_API_ID"))
api_hash = os.getenv("TELEGRAM_API_HASH")

async def main():
    client = TelegramClient(
        str(BASE_DIR / "telegram_session"),
        api_id,
        api_hash
    )

    try:
        await client.start()

        me = await client.get_me()

        print("Telegram connection successful!")
        print("Authenticated account:", me.username or "Username not set")
        print("User ID:", me.id)

    finally:
        if client.is_connected():
            await client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())

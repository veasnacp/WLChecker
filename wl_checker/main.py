from telethon import TelegramClient, sessions

from .bot.start import WLCheckerBot
from .config import constants

# NOTE: For Telethon to work, you need an API_ID and API_HASH.
# These should be added to your environment variables or constants file.
# I have added placeholder variables in `constants.py` which you should fill in.


async def main():
    # It's recommended to store the session name in a file for persistence
    print(constants.SESSION)
    session = 'bot_session' if constants.IS_DEV else sessions.StringSession(
        constants.SESSION)
    client = TelegramClient(session, constants.API_ID, constants.API_HASH)

    # Initialize the bot logic
    wlb = WLCheckerBot(client)
    wlb.start()

    print("Bot is starting...")

    # Start the bot
    # The `bot_token` is used to authenticate as a bot user
    await client.start(bot_token=constants.TOKEN)

    print("Bot has started and is now running.")

    # Run the client until it is disconnected
    await client.run_until_disconnected()

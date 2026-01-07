import os
from telethon import TelegramClient
from telethon.tl.types import ChannelParticipantCreator, ChannelParticipantAdmin

async def is_admin(client: TelegramClient, chat_id: int, user_id: int) -> bool:
    """
    Checks if a user is an administrator or the creator of a chat.
    """
    if chat_id == user_id:
        admin_ids = os.getenv('ADMIN_ID', '').split(',')
        return str(user_id) in admin_ids

    try:
        participant = await client.get_permissions(chat_id, user_id)
        # In Telethon, get_permissions raises an error if user is not in chat.
        # If it returns, we check the permissions.
        # ChannelParticipantCreator and ChannelParticipantAdmin indicate admin status.
        # For basic groups, anyone with admin rights has them.
        if isinstance(participant, (ChannelParticipantCreator, ChannelParticipantAdmin)):
            return True
        if hasattr(participant, 'is_admin') and participant.is_admin:
            return True
        if hasattr(participant, 'admin_rights') and participant.admin_rights:
            return True
        return False
    except Exception as e:
        print(f"Error checking admin status: {e}")
        return False

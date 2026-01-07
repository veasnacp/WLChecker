import asyncio
from telethon import TelegramClient
from telethon.errors.rpcerrorlist import UserIsBlockedError
from typing import Dict, Optional

from .types import ActiveUserData

GIF_FILE_ID = 'CgACAgQAAxkBAAIrxGlV2-RA1rt6NfKoLkqE8u9oZDneAAIpCgACfRQ9UunT-a_2xitaOAQ'
CAPTION = (
    '<b>Happy New Year 2026</b>\n'
    '<b>រីករាយចូលឆ្នាំថ្មីឆ្នាំសកល២០២៦ 😀</b>\n\n'
    'តែនៅធ្វើការធម្មតា🤣🤣'
)

async def broadcast_by_file_id(
    client: TelegramClient,
    user_map: Dict[int, ActiveUserData],
    admin_id_testing: Optional[int] = None
):
    """
    Broadcasts the specific New Year GIF using its File ID.
    """
    if admin_id_testing:
        try:
            await client.send_file(
                admin_id_testing,
                GIF_FILE_ID,
                caption=CAPTION,
                parse_mode='html'
            )
        except Exception as e:
            print(f"Error sending notification: {e}")
        return

    if not user_map:
        print('⚠️ No users found in your Map.')
        return

    print(f"🎬 Starting broadcast to {len(user_map)} users using File ID...")

    success_count = 0
    blocked_count = 0
    error_count = 0
    
    users_to_delete = []

    for user_id, user_data in user_map.items():
        try:
            await client.send_file(
                user_id,
                GIF_FILE_ID,
                caption=CAPTION,
                parse_mode='html'
            )
            success_count += 1
            await asyncio.sleep(0.05)  # 50ms delay, ~20 messages per second
        except UserIsBlockedError:
            blocked_count += 1
            users_to_delete.append(user_id)
        except Exception as e:
            print(f"❌ Could not send to {user_id}: {e}")
            error_count += 1

        if success_count % 20 == 0:
            print(f"📡 Status: {success_count}/{len(user_map)} sent...")

    for user_id in users_to_delete:
        del user_map[user_id]
        
    print(f"Broadcast finished. Success: {success_count}, Blocked: {blocked_count}, Errors: {error_count}")

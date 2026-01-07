from telethon import TelegramClient
from telethon.tl.functions.messages import GetStickerSetRequest
from telethon.tl.types import Document, InputStickerSetShortName

STICKER_ID = {
    # Khmer_Unity Stickers
    "working": "CAADBQADrQIAAlU5oFbVPyb0bw0lWAI",
    "busy": "CAADBQAD3gIAAkvnGVfa8m4G0laZLQI",
    # MiaBunny
    "okByRabbit": "CAADAgADcgUAAj-VzAoR4VZdHmW_cAI",
}


async def get_sticker_doc_from_shortname(client: 'TelegramClient', pack_short_name, sticker_index=0, hash=0):
    # 1. Fetch the entire sticker pack using its short name
    sticker_set = await client(GetStickerSetRequest(
        stickerset=InputStickerSetShortName(short_name=pack_short_name),
        hash=hash  # Required in 2026 for fresh retrieval
    ))

    # 2. Get the specific sticker (document) from the pack
    # stickers.documents is a list of all stickers in that set
    sticker: Document = sticker_set.documents[sticker_index]
    return sticker


async def send_sticker_by_pack(client: 'TelegramClient', chat_id, pack_short_name, sticker_index=0, hash=0):
    sticker = await get_sticker_doc_from_shortname(client, pack_short_name, sticker_index, hash)

    # 3. Send it as a file (Telethon treats stickers as documents)
    return await client.send_file(chat_id, sticker)

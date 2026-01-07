import datetime
import json
import os
import re
from typing import List

import telethon.tl.types as tp
from telethon import Button, TelegramClient, utils
from telethon.extensions import html, markdown
from telethon.tl.types import (
    KeyboardButtonWebView,
    ReplyInlineMarkup,
    TypeKeyboardButtonRow,
    User,
)
from telethon.utils import resolve_bot_file_id

from ..config import constants
from ..utils.common import chunk_array, is_number, remove_duplicate_obj_array
from ..utils.logger import logger
from ..wl.edit import DataExpand, WLLogistic
from .send_options import get_send_message_options
from .sticker import STICKER_ID, get_sticker_doc_from_shortname, send_sticker_by_pack
from .types import (
    ActiveUserData,
    ConfigCache,
    EventMessage,
    GetFullname,
    MapConfig,
    OnTextNumberActionOptions,
)

DEFAULT_DELIMITERS = markdown.DEFAULT_DELIMITERS
DEFAULT_DELIMITERS['||'] = tp.MessageEntitySpoiler

LOADING_TEXT = ' សូមមេត្តារងចាំបន្តិច... កំពុងស្វែងរកទិន្នន័យ\n🔄 Processing your request... Please hold tight!'
MAX_CAPTION_LENGTH = 1024
MAX_TEXT_LENGTH = 4096


def get_fullname(chat: User) -> GetFullname:
    fullname = f"{chat.first_name or ''} {chat.last_name or ''}".strip(
    ) or 'Anonymous'
    fullname_with_username = f"{fullname} (@{chat.username})" if chat.username else fullname
    return {'user': chat, 'username': chat.username, 'fullname': fullname, 'fullnameWithUsername': fullname_with_username}


def is_admin(chat: User, config: MapConfig):
    admin_list = config.get('ADMIN_LIST', [])
    if not admin_list:
        return False
    return any(str(chat.id) == str(n) or chat.username == n or chat.first_name == n for n in admin_list)


def is_member_as_admin(chat: User, config: MapConfig):
    wl_members_list = config.get('WL_MEMBERS_LIST', [])
    if not wl_members_list:
        return False
    return any(str(chat.id) == str(n) or chat.username == n or chat.first_name == n for n in wl_members_list)


def is_member_as_container_controller(chat: User, self: 'WLCheckerBotSendData'):
    fullname = self.current_user['fullname']
    controller_list = self.config.get('CONTAINER_CONTROLLER_LIST', [])
    if not controller_list:
        return False
    return any(str(chat.id) == str(n) or chat.username == n or fullname == n for n in controller_list)


def is_member_as_employee(chat: User, self: 'WLCheckerBotSendData'):
    fullname = self.current_user['fullname']
    employee_list = self.config.get('WL_ALLOWED_MEMBERS', [])
    if not employee_list:
        return False
    return any(str(chat.id) == str(n) or chat.username == n or fullname == n for n in employee_list)


class ExtendsBotAction:
    def __init__(self, bot: 'TelegramClient'):
        self.bot = bot

    async def get_sticker_doc_from_shortname(
        self,
        pack_short_name,
        sticker_index: int = 0,
        hash: int = 0
    ):
        return await get_sticker_doc_from_shortname(self.bot, pack_short_name, sticker_index, hash)

    async def send_sticker_by_pack(
        self,
        chat_id,
        pack_short_name,
        sticker_index: int = 0,
        hash: int = 0
    ):
        return await send_sticker_by_pack(self.bot, chat_id, pack_short_name, sticker_index, hash)


class WLCheckerBotPreLoad(ExtendsBotAction):
    def __init__(self, bot: 'TelegramClient'):
        super().__init__(bot)
        self.logger = logger
        self.current_date = self._get_current_date()
        self.cache_path = os.path.join(os.getcwd(), 'cache')
        self.users_file = os.path.join(self.cache_path, 'users.json')
        self.current_file_name = f"data-{self.current_date['today']}.json"
        self.file_data_path = os.path.join(
            self.cache_path, self.current_file_name)

        self.cache_data_map: dict[str, DataExpand] = {}
        self.config: MapConfig = {}
        self.active_user_map: dict[int, ActiveUserData] = {}
        self.logging_cache = set()
        self.invalid_message = {'chatId': None, 'messageId': None}
        self.status_message = {
            'active': 'Currently, the Bot is active.',
            'sleep': "ខ្ញុំជាប់រវល់ហើយ ⏳ សូមមេត្តារងចាំ...\n🤓 Sorry, I'm too busy. Please wait...",
            'deactivated': '🔴 ប្រព័ន្ធបានបិទដំណើរហើយ។\nThe system has been deactivated.',
            'maintenance': '👨‍💻 ប្រព័ន្ធកំពុងធ្វើបច្ចុប្បន្នភាព!!! ☕ សូមមេត្តារងចាំបន្តិច...\n🤓 The system is updating. Please wait...',
        }
        self.single_admin_id = 0
        self.as_admin = False
        self.as_admin_member = False
        self.as_member_container_controller = False
        self.current_user: GetFullname = {}

        self._load_cache_data()

    def add_new_user(self, user_id: int, user_logging: list[str] = None):
        self.active_user_map[user_id] = {
            'id': user_id,
            'fullname': self.current_user['fullname'],
            'fullnameWithUsername': self.current_user['fullnameWithUsername'],
            'username': self.current_user['username'],
            'lastActive': datetime.datetime.now().isoformat(),
            'logging': user_logging or []
        }

    def _get_current_date(self):
        now = datetime.datetime.now()
        return {'date': now, 'month': now.month, 'day': now.day, 'today': now.strftime('%Y-%m-%d')}

    def _load_cache_data(self):
        os.makedirs(self.cache_path, exist_ok=True)
        if constants.IS_DEV:
            if os.path.exists(self.file_data_path):
                with open(self.file_data_path, 'r', encoding='utf-8') as f:
                    try:
                        self.cache_data_map = dict(json.load(f))
                    except json.JSONDecodeError:
                        pass
            if os.path.exists(self.users_file):
                with open(self.users_file, 'r', encoding='utf-8') as f:
                    try:
                        # JSON keys must be strings, so we convert them back to int
                        self.active_user_map = {
                            int(k): v for k, v in dict(json.load(f)).items()}
                    except json.JSONDecodeError:
                        pass

        self.config['ADMIN_LIST'] = constants.ADMIN_LIST.split(
            ',') if constants.ADMIN_LIST else []
        self.config['WL_MEMBERS_LIST'] = constants.WL_MEMBERS_LIST.split(
            ',') if constants.WL_MEMBERS_LIST else []
        self.config['WL_ALLOWED_MEMBERS'] = constants.WL_ALLOWED_MEMBERS.split(
            ',') if constants.WL_ALLOWED_MEMBERS else []
        self.config['CONTAINER_CONTROLLER_LIST'] = constants.CONTAINER_CONTROLLER_LIST.split(
            ',') if constants.CONTAINER_CONTROLLER_LIST else []
        self.config['bannedUsers'] = []
        if os.getenv('BOT_STATUS') == 'maintenance':
            self.config['status'] = 'maintenance'

    async def save_user(self, event):
        if constants.IS_DEV and self.as_admin:
            try:
                if self.active_user_map:
                    # Convert map to list of tuples for JSON serialization
                    serializable_users = [
                        [id, {**user, 'id': id}] for id, user in self.active_user_map.items()]
                    with open(self.users_file, 'w', encoding='utf-8') as f:
                        json.dump(serializable_users, f)

                message = 'no active user'
                if self.active_user_map:
                    message = f"✅ Successfully save users to file: `{os.path.basename(self.users_file)}`"

                await event.respond(message, parse_mode='markdown')
            except Exception as e:
                self.logger.error(f"Saving users: {e}")

    def get_status_message(self, status: str = None):
        custom_status_message = self.config.get('statusMessage')
        message = self.status_message.get(status, self.status_message['sleep'])
        return custom_status_message.strip() if custom_status_message else message


class WLCheckerBotSendData(WLCheckerBotPreLoad):
    def __init__(self, bot: 'TelegramClient'):
        super().__init__(bot)
        self.wl_cookie = os.getenv('WL_COOKIE', '')
        self.is_expired_cookie = False
        admin_id = os.getenv('ADMIN_ID', '').split(',')[0]
        if is_number(admin_id):
            self.single_admin_id = int(admin_id)

    async def refresh_type_member(self, event: 'EventMessage'):
        user = self.current_user.get('user')
        if not user or (user and user.id != event.chat_id):
            sender = await event.get_sender()
        else:
            sender = event.chat
        if isinstance(sender, User):
            self.current_user = get_fullname(sender)
            self.as_admin = is_admin(sender, self.config)
            self.as_admin_member = is_member_as_admin(sender, self.config)
            self.as_member_container_controller = is_member_as_container_controller(
                sender, self
            )
            self.as_member_employee = is_member_as_employee(
                sender, self
            )

    def is_banned_user(self, chat: User):
        alert_message = ('គណនីរបស់អ្នកបានជាប់ក្នុងបញ្ជីរស្បែកខ្មៅ សូមទាក់ទងទៅអ្នកគ្រប់គ្រងរបស់អ្នក។\n'
                         '❌ Sorry, Your account has been banned. Please contact to admin.')
        banned_users = self.config.get('bannedUsers', [])
        is_banned = any(
            str(chat.id) == str(u) or chat.username == u or chat.first_name == u
            for u in banned_users
        )
        return is_banned, alert_message

    async def get_validation_log_code_options(self, log_code: str, chat_id: int):
        is_near_to_new_log_code = log_code.startswith('24')
        is_tracking_number = not log_code.startswith('25')
        is_new_log_code = not is_tracking_number and len(log_code) == 12
        is_old_log_code = log_code.startswith('1757')
        is_sub_log_code = is_tracking_number and 12 <= len(log_code) <= 16
        is_valid_log_code = (12 <= len(log_code) <=
                             16) if is_tracking_number else is_new_log_code

        options = {
            'isNearToNewLogCode': is_near_to_new_log_code,
            'isTrackingNumber': is_tracking_number and not is_near_to_new_log_code,
            'isNewLogCode': is_new_log_code,
            'isOldLogCode': is_old_log_code,
            'isSubLogCode': is_sub_log_code,
        }

        if is_near_to_new_log_code or not is_valid_log_code:
            if self.bot and chat_id:
                message = 'នែ៎ៗៗ! លេខបុងមិនត្រឹមត្រូវទេ។ សូមបញ្ចូលម្តងទៀត។\n'
                if is_old_log_code or is_near_to_new_log_code:
                    message += 'លេខបុងប្រភេទនេះមិនទាន់បញ្ចូលទិន្នន័យទេ សូមប្រើលេខបុងដែលចាប់ផ្តើមពីលេខ25\n'
                message += '❌ Sorry, invalid code. Please try again.'
                await self.bot.send_message(chat_id, message)
            return 'Invalid code'

        return options

    def save_cache_data(self, has_chat_data, data: DataExpand = None, has_sub_log_code_cache: bool = False):
        if not data:
            return
        log_code = data.get('logcode')
        if not log_code:
            return

        _data = self.cache_data_map.get(log_code)
        if not has_chat_data or (not has_sub_log_code_cache and not _data):
            self.cache_data_map[log_code] = data
            if constants.IS_DEV:
                try:
                    cache_data = list(self.cache_data_map.items())
                    data_length = len(cache_data)
                    if data_length > 50:
                        cache_data = cache_data[data_length - 50:]

                    if data_length > 0:
                        with open(self.file_data_path, 'w', encoding='utf-8') as f:
                            json.dump(cache_data, f, indent=2)
                except Exception as e:
                    self.logger.error(f"Saving cache data: {e}")

    async def get_data_status(self, event: 'EventMessage', cookie: str, as_admin_member=False):
        wl = WLLogistic('251209180405', cookie)
        wl.as_admin_member = as_admin_member
        status = 500
        try:
            data_list = await wl.get_first_data()
            is_require_login = isinstance(
                data_list, dict) and 'url' in data_list
            if not is_require_login and isinstance(data_list, list):
                self.config['status'] = 'active'
                self.is_expired_cookie = False
                status = 200
                await event.respond(f'✅ Successfully testing data (found {len(data_list)} items)')
            else:
                status = 500
                self.is_expired_cookie = True
                await event.respond('Login is required.')
        except ValueError as e:
            logger.error(f'{e}')

        return status

    def generate_captions(self, log_code_from_command: str, data: DataExpand, is_tracking_number: bool):
        full_caption = None
        max_full_caption = None
        caption = None

        if data:
            goods_numbers = data.get('goods_numbers')
            is_splitting = goods_numbers and len(goods_numbers) > 1

            container_num_part = (data.get('container_num') or '').split('-')
            has_container = len(container_num_part) > 1
            container_display = '.'.join(
                container_num_part[1:]) if has_container else 'N/A(ប្រហែលជើងអាកាស)'

            volume_record_str = 'N/A'
            if data.get('volume_record', '').strip():
                parts = [p for p in data['volume_record'].split('<br>') if p]

                def format_part(v):
                    v_part = v.split('=')[0] if '=' in v else v
                    try:
                        total = eval(v_part.replace('x', '*'))
                        return f"\t\t\t\t\t\t{v_part} = {total:.3f}"
                    except:
                        return f"\t\t\t\t\t\t{v_part}"

                volume_record_str = '[\n' + \
                    '\n'.join(map(format_part, parts)) + '\n\t\t\t]'

            weight_str = data.get('weight', '0')
            try:
                weight_val = float(weight_str)
                weight_str = f"{weight_val:.2f}" if len(
                    weight_str) > 5 else weight_str
            except ValueError as e:
                self.logger.error(f'{e}')

            warehousing_remarks = data.get('warehousingremarks', '')
            if bool(warehousing_remarks):
                if not self.as_admin:
                    warehousing_remarks = warehousing_remarks.split(
                        '，' if '，' in warehousing_remarks else ','
                    )[0]
                warehousing_remarks = '\t\t\t\t*\t\t\t\t||({})||'.format(
                    warehousing_remarks.replace(
                        '托', 'ប៉ាឡែត').replace('件', 'ដុំ')
                )
            full_caption = (
                f"- លេខបុង: `{data.get('logcode') if is_tracking_number else log_code_from_command}` ✅ {'ទូរចុងក្រោយ' if is_splitting else 'ទូរ'}: {container_display}\n"
                f"- កូដអីវ៉ាន់: {data.get('mark_name', '')}\n"
                f"- ចំនួន: {data.get('goods_number', '').split('.')[0]}{warehousing_remarks}\n"
                f"{f'- ចំនួនបែងចែកទូរ: [{", ".join(map(str, goods_numbers))}]\n' if is_splitting else ''}"
                f"- ទម្ងន់: {weight_str.replace('.00', '')}kg\n"
                f"- ម៉ែត្រគូបសរុប: {float(data.get('volume', 0)):.3f}m³\n"
                f"- ម៉ែត្រគូបផ្សេងគ្នា: {volume_record_str}\n"
                f"- ទំនិញ: {data.get('goods_name', '')}{' - 小件包裹(អីវ៉ាន់តូច)' if data.get('isSmallPackage') else ''}\n"
            )

            if self.as_admin or self.as_admin_member or self.as_member_container_controller:
                if has_container:
                    full_caption += f"- ទូរកុងតឺន័រ: `{container_num_part[0]}`\n"

            desc = re.sub(
                r'到達|到达', r'\g<0>(មកដល់)',
                data.get('desc', '') or ''
            )
            full_caption += f"- ផ្សេងៗ: {desc or 'N/A'}\n"
            max_full_caption = full_caption[:MAX_TEXT_LENGTH]
            caption = full_caption[:MAX_CAPTION_LENGTH]

        return {'caption': caption, 'max_full_caption': max_full_caption, 'full_caption': full_caption}

    async def send_long_message(self, entity, long_text, parse_mode='md', limit=4096, *args, **kwargs):
        if parse_mode == 'html' or parse_mode == 'htm':
            text, entities = html.parse(long_text)
        else:
            text, entities = markdown.parse(long_text, DEFAULT_DELIMITERS)

        if limit and limit <= MAX_TEXT_LENGTH:
            return await self.bot.send_message(entity, text, formatting_entities=entities, *args, **kwargs)

        messages: List['tp.Message'] = []
        for text, entities in utils.split_text(text, entities, limit=limit):
            try:
                msg = await self.bot.send_message(entity, text, formatting_entities=entities, *args, **kwargs)
                messages.append(msg)
            except ValueError as e:
                self.logger.error(f'{e}')
        return messages

    async def send_full_cation_no_image_found(self, chat_id, full_caption, data):
        message = await self.send_long_message(
            chat_id,
            f"🤷 🏞🏞 អត់មានរូបភាពទេ 🏞🏞 🤷\n\n{full_caption}",
            **get_send_message_options()
        )
        if data and data.get('smallPackageGoodsNames') and data.get('subLogCodes'):
            message = await self.send_long_message(
                chat_id,
                '=== អីវ៉ាន់តូចៗទាំងអស់ ===\n' + '\n'.join(data['smallPackageGoodsNames']), **get_send_message_options()
            )
        message = message[0] if isinstance(message, list) else message
        return {'noImage': True, 'message_id': message.id}

    async def send_full_caption(self, event, full_caption: str, log_code_from_command: str, message_id_show_more: int = None):
        buttons_options = get_send_message_options(
            translate_text=log_code_from_command,
            log_code_or_and_for_show_more=f"{log_code_from_command}|{message_id_show_more}",
            as_admin=self.as_admin
        )
        return await self.send_long_message(event.chat, full_caption, **buttons_options)

    async def show_more_data_caption(self, chat_id: int, data: DataExpand, reply_to_message_id: int = None):
        if not data:
            return

        message = (
            f"**Container Number:** `{data.get('container_num') or 'N/A(ប្រហែលជើងអាកាស)'}`\n"
            f"**Member Name:** {data.get('member_name')}\n"
            f"**开单员:** {data.get('delivery_manager_name') or 'N/A'}\n"
        )

        if (data.get('from_address') or '').strip() and (data.get('to_address') or '').strip():
            from_phone = f" ({data.get('from_phone')})" if data.get(
                'from_phone') else ''
            to_phone = f" ({data.get('to_phone')})" if data.get(
                'to_phone') else ''
            message += (
                f"**Form Name:** {data.get('from_name')}{from_phone}\n"
                f"**Form Address:** {data.get('from_address')}\n"
                f"**To Name:** {data.get('to_name')}{to_phone}\n"
                f"**To Address:** {data.get('to_address')}\n"
            )

        message += (
            f"**Total:** ||${float(data.get('total', 0)):.2f}||"
            f" ({'Paid' if data.get('payment_status') else 'Unpaid'})\n"
        )

        if data.get('expresstracking'):
            try:
                tracking_list = json.loads(data['expresstracking'])
                unique_tracking = remove_duplicate_obj_array(
                    tracking_list, 'text')
                tracking_str = '\n'.join(
                    f"**{d['text']}:** {d['time']}{f'({d.get('remark')})' if d.get(
                        'remark') else ''}"
                    for d in unique_tracking
                )
                message += f"\n===== Express Tracking =====\n{tracking_str}"
            except json.JSONDecodeError:
                pass

        if data.get('sub_logcode'):
            sub_logcodes = '\n'.join(
                f"{i+1}. `{v}`" for i, v in enumerate(data['sub_logcode'].split('@')))
            message += f"\n\n{sub_logcodes}"

        await self.send_long_message(
            chat_id, message,
            reply_to=reply_to_message_id
        )

    async def send_media_group(self, event, data: DataExpand, media: list):
        chat_id = event.chat_id
        message_id_show_more = None
        error_message_id = None
        is_error = False

        medias_chunked = chunk_array(media, 10)

        async def _send_media_group(retry=False):
            nonlocal is_error, message_id_show_more, error_message_id
            is_error = False
            just_one = len(media) == 1

            for i, media_chunk in enumerate(medias_chunked):
                input_media = media_chunk
                if data and (data.get('tryToLoadImage') or retry):
                    input_media = [{
                        **m,
                        'media': f"{constants.PUBLIC_URL}/blob/image?url={m['media']}",
                    } for m in media_chunk]

                try:
                    sent_messages = await self.bot.send_file(
                        chat_id, [m['media'] for m in input_media],
                        caption=None if just_one else [
                            m.get('caption') for m in input_media]
                    )
                    message_id_show_more = sent_messages[0].id if isinstance(
                        sent_messages, list) else sent_messages.id
                    self.logger.success(
                        f"✅ Successfully sent an album with {len(input_media)} items.")
                except Exception as e:
                    is_error = True
                    self.logger.error(f"Sending media group: {e}")
                    error_msg_sent = await self.bot.send_message(chat_id, '❌ សូមទោស! ការផ្ញើរូបភាពមានបញ្ហា សូមព្យាយាមម្តងទៀត។')
                    error_message_id = error_msg_sent.id
                    message_id_show_more = event.message.id

        await _send_media_group()

        if is_error:
            if data:
                data['tryToLoadImage'] = True
            try_loading_message = await self.bot.send_message(chat_id, '⏳ កំពុងដោះស្រាយរូបភាពដែលមានបញ្ហា...\nTrying load image...')
            await _send_media_group(retry=True)
            if error_message_id:
                try:
                    await self.bot.delete_messages(chat_id, [error_message_id, try_loading_message.id])
                except Exception:
                    pass  # Ignore if messages are already deleted

        return {'errorMessageId': error_message_id, 'isError': is_error, 'messageIdShowMore': message_id_show_more}

    def find_data_from_cache(self, log_code: str, is_tracking_number: bool, options: dict = None):
        options = options or {}
        data: DataExpand = None
        _log_code = log_code

        _data = self.cache_data_map.get(_log_code)
        if not _data and not is_tracking_number:
            for d in self.cache_data_map.values():
                if d and d.get('logcode') == log_code:
                    _log_code = d.get('logcode')
                    data = d
                    break
        else:
            data = _data

        refetch_data = True
        has_sub_log_code_cache = False

        if data and isinstance(data, dict) and 'message' not in data:
            refetch_data = False
            if options.get('showAllSmallPackage') and not data.get('smallPackageGoodsNames'):
                refetch_data = True
        elif options.get('isSubLogCode'):
            for d in self.cache_data_map.values():
                if d and d.get('sub_logcode') and log_code in d['sub_logcode']:
                    refetch_data = False
                    data = d
                    if options.get('showAllSmallPackage') and not d.get('smallPackageGoodsNames'):
                        refetch_data = True
                    else:
                        has_sub_log_code_cache = True
                    break

        return {'data': data, 'refetchData': refetch_data, 'hasSubLogCodeCache': has_sub_log_code_cache}

    async def require_login_respond(self, event: 'EventMessage'):
        if self.single_admin_id and self.config.get('status') != 'maintenance':
            self.config['status'] = 'maintenance'
            self.is_expired_cookie = True
            try:
                await self.bot.send_message(event.chat_id, self.status_message['maintenance'])
                try:
                    sticker_obj = resolve_bot_file_id(
                        STICKER_ID['working'])
                    if sticker_obj:
                        await self.bot.send_file(event.chat_id, sticker_obj)
                    else:
                        logger.info(
                            "Error: Could not resolve file_id. "
                            "The session might not have seen this file before."
                        )
                        await self.send_sticker_by_pack(event.chat_id, 'Khmer_Unity', 48)
                except ValueError as e:
                    logger.error(e)
                    pass
                await self.bot.send_message(
                    self.single_admin_id,
                    'Hey, Admin! Please login and update cookie.',
                    buttons=[
                        [
                            Button.url('Goto Login', constants.WL_LOGIN_URL),
                            Button.url('Update Cookie',
                                       constants.WL_PRIVATE_API),
                        ]
                    ]
                )
            except Exception as e:
                self.logger.error(f"Notifying admin: {e}")

    async def get_data_wl_fetching(self, event, wl: WLLogistic, log_code: str, loading_msg_id: int, options: dict = None):
        options = options or {}
        wl_data = await wl.get_data_from_log_code(log_code, options.get('showAllSmallPackage'), options.get('isSubLogCode'))

        if wl_data and wl_data.get('message') == 'not found':
            if loading_msg_id:
                try:
                    await self.bot.delete_messages(event.chat_id, [loading_msg_id])
                except Exception:
                    pass

            message = f"🤷 លេខបុង <b>{log_code}</b> មិនទាន់មានទិន្នន័យនោះទេ។\n🤓 សូមពិនិត្យមើលឡើងវិញម្តងទៀត..."
            if wl_data.get('requireLogin'):
                message = '❌ oOP! Unavailable to access data.'
            elif log_code.startswith('24'):
                message += f"\n\nលេខបុងនេះទេហី 👉 <b>{log_code.replace('24', '/25')}</b>"

            await self.bot.send_message(event.chat_id, message, parse_mode='html')

            if wl_data.get('requireLogin'):
                await self.require_login_respond(event)
            return None
        return wl_data

    async def show_data_message_and_photos(self, event: 'EventMessage', data: DataExpand, wl: WLLogistic, options: dict):
        log_code = options['logCode']
        is_tracking_number = options['isTrackingNumber']
        has_sub_log_code_cache = options['hasSubLogCodeCache']
        loading_msg_id = options.get('loadingMsgId')

        chat_id = event.chat_id
        media_data = wl.get_medias_from_data(data) if data else {
            'photos': [], 'medias': []}
        photos = media_data.get('photos', [])
        media = media_data.get('medias', [])
        has_chat_data = data.get(str(chat_id))
        if not has_chat_data and event._message_id:
            data[str(chat_id)] = {
                'message_id': event._message_id
            }

        captions = self.generate_captions(log_code, data, is_tracking_number)
        full_caption = captions.get('full_caption')
        max_full_caption = captions.get('max_full_caption')

        if max_full_caption and not photos:
            self.save_cache_data(has_chat_data, data, has_sub_log_code_cache)
            if loading_msg_id:
                try:
                    await self.bot.delete_messages(chat_id, [loading_msg_id])
                except Exception:
                    pass
                options['loadingMsgId'] = None
            return await self.send_full_cation_no_image_found(chat_id, max_full_caption, data)

        media_result = await self.send_media_group(event, data, media)
        message_id_show_more = media_result['messageIdShowMore']
        if not has_chat_data and message_id_show_more:
            data[str(event.chat_id)]['message_id'] = message_id_show_more

        if full_caption:
            await self.send_full_caption(event, full_caption, log_code, message_id_show_more)

        self.save_cache_data(has_chat_data, data, has_sub_log_code_cache)
        if loading_msg_id:
            try:
                await self.bot.delete_messages(chat_id, [loading_msg_id])
            except Exception:
                pass

    async def on_text_number_action(self, event: 'EventMessage', log_code: str, options: dict = None):
        options = options or {}
        sender = await event.get_sender()
        await self.refresh_type_member(event)

        status = self.config.get('status')
        if not self.as_admin and status in ['sleep', 'deactivated', 'maintenance']:
            message = self.get_status_message(status)
            sticker = STICKER_ID.get(status)
            if sticker:
                await self.bot.send_file(event.chat_id, sticker)
            await event.respond(message)
            return

        if not log_code:
            await event.respond(f"{sender.first_name}\nសូមបញ្ចូលលេខបុង... 👇👇👇")
            return

        is_banned, alert_message = self.is_banned_user(sender)
        if is_banned:
            await event.respond(alert_message)
            return

        loading_msg_id = None
        try:
            if constants.IS_DEV:
                loading_message = await event.respond(LOADING_TEXT)
                loading_msg_id = loading_message.id
            else:
                # In production, we just show a button and return
                await event.respond(
                    'សូមចុចប៊ូតុងខាងក្រោម! 👇',
                    buttons=ReplyInlineMarkup([
                        TypeKeyboardButtonRow([
                            KeyboardButtonWebView(
                                f"Open {log_code}",
                                f"{constants.PUBLIC_URL}/wl/{log_code}?web=html&message_id={event.message.id}"
                            )
                        ])
                    ])
                )
                return

            is_tracking_number = not log_code.startswith('25')

            wl = WLLogistic(log_code, self.wl_cookie)
            wl.as_admin_member = self.as_admin_member

            def on_error(e):
                logger.error(e)
                if 'expired' in f'{e}':
                    self.bot.loop.create_task(
                        self.require_login_respond(event))
                else:
                    self.bot.loop.create_task(event.respond(
                        'oOP! Unavailable to access data.'))
            wl.on_error = on_error

            cache_result = self.find_data_from_cache(
                log_code, is_tracking_number, options)
            data: DataExpand = cache_result['data']
            refetch_data = cache_result['refetchData']
            has_sub_log_code_cache = cache_result['hasSubLogCodeCache']

            if refetch_data:
                wl_data = await self.get_data_wl_fetching(event, wl, log_code, loading_msg_id, options)
                if not wl_data:
                    return
                data = wl_data
            if data:
                self.is_expired_cookie = False

            str_chat_id = str(event.chat_id)
            has_chat_data = str_chat_id in data and isinstance(
                data.get(str_chat_id), dict)
            if has_chat_data and data[str_chat_id].get('message_id'):
                try:
                    await self.bot.delete_messages(event.chat_id, [loading_msg_id])
                    self.logger.success('Already has data.')
                    reply_to_id = data[str_chat_id].get('message_id')
                    # msg_reply_to = await self.bot.get_messages(event.chat, ids=reply_to_id)
                    return await self.bot.send_message(
                        event.chat,
                        f'ទិន្ន័យមានរួចហើយ សូមចុចខាងលើនេះ👆👆👆 \n\n**បើមិនមានសូមចុចខាងក្រោមនេះ:\n/w_reset_data_{data['logcode']}**',
                        reply_to=reply_to_id,
                        parse_mode='markdown'
                    )
                except ValueError as e:
                    self.logger.error(f"{e}")

            await self.show_data_message_and_photos(event, data, wl, {
                'logCode': log_code,
                'isTrackingNumber': is_tracking_number,
                'hasSubLogCodeCache': has_sub_log_code_cache,
                'loadingMsgId': loading_msg_id,
                'withMore': options.get('withMore')
            })

        except Exception as e:
            self.logger.error(f"{e}")
            if loading_msg_id:
                try:
                    await self.bot.delete_messages(event.chat_id, [loading_msg_id])
                except Exception:
                    pass
            await event.respond('❌ សូមទោស! ការផ្ញើរូបភាពមានបញ្ហា សូមព្យាយាមម្តងទៀត។')

    async def on_text_check_log_code_action(self, event, log_code: str, show_all_small_package: bool = False, is_sub_log_code: bool = False):
        options = await self.get_validation_log_code_options(log_code, event.chat_id)
        if isinstance(options, str):
            return

        options['showAllSmallPackage'] = show_all_small_package
        options['isSubLogCode'] = is_sub_log_code

        await self.on_text_number_action(event, log_code, options)

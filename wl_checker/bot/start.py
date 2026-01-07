import datetime
import io
import json
import os
import re

import telethon.tl.types as tp
from PIL import Image
from telethon import Button, TelegramClient, events, functions, utils
from telethon.extensions import html, markdown
from telethon.tl.types import BotCommand, User

# from pyzbar.pyzbar import decode
try:
    from googletrans import Translator
except ImportError:
    Translator = None


from ..config import constants
from ..utils.common import chunk_array, is_number
from .notifications import broadcast_by_file_id
from .preload_bot import MAX_TEXT_LENGTH, WLCheckerBotSendData, get_fullname
from .send_options import admin_inline_keyboard_buttons
from .types import ConfigCache, EventMessage


async def config_user_with_admin_permission(self: 'WLCheckerBot', event: 'EventMessage', options: dict, as_admin: bool):
    id_username_or_first_name: str = options.get(
        'id_username_or_first_name', '').split('|')[0].strip()[:20]

    user = self.current_user['user']
    if not as_admin:
        await event.respond(f"❌ {user.first_name} អ្នកមិនមានសិទ្ធិក្នុងការបន្ថែមសមាជិកនោះទេ!")
        return

    if not id_username_or_first_name:
        return

    key = options['key']
    members = self.config.get(key, [])
    has_member = id_username_or_first_name in members
    bot_message = ''

    if options['type'] == 'add':
        if not has_member:
            members.append(id_username_or_first_name)
            self.config[key] = members
        added_message_map = {
            'WL_MEMBERS_LIST': 'បានចូលជាសមាជិកពេញសិទ្ធិ។',
            'WL_ALLOWED_MEMBERS': 'បានចូលជាសមាជិកក្នុងបេសកកម្មរុករកអីវ៉ាន់ហើយ។',
            'bannedUsers': 'added to ban list.',
        }
        added_message = added_message_map.get(key, 'added.')
        if is_number(id_username_or_first_name):
            if key == 'bannedUsers':
                user_id = int(id_username_or_first_name)
                self.active_user_map[user_id].update({'banned': True})
            id_username_or_first_name += f'|{user.first_name}'

        bot_message = f"✅ {id_username_or_first_name} {added_message}" if not has_member else f"{id_username_or_first_name} already added!"

    elif options['type'] == 'remove':
        if has_member:
            self.config[key] = [m for m in members if m !=
                                id_username_or_first_name]

        removed_message_map = {
            'WL_MEMBERS_LIST': 'បានដកចេញពីសមាជិកពេញសិទ្ធិ។',
            'WL_ALLOWED_MEMBERS': 'បានដកចេញពីសមាជិកបេសកកម្មរុករកអីវ៉ាន់ហើយ។',
            'bannedUsers': 'removed from ban list.',
        }
        removed_message = removed_message_map.get(key, 'removed.')
        if is_number(id_username_or_first_name):
            if key == 'bannedUsers':
                user_id = int(id_username_or_first_name)
                self.active_user_map[user_id].update({'banned': False})
            id_username_or_first_name += f'|{user.first_name}'
        bot_message = f"✅ {id_username_or_first_name} {removed_message}" if has_member else f"Currently, {id_username_or_first_name} is not in {key.upper()}."

    await event.respond(bot_message)


async def alert_no_permission_message(event, fullname: str):
    await event.respond(
        f"Hey, <b>{fullname}</b>!\n⚠️ You don't have permission to use this action.",
        parse_mode='html'
    )


class WLCheckerBot(WLCheckerBotSendData):
    def __init__(self, bot: TelegramClient):
        super().__init__(bot)
        self.commands_admin = [
            BotCommand('start', 'Start the bot'),
            BotCommand('settings', 'Show all button actions'),
            BotCommand('set_cookie', 'Set new cookie'),
        ]

    def start(self):
        self.add_handlers()
        print("Bot starting with all handlers...")

    def add_handlers(self):
        # Command Handlers
        @self.bot.on(events.NewMessage)
        async def message_handler(event):
            await self.handle_message(event)

        @self.bot.on(events.MessageDeleted)
        async def delete_message_handler(event: 'EventMessage | events.MessageDeleted.Event'):
            self.logger.info(event.deleted_ids)

        self.bot.add_event_handler(
            self.start_command, events.NewMessage(pattern='/start'))
        self.bot.add_event_handler(
            self.settings_command, events.NewMessage(pattern=r'(/settings|/stg)'))
        self.bot.add_event_handler(
            self.set_cookie_command, events.NewMessage(pattern='/set_cookie'))
        self.bot.add_event_handler(
            self.set_cookie_command, events.NewMessage(pattern=r'/setCookie(?: (.+))?'))
        self.bot.add_event_handler(
            self.menu_command, events.NewMessage(pattern=r'/menu (.+)'))
        self.bot.add_event_handler(
            self.show_menu_command, events.NewMessage(pattern='/show_menu'))
        self.bot.add_event_handler(
            self.remove_menu_command, events.NewMessage(pattern='/remove_menu'))
        self.bot.add_event_handler(
            self.test_command, events.NewMessage(pattern=r'/test (.+)'))
        self.bot.add_event_handler(
            self.notification_command, events.NewMessage(pattern=r'(/testNoti|/noti)'))

        # Admin User Management
        self.bot.add_event_handler(
            self.add_admin_command, events.NewMessage(pattern=r'/addAdmin (.+)'))
        self.bot.add_event_handler(
            self.remove_admin_command, events.NewMessage(pattern=r'/removeAdmin (.+)'))
        self.bot.add_event_handler(
            self.add_member_command, events.NewMessage(pattern=r'/addMember (.+)'))
        self.bot.add_event_handler(
            self.remove_member_command, events.NewMessage(pattern=r'/removeMember (.+)'))
        self.bot.add_event_handler(
            self.add_cc_command, events.NewMessage(pattern=r'/addCC (.+)'))
        self.bot.add_event_handler(
            self.remove_cc_command, events.NewMessage(pattern=r'/removeCC (.+)'))
        self.bot.add_event_handler(
            self.add_ban_user_command, events.NewMessage(pattern=r'/addBanUser (.+)'))
        self.bot.add_event_handler(self.remove_ban_user_command, events.NewMessage(
            pattern=r'/removeBanUser (.+)'))

        # Admin Action Commands
        self.bot.add_event_handler(
            self.get_log_codes_command, events.NewMessage(pattern='/getLogCodes'))
        self.bot.add_event_handler(
            self.get_logging_command, events.NewMessage(pattern='/getLogging'))
        self.bot.add_event_handler(
            self.get_config_users_command, events.NewMessage(pattern='/getConfigUsers'))
        self.bot.add_event_handler(
            self.reset_data_command, events.NewMessage(pattern='/resetData'))
        self.bot.add_event_handler(
            self.clear_all_command, events.NewMessage(pattern='/clear'))
        self.bot.add_event_handler(
            self.status_command, events.NewMessage(pattern='/status'))
        self.bot.add_event_handler(
            self.set_status_command, events.NewMessage(pattern=r'/setStatus (.+)'))

        # User Action Commands
        @self.bot.on(events.NewMessage(pattern=r'/w_reset_data_(.+)'))
        async def reset_any_data_handler(event: 'EventMessage'):
            match: 're.Match' = event.pattern_match
            log_code = match.group(1) if match else None
            if not log_code:
                return
            data = self.cache_data_map.get(log_code)
            if data and str(event.chat_id) in data:
                del data[str(event.chat_id)]
                self.cache_data_map[log_code] = data
                self.save_cache_data(False, data)
                await event.respond(
                    f'✅ បានសម្អាតទិន្ន័យរញ៉េរញ៉ៃរួចរាល់ហើយ\n**សូមចុចទីនេះ 👉 /{log_code}**',
                    parse_mode='markdown'
                )

        # Core Functionality Handlers
        self.bot.add_event_handler(
            self.handle_log_code_text, events.NewMessage(pattern=r'^\d+$'))
        self.bot.add_event_handler(
            self.handle_log_code_command, events.NewMessage(pattern=r'^/\d+$'))
        self.bot.add_event_handler(
            self.handle_photo, events.NewMessage(incoming=True, func=lambda e: e.photo))
        self.bot.add_event_handler(
            self.on_callback_query, events.CallbackQuery)
        self.bot.add_event_handler(
            self.handle_sticker_animation,
            events.NewMessage(
                incoming=True,
                func=lambda e: e.sticker or e.gif
            )
        )
        self.bot.add_event_handler(
            self.handle_web_app_data,
            events.NewMessage(incoming=True)
        )

        # General message handler (should be last)
        # self.bot.add_event_handler(self.handle_message, events.NewMessage)

    async def _execute_admin_command(self, func, event, *args, **kwargs):
        await self.refresh_type_member(event)
        if self.as_admin:
            await func(event, *args, **kwargs)
        else:
            await alert_no_permission_message(event, self.current_user.get('fullname', ''))

    async def _execute_user_config_command(self, event, key, type):
        await self.refresh_type_member(event)
        await config_user_with_admin_permission(
            self,
            event,
            {'key': key, 'type': type,
                'id_username_or_first_name': event.pattern_match.group(1)},
            self.as_admin
        )

    # Command Handlers
    async def add_admin_command(self, event): await self._execute_user_config_command(
        event, 'ADMIN_LIST', 'add')

    async def remove_admin_command(self, event): await self._execute_user_config_command(
        event, 'ADMIN_LIST', 'remove')

    async def add_member_command(self, event): await self._execute_user_config_command(
        event, 'WL_MEMBERS_LIST', 'add')

    async def remove_member_command(self, event): await self._execute_user_config_command(
        event, 'WL_MEMBERS_LIST', 'remove')

    async def add_cc_command(self, event): await self._execute_user_config_command(
        event, 'CONTAINER_CONTROLLER_LIST', 'add')

    async def remove_cc_command(self, event): await self._execute_user_config_command(
        event, 'CONTAINER_CONTROLLER_LIST', 'remove')

    async def add_ban_user_command(
        self, event): await self._execute_user_config_command(event, 'bannedUsers', 'add')

    async def remove_ban_user_command(
        self, event): await self._execute_user_config_command(event, 'bannedUsers', 'remove')

    async def start_command(self, event: 'EventMessage'):
        sender = await event.get_sender()
        await event.respond(f"សួស្តី! **{sender.first_name}**\nសូមបញ្ចូលលេខបុង... 👇👇👇")

    async def settings_command(self, event):
        await self.refresh_type_member(event)
        if self.as_admin:
            status = self.config.get('status', 'active')
            buttons = chunk_array([Button.inline(
                b['text'], b['callback_data'].encode()) for b in admin_inline_keyboard_buttons], 3)

            if not constants.IS_DEV:
                webhook_buttons = [
                    Button.web_app('Open Webhook Info',
                                   f"{constants.PUBLIC_URL}/api/webhook-info"),
                    Button.web_app(
                        'Set Webhook', f"{constants.PUBLIC_URL}/api/set-webhook?user={self.config.get('ADMIN_LIST', [''])[0]}")
                ]
                buttons.append(webhook_buttons)

            await event.respond(f'All buttons for Administrators. Status: {status.upper()}', buttons=buttons)
        else:
            await alert_no_permission_message(event, self.current_user.get('fullname', ''))

    async def set_cookie_command(self, event: 'EventMessage'):
        await self.refresh_type_member(event)
        if not self.as_admin:
            return await alert_no_permission_message(event, self.current_user.get('fullname', ''))

        pattern_match: 're.Match' = event.pattern_match
        cookie = pattern_match.group(1)
        if cookie and cookie.strip():
            await self.set_cookie(event, cookie.strip(), testing_data=True, as_admin_member=self.as_admin_member)
        else:
            self.config['waitingCookie'] = True
            await event.respond('Please give me the cookie.')

    async def set_cookie(self, event: 'EventMessage', cookie: str, testing_data=False, as_admin_member=False):
        self.wl_cookie = cookie
        self.config['cookie'] = cookie
        await event.respond('✅ Successfully set new cookie. Then try to get data...')

        if testing_data:
            await self.get_data_status(event, cookie, as_admin_member)

    async def test_command(self, event):
        await self.refresh_type_member(event)
        if not self.as_admin:
            return

        base = event.pattern_match.group(1).strip()
        if not base:
            return
        if '.' not in base:
            base += '.jpg'

        url = f"{constants.PUBLIC_URL}/blob/image?url={constants.WL_PUBLIC_URL}/upload/{base}"
        try:
            await self.bot.send_file(event.chat_id, url)
        except Exception as e:
            self.logger.error(f"Sending test photo: {e}")

    async def menu_command(self, event, type: str = 'off'):
        await self.refresh_type_member(event)
        if self.as_admin:
            commands_to_set = [] if type in [
                'off', 'hidden', 'disable'] else self.commands_admin
            try:
                target_peer = await self.bot.get_input_entity(event.chat_id)
                await self.bot(functions.bots.SetBotCommandsRequest(
                    scope=tp.BotCommandScopePeer(target_peer),
                    lang_code='en',
                    commands=commands_to_set
                ))
                self.logger.success('Command menu updated successfully.')
            except Exception as e:
                self.logger.error(f"Failed to set commands: {e}")
        else:
            await alert_no_permission_message(event, self.current_user.get('fullname', ''))

    async def show_menu_command(self, event):
        await self.menu_command(event, 'on')

    async def remove_menu_command(self, event):
        await self.menu_command(event, 'off')

    async def notification_command(self, event: 'EventMessage'):
        await self.refresh_type_member(event)
        if self.as_admin:
            is_test = event.raw_text.startswith('/test')
            await broadcast_by_file_id(self.bot, self.active_user_map, self.single_admin_id if is_test else None)
        else:
            await alert_no_permission_message(event, self.current_user.get('fullname', ''))

    async def get_config_users_command(self, event):
        await self._execute_admin_command(self.get_config_users, event)

    async def get_active_users_command(self, event):
        await self._execute_admin_command(self.get_active_users, event)

    async def save_user_command(self, event):
        await self._execute_admin_command(self.save_user, event)

    async def reset_data_command(self, event):
        await self._execute_admin_command(self.reset_data, event)

    async def clear_all_command(self, event):
        await self._execute_admin_command(self.clear_all, event)

    async def get_log_codes_command(self, event):
        await self._execute_admin_command(self.get_log_codes, event)

    async def get_logging_command(self, event):
        await self._execute_admin_command(self.get_logging, event)

    async def status_command(self, event):
        await self._execute_admin_command(self.show_status, event)

    async def set_status_command(self, event):
        await self.refresh_type_member(event)
        if not self.as_admin:
            return

        parts = event.pattern_match.group(1).split('|', 1)
        status = parts[0].strip()
        custom_message = parts[1].strip() if len(parts) > 1 else None

        if custom_message:
            self.config['statusMessage'] = custom_message

        self.config['status'] = status
        await event.respond(f"Bot now is {status or 'running normal'}.")

    async def get_config_users(self, event: 'EventMessage'):
        admin_list = []
        user_list = []
        user_employee_list = []
        user_controller_list = []
        user_banned_list = []
        try:
            for admin_id in self.config['ADMIN_LIST']:
                admin_list.append(admin_id)
            for user in self.active_user_map.values():
                user_id = str(user['id'])
                user_str = user.get('username')
                fwu = full_name or user_str or user['fullnameWithUsername']
                full_name = user.get(
                    'fullname') or user['fullnameWithUsername']
                if not user_str or not bool(user_str):
                    user_str = '<a href="tg://user?id={}">{}</a>'.format(
                        user_id,
                        full_name
                    )
                else:
                    user_str = f'@{user_str}'
                if user.get('banned', False) == True:
                    user_banned_list.append(user_str)
                elif user_id in self.config['CONTAINER_CONTROLLER_LIST'] or fwu in self.config['CONTAINER_CONTROLLER_LIST']:
                    user_controller_list.append(user_str)
                elif user_id in self.config['WL_ALLOWED_MEMBERS'] or fwu in self.config['WL_ALLOWED_MEMBERS']:
                    user_employee_list.append(user_str)

        except ValueError as e:
            self.logger.error(f'{e}')
        data = (
            '✅ Admin List\n'
            f"{'\n'.join(admin_list)}\n\n"
            '✅ Active User List\n'
            f"{'\n'.join(user_employee_list)}\n\n"
            '✅ Controller User List\n'
            f"{'\n'.join(user_controller_list)}\n\n"
            '❌ Banned User List\n'
            f"{'\n'.join(user_banned_list)}\n\n"
            f"Cookie: <code>{self.wl_cookie.split('=')[1]}</code>{' (Expired)' if self.is_expired_cookie else ''}"
        )
        text, entities = html.parse(data)
        for text, entities in utils.split_text(text, entities):
            await self.bot.send_message(event.chat, text, formatting_entities=entities, reply_to=event._message_id)
        # await event.respond(data[:MAX_TEXT_LENGTH])

    async def get_active_users(self, event):
        if not self.active_user_map:
            return await event.respond('no active user')

        buttons = chunk_array([
            Button.inline(d['fullnameWithUsername'],
                          f"user_info_{id}".encode())
            for id, d in self.active_user_map.items()
        ], 3)
        await event.respond('All active members of WL Checker Bot', buttons=buttons)

    async def reset_data(self, event):
        self.cache_data_map.clear()
        if constants.IS_DEV and os.path.exists(self.file_data_path):
            os.remove(self.file_data_path)
        await event.respond('✅ Successfully data reset')

    async def clear_all(self, event):
        message = '✅ Done!!!'
        if constants.IS_DEV:
            try:
                files_in_cache = os.listdir(self.cache_path)
                for file in files_in_cache:
                    if file.endswith('.json') and file != self.current_file_name:
                        os.remove(os.path.join(self.cache_path, file))
            except Exception as e:
                message = f'❌ Failed to clear cache: {e}'
        await event.respond(message)

    async def get_log_codes(self, event):
        if not self.cache_data_map:
            return await event.respond('No LogCodes')

        message = '\n'.join(
            f"/{d.get('logcode')} ({d.get('mark_name')} - P:{len(d.get('warehousing_pic', '').split(','))})"
            for d in self.cache_data_map.values()
        )
        await event.respond(message[:MAX_TEXT_LENGTH])

    async def get_logging(self, event: 'EventMessage'):
        active_users_with_logging = [
            u for u in self.active_user_map.values() if u.get('logging')]
        if not active_users_with_logging:
            return await event.respond('Nobody actives today.')

        today = self._get_current_date()['today']
        message = '\n'.join(
            f"🧑 <strong>{u['fullnameWithUsername']}</strong>\n {'\n'.join(u['logging'][-10:])}"
            for u in active_users_with_logging
        ).replace(today, 'TODAY')
        text, entities = html.parse(message)
        for text, entities in utils.split_text(text, entities):
            await self.bot.send_message(event.chat, text, formatting_entities=entities)
        # await event.respond(message[:MAX_TEXT_LENGTH], parse_mode='html')

    async def show_status(self, event: 'EventMessage'):
        status = self.config.get('status', 'active')
        buttons = chunk_array([
            Button.inline(f'Set to {s.upper()}', f'set_status_{s}'.encode())
            for s in ['active', 'sleep', 'deactivated', 'maintenance']
        ], 2)
        if status == 'active':
            status += ' 🟢'
        else:
            status += ' 🔴'

        await event.respond(f'Currently, the Bot is {status}.', buttons=buttons)

    # Core Logic Handlers
    async def handle_log_code_text(self, event):
        log_code = event.raw_text.strip()
        await self.on_text_check_log_code_action(event, log_code)

    async def handle_log_code_command(self, event):
        log_code = event.raw_text.strip()[1:]
        await self.on_text_check_log_code_action(event, log_code)

    async def handle_photo(self, event: 'EventMessage'):
        loading_message: 'EventMessage' = await event.respond('🧐 Scanning image, please wait...')
        try:
            path = await self.bot.download_media(event.message.photo, file=io.BytesIO())
            path.seek(0)
            image = Image.open(path)

            decoded_objects = decode(image)
            if not decoded_objects:
                return await loading_message.edit('សុំរូបភាពច្បាស់បន្តិចមក!!!\n❌ No barcode or QR code detected.')

            log_code = decoded_objects[0].data.decode(
                'utf-8').strip().split('-')[0]
            await loading_message.edit(f"លេខកូដ: `{log_code or 'រកអត់ឃើញ'}`", parse_mode='markdown')

            if log_code:
                await self.on_text_check_log_code_action(event, log_code)

        except Exception as e:
            await loading_message.edit('⚠️ An error occurred while processing the image.')
            self.logger.error(f"Processing photo: {e}")

    async def on_callback_query(self, event: 'events.CallbackQuery.Event'):
        action: str = event.data.decode('utf-8')
        await self.refresh_type_member(event)

        if action == 'delete':
            return await event.delete()

        elif action.startswith('tr_from_'):
            if not Translator:
                return await event.answer('Translation library not installed.', alert=True)

            _, text_to_translate = action.split('|', 1)
            log_code = text_to_translate
            data = self.cache_data_map.get(log_code)
            if not data or not data.get('goods_name'):
                return await event.answer('No data to translate.', alert=True)

            try:
                await event.answer('Translating...')
                translator = Translator()
                res = await translator.translate(data['goods_name'], dest='km')
                if not self.as_admin:
                    self.logging_cache.add(
                        f"👉 {self.current_user['fullname']} clicked translate for /{log_code}")
                await event.reply(f"{data['goods_name']}\n👉👉👉 {res.text}")
            except Exception as e:
                self.logger.error(f"Translation: {e}")
                await event.answer('❌ Translation failed!', alert=True)

        elif action.startswith('show_more_data'):
            log_code, message_id_str = action.replace(
                'show_more_data', '').split('|')
            data = self.cache_data_map.get(log_code)
            if not data and not log_code.startswith('25'):
                data = next((d for d in self.cache_data_map.values()
                            if d and log_code in d.get('sub_logcode', '')), None)

            if not data:
                return await event.answer('Data not found in cache.', alert=True)

            if not self.as_admin:
                self.logging_cache.add(
                    f"👉 {self.current_user['fullname']} clicked show more for /{log_code}")
            await self.show_more_data_caption(event.chat_id, data, int(message_id_str) if is_number(message_id_str) else None)

        elif action.startswith('user_info_'):
            user_id_str = action.replace('user_info_', '')
            if is_number(user_id_str):
                member = self.active_user_map.get(int(user_id_str))
                if member:
                    logging = member.get('logging', [])
                    member_info = {k: v for k,
                                   v in member.items() if k != 'logging'}
                    member_info['id'] = f"<code>{member_info['id']}</code>"

                    today = self._get_current_date()['today']
                    message = json.dumps(
                        member_info, indent=2) + f"\n\n<b>Logging:</b>\n" + '\n'.join(logging).replace(today, 'TODAY')
                    await event.respond(message, parse_mode='html', buttons=[
                        [Button.inline('Ban', f'ban_user_{user_id_str}'.encode()),
                         Button.inline('Remove Ban', f'remove_ban_user_{user_id_str}'.encode())]
                    ])

        elif action.startswith('ban_user_') or action.startswith('remove_ban_user_'):
            user_id = action.split('ban_user_')[1]
            if is_number(user_id):
                await config_user_with_admin_permission(self, event, {
                    'key': 'bannedUsers',
                    'type': 'remove' if action.startswith('remove') else 'add',
                    'id_username_or_first_name': user_id
                }, self.as_admin)

        elif action.startswith('set_status_'):
            if self.as_admin:
                status = action.replace('set_status_', '')
                self.config['status'] = status
                await event.edit(self.status_message.get(status, ''))
                await event.answer(f"Status set to {status}")
            else:
                await event.answer("You don't have permission.", alert=True)

        elif action.startswith('refresh_webhook'):
            # This logic would typically involve making an HTTP request to your webhook endpoint
            await event.answer('Refreshing webhook info (placeholder)...', alert=True)

        # Admin inline keyboard actions
        admin_actions = {
            'getLogCodes': self.get_log_codes, 'getLogging': self.get_logging, 'setStatus': self.show_status,
            'getConfigUsers': self.get_config_users, 'getActiveUsers': self.get_active_users,
            'saveUsers': self.save_user, 'resetData': self.reset_data, 'clear': self.clear_all,
        }
        if action in admin_actions:
            await self._execute_admin_command(admin_actions[action], event)
        else:
            await event.answer()

    async def handle_sticker_animation(self, event: 'EventMessage'):
        await self.refresh_type_member(event)
        # if not self.as_admin:
        #     return

        # self.logger.info('message', event.sticker or event.gif)

        sticker = event.sticker or event.gif
        if sticker:
            sticker_id = sticker.id
            access_hash = sticker.access_hash
            count = 0
            file_name = None
            pack_title = None
            pack_short_name = None
            for i, attr in enumerate(sticker.attributes):
                # self.logger.info(i, attr.__class__, type(attr))
                if not file_name and isinstance(attr, tp.DocumentAttributeFilename):
                    count += 1
                    file_name = attr.file_name
                if not pack_short_name and hasattr(attr, 'stickerset') and hasattr(attr.stickerset, 'short_name'):
                    count += 1
                    pack_short_name = attr.stickerset.short_name
                if not pack_short_name and isinstance(attr, tp.DocumentAttributeSticker):
                    count += 1
                    # Check if the sticker actually belongs to a pack
                    if isinstance(attr.stickerset, tp.InputStickerSetEmpty):
                        await event.reply(
                            "This sticker doesn't belong to a pack (it's likely a standalone file)."
                        )
                        return

                    try:
                        full_set: tp.TypeStickerSetCovered = await self.bot(functions.messages.GetStickerSetRequest(
                            stickerset=attr.stickerset,
                            hash=0
                        ))

                        # Extract the short_name
                        pack_short_name = full_set.set.short_name
                        pack_title = full_set.set.title

                    except Exception as e:
                        await event.reply(f"Could not fetch pack info: {str(e)}")

                if count >= 2:
                    break

            api_file_id = None
            try:
                api_file_id = utils.pack_bot_file_id(sticker)
            except ValueError as e:
                self.logger.error(f'{e}')

            file_name = 'sticker.webp'  # Default for stickers
            pack_title = pack_title or 'unknown'
            pack_short_name = pack_short_name or 'unknown'

            data_str = (
                f"**Sticker ID:** `{sticker_id}`\n"
                f"**Sticker Access Hash:** `{access_hash}`\n"
                f"**Sticker File ID:** `{api_file_id or 'unknown'}`\n"
            )
            if event.sticker:
                data_str = (
                    f"**Pack Title:** {pack_title}\n"
                    f"**Short Name:** `{pack_short_name}`\n"
                    f"{data_str}"
                    f"**Link:** https://t.me/addstickers/{pack_short_name}"
                )
            await event.reply(data_str)
            # if api_file_id:
            #     try:
            #         await self.bot.send_file(event.chat_id, utils.resolve_bot_file_id(api_file_id))
            #     except ValueError as e:
            #         self.logger.error(f'reply sticker {e}')

    async def handle_web_app_data(self, event: 'EventMessage'):
        message = event.message
        if isinstance(event.message, str) or not isinstance(message.action, tp.MessageActionWebViewDataSentMe):
            return
        action = message.action
        data_str = action.data
        try:
            parsed_data = json.loads(data_str)
            await event.respond(
                f"✅ **Data received from Web App:**\n\n"
                f"**Name:** {parsed_data.get('name')}\n"
                f"**Result:** {parsed_data.get('result')}",
                parse_mode='markdown'
            )
        except json.JSONDecodeError:
            await event.respond(f"Raw data received: {data_str}")

    async def handle_message(self, event: 'EventMessage'):
        await self.refresh_type_member(event)
        sender = self.current_user.get('user')
        if not sender:
            return

        text = event.raw_text.strip()

        if self.as_admin and self.config.get('waitingCookie') and text:
            self.config['waitingCookie'] = False
            await self.set_cookie(event, text, testing_data=True, as_admin_member=self.as_admin_member)
            return

        # Logging logic
        name_with_chat_id = f"{self.current_user['fullname']}|{event.chat_id}"
        current_date_string = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        text_log = text if text.startswith('/') else f"<code>{text}</code>"
        logging = ['message', text_log, 'by user:',
                   name_with_chat_id, 'at', current_date_string]
        self.logger.info(' '.join(logging))

        if self.current_date['day'] == datetime.datetime.now().day:
            if not self.as_admin:
                user_id = sender.id
                active_user = self.active_user_map.get(user_id, {})
                user_logging = active_user.get('logging', [])
                user_logging.append(
                    ' '.join(logging[1:2] + logging[4:]))  # msg + time

                self.add_new_user(user_id, user_logging[-15:])
        else:
            self.active_user_map.clear()
            self.current_date = self._get_current_date()

        # Check for banned commands for non-admins
        if any(text.startswith(t) for t in ['/add', '/remove', '/get', '/set', '/reset', '/clear', '/show']) and not self.as_admin:
            await alert_no_permission_message(event, self.current_user['fullname'])
            return

        # Clean up old invalid messages
        chat_id, message_id = self.invalid_message.get(
            'chatId'), self.invalid_message.get('messageId')
        if chat_id and message_id:
            try:
                await self.bot.delete_messages(chat_id, [message_id])
                self.invalid_message = {'chatId': None, 'messageId': None}
            except Exception:
                pass

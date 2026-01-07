from typing import List, Literal, Optional

from telethon.tl.custom import Button
from telethon.tl.types import Message

delete_inline_keyboard_button = Button.inline('Delete', b'delete')


def get_send_message_options(
    chat: Optional[Message] = None,
    inline_keyboard_buttons: Optional[List[Button]] = None,
    translate_text: Optional[str] = None,
    log_code_or_and_for_show_more: Optional[str] = None,
    as_admin: bool = False,
    **kwargs
) -> dict:

    default_inline_keyboard_buttons = [delete_inline_keyboard_button]
    if inline_keyboard_buttons:
        default_inline_keyboard_buttons.extend(inline_keyboard_buttons)

    if translate_text and translate_text.strip():
        default_inline_keyboard_buttons.append(
            translate_inline_keyboard_button('zh', translate_text)
        )

    inline_keyboard = [default_inline_keyboard_buttons]

    if log_code_or_and_for_show_more and as_admin:
        inline_keyboard.append([
            show_more_data_inline_keyboard_button(
                log_code_or_and_for_show_more)
        ])

    final_options = kwargs.copy()
    final_options['buttons'] = inline_keyboard

    return final_options


admin_inline_keyboard_buttons = [
    {'text': '🆔 LogCodes', 'callback_data': 'getLogCodes'},
    {'text': '📊 Logging', 'callback_data': 'getLogging'},
    {'text': '🟢 Status', 'callback_data': 'setStatus'},
    {'text': '👨‍⚖ Config Users', 'callback_data': 'getConfigUsers'},
    {'text': '👥 Active Users', 'callback_data': 'getActiveUsers'},
    {'text': '💾 Save Users', 'callback_data': 'saveUsers'},
    {'text': '🔄 Reset Data', 'callback_data': 'resetData'},
    {'text': '🚮 Clear All', 'callback_data': 'clear'},
]

AdminInlineKeyboardAction = Literal[
    'getLogCodes', 'getLogging', 'setStatus', 'getConfigUsers',
    'getActiveUsers', 'saveUsers', 'resetData', 'clear'
]


def translate_inline_keyboard_button(from_lang: str, text: str) -> Button:
    return Button.inline('បកប្រែឈ្មោះទំនិញ', f'tr_from_{from_lang}|{text}'.encode())


def show_more_data_inline_keyboard_button(log_code_and_message_id: str) -> Button:
    return Button.inline('Show More', f'show_more_data{log_code_and_message_id}'.encode())

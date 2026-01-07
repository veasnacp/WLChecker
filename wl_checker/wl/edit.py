import json
import os
from functools import reduce
from typing import Any, Dict, List, Optional, TypedDict, Union

import aiohttp

from ..config import constants
from ..utils.common import is_object, remove_duplicate_array, remove_duplicate_obj_array
from .types import Data


class MediaType(TypedDict):
    type: str
    media: str
    caption: Optional[str]


class DataExpand(Data, total=False):
    isSmallPackage: bool
    smallPackageGoodsNames: List[str]
    subLogCodes: List[str]
    tryToLoadImage: bool
    medias: List[MediaType]
    goods_numbers: List[int]


class WLLogistic:
    def __init__(self, log_code: Union[str, int] = '', cookie: str = ''):
        self._current_log_code = log_code
        self.set_cookie(cookie)
        self.as_admin_member = False
        self.headers = {
            'accept': 'application/json, text/javascript, */*; q=0.01',
            'accept-language': 'en-US,en;q=0.9,km;q=0.8',
            'cache-control': 'no-cache',
            'pragma': 'no-cache',
            'priority': 'u=1, i',
            'sec-ch-ua': '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"',
            'sec-fetch-dest': 'empty',
            'sec-fetch-mode': 'cors',
            'sec-fetch-site': 'same-origin',
            'x-requested-with': 'XMLHttpRequest',
            'cookie': self._cookie,
            'Referer': f"{constants.WL_PUBLIC_URL}/admin/index/index.html",
        }

    def set_cookie(self, cookie: str):
        _name = 'PHPSESSID='
        if not cookie.startswith(_name):
            cookie = f"{_name}{cookie}"
        self._cookie = cookie

    def _api_url_log_code(self, id: Union[str, int] = None) -> str:
        pid = f"&pid={id}" if id else ''
        return (f"{constants.WL_PUBLIC_URL}/index.php/admin/order/warehouse?do=list&spot_id=1000&spot_code=JPZ"
                f"&page=1&limit=10&logcode={self._current_log_code}&mark_name=&goods_name=&date=&sub_type="
                f"&container_num={pid}&status=0")

    async def get_first_data(self) -> Union[List[Data], Dict[str, Any]]:
        async with aiohttp.ClientSession(headers=self.headers) as session:
            async with session.get(self._api_url_log_code()) as res:
                # response_json = await res.json()
                # Resolve error unexpected mimetype(text/html), but data is json
                response_json = json.loads(await res.text())
                return response_json.get('data', [])

    async def get_data_from_log_code(
        self, log_code: Union[str, int] = None, show_all_small_package=False, is_sub_log_code=False
    ) -> Optional[Dict[str, Any]]:
        if log_code:
            self._current_log_code = log_code

        try:
            data_list = await self.get_first_data()
            if isinstance(data_list, dict) and 'url' in data_list:
                return {'message': 'not found', 'path': data_list['url'], 'requireLogin': True}
            if not data_list:
                return {'message': 'not found'}

            data_0 = None
            if show_all_small_package or is_sub_log_code:
                data_0 = data_list[0] if data_list else {}
            else:
                data_0 = next((d for d in data_list if d.get(
                    'logcode') == str(self._current_log_code)), {})

            if not data_0:
                return {'message': 'not found'}

            id_ = data_0.get('id')
            is_small_package = '件合' in data_0.get('goods_name', '')

            if not show_all_small_package and is_small_package:
                data_0['isSmallPackage'] = True
                return data_0

            if id_:
                async with aiohttp.ClientSession(headers=self.headers) as session:
                    async with session.get(self._api_url_log_code(id_)) as res:
                        data_list_pid = (await res.json()).get('data', [])

                if show_all_small_package:
                    sub_log_codes = [data_0['logcode']]
                    small_package_goods_names = []
                    contact = {}

                    def reducer(acc, prev):
                        i = len(small_package_goods_names)
                        goods_name = prev.get('goods_name', '').strip()
                        material = prev.get('material', '').strip()
                        sub_logcode = prev.get('sub_logcode', '')
                        volume = prev.get('volume', '0')
                        weight = prev.get('weight', '0')
                        total = prev.get('total', '0')

                        detail_goods_name = (
                            f"{i + 1}. {goods_name}{f' ({material})' if material else ''} - "
                            f"{sub_logcode}\n\t\t 🔹 {volume}m³ | {weight}kg | ${total}"
                        )
                        small_package_goods_names.append(detail_goods_name)
                        if sub_logcode:
                            sub_log_codes.append(sub_logcode)

                        if not contact.get('from_address') and not contact.get('to_address'):
                            contact.update({
                                'from_address': prev.get('from_address'),
                                'from_name': prev.get('from_name'),
                                'from_phone': prev.get('from_phone'),
                                'to_address': prev.get('to_address'),
                                'to_name': prev.get('to_name'),
                                'to_phone': prev.get('to_phone'),
                            })
                            acc.update(contact)
                        return acc

                    data = reduce(reducer, data_list_pid, data_0)
                    data.update({
                        'smallPackageGoodsNames': small_package_goods_names,
                        'subLogCodes': sub_log_codes,
                        'isSmallPackage': is_small_package,
                        'logcode': log_code
                    })
                    return data

                data_update = {
                    'total': [], 'goods_number': [], 'weight': [], 'net_weight': [], 'volume': [],
                    'volume_record': [], 'warehousing_pic': [], 'goods_name': [], 'sub_logcode': []
                }
                medias = []

                data = next((d for d in data_list_pid if d.get(
                    'pid') == id_), data_0 or {})

                for d in data_list_pid:
                    for k in data_update.keys():
                        if k in d:
                            value = d[k]
                            if k not in ['volume_record', 'warehousing_pic', 'goods_name', 'sub_logcode']:
                                try:
                                    value = float(value)
                                    if value.is_integer():
                                        value = int(value)
                                except (ValueError, TypeError):
                                    value = 0
                            elif k == 'goods_name' and d.get('material', '').strip():
                                value = f"{d['goods_name']} ({d['material']})"

                            if k == 'warehousing_pic' and isinstance(value, str) and value:
                                for image in value.strip().split(','):
                                    if image and not any(m['media'] == image for m in medias):

                                        def get_more_text():
                                            text = f"- ផ្សេងៗ: {d.get('desc', '')}\n"
                                            if self.as_admin_member and d.get('expresstracking'):
                                                try:
                                                    tracking = json.loads(
                                                        d['expresstracking'])
                                                    unique_tracking = remove_duplicate_obj_array(
                                                        tracking, 'text')
                                                    tracking_lines = [
                                                        f"🔹 {t['text']}: {t['time']}{f'({t.get('remark')})' if t.get(
                                                            'remark') else ''}"
                                                        for t in unique_tracking
                                                    ]
                                                    text = "\n===== Express Tracking =====\n" + \
                                                        '\n'.join(
                                                            tracking_lines)
                                                except (json.JSONDecodeError, KeyError):
                                                    pass
                                            return text

                                        caption = (
                                            f"- ទំនិញ: {d.get('goods_name', '')}{f' ({d.get('material', '').strip()})' if d.get(
                                                'material', '').strip() else ''}\n"
                                            f"- TN: {d.get('sub_logcode') or 'N/A'}\n"
                                            f"- ចំនួន: {d.get('goods_number')}\n"
                                            f"- ទម្ងន់: {d.get('weight')}kg\n"
                                            f"- ម៉ែត្រគូបសរុប: {d.get('volume')}m³\n"
                                            f"- ម៉ែត្រគូបផ្សេងគ្នា: {d.get('volume_record', '').replace('<br>', ' ,') or 'N/A'}\n"
                                            f"{get_more_text()}"
                                        )[:1024]
                                        medias.append(
                                            {'type': 'photo', 'media': image, 'caption': caption})

                            elif k == 'sub_logcode' and isinstance(value, str) and value:
                                value = f"{d.get('sub_order') or ''} | {value} | {d.get('goods_name')} | {d.get('weight')}kg | {d.get('volume')} | ${d.get('total')}"

                            if bool(value):
                                data_update[k].append(value)

                for key, original_value in data_0.items():
                    if key not in data and original_value:
                        data[key] = original_value

                if any(data_update.values()):
                    for k in data_update.keys():
                        if k in ['volume_record', 'warehousing_pic', 'goods_name', 'sub_logcode']:
                            separator = '@' if k == 'sub_logcode' else (
                                '' if k == 'volume_record' else ',')
                            data[k] = separator.join(
                                map(str, remove_duplicate_array(data_update[k])))
                        else:
                            data[k] = str(sum(filter(None, data_update[k])))
                data['logcode'] = log_code
                return {**data, 'medias': medias, 'goods_numbers': data_update['goods_number']}

            return {'message': 'not found'}

        except Exception as e:
            self.on_error(e)
            return None

    def get_photo_from_data(self, data: Data) -> List[str]:
        pics = data.get('warehousing_pic', '')
        if not pics:
            return []
        return [f"{constants.WL_PUBLIC_URL}/upload/{p}" for p in pics.split(',') if p and p != 'null']

    def get_medias_from_data(self, data: DataExpand) -> Dict[str, Union[List[MediaType], List[str]]]:
        if 'medias' in data and data['medias']:
            photos = []
            medias = []
            for prev in data['medias']:
                if prev.get('media') and prev['media'] != 'null' and prev['media'] not in photos:
                    m = {
                        **prev, 'media': f"{constants.WL_PUBLIC_URL}/upload/{prev['media']}"}
                    medias.append(m)
                    photos.append(m['media'])
            return {'medias': medias, 'photos': photos}

        photos = self.get_photo_from_data(data)
        medias = [{'type': 'photo', 'media': p,
                   'caption': data.get('goods_name')} for p in photos]
        return {'medias': medias, 'photos': photos}

    def on_error(self, error: Exception):
        # Placeholder for error handling
        print(f"Error in WLLogistic: {error}")

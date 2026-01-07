from datetime import datetime
from typing import List, Literal, Optional, TypedDict, Union

from telethon import events
from telethon.client import MessageMethods
from telethon.tl.custom.message import Message as TMessage
from telethon.tl.types import User


class ConfigCache(TypedDict, total=False):
    cookie: str
    ADMIN_LIST: List[str]
    WL_MEMBERS_LIST: List[str]
    WL_ALLOWED_MEMBERS: List[str]
    CONTAINER_CONTROLLER_LIST: List[str]
    bannedUsers: List[str]
    status: Union[Literal['active', 'sleep',
                          'deactivated', 'maintenance'], str]
    statusMessage: str
    waitingCookie: bool


# MapConfig can be represented as a standard dictionary in Python for simplicity
# For stronger typing, a custom class wrapper around a dict could be used.
class MapConfig(ConfigCache):
    ...


class ActiveUserData(TypedDict, total=False):
    fullname: str
    fullnameWithUsername: str
    id: Union[int, str]
    username: Optional[str]
    logging: Optional[List[str]]
    lastActive: datetime
    banned: Optional[bool]


class OnTextNumberActionOptions(TypedDict, total=False):
    withMore: bool
    showAllSmallPackage: bool
    isSubLogCode: bool
    isNearToNewLogCode: bool
    isTrackingNumber: bool
    isNewLogCode: bool
    isOldLogCode: bool


class GetFullname(TypedDict, total=False):
    fullname: str
    fullnameWithUsername: str
    user: User


class EventMessage(TMessage, MessageMethods, events.NewMessage.Event):
    ...

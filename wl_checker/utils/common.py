import asyncio
import json
from typing import Any, Dict, List, TypeVar, Union

T = TypeVar('T')


def is_object(obj: Any) -> bool:
    return isinstance(obj, dict)


def is_array(array: Any) -> bool:
    return isinstance(array, list)


def remove_undefined(obj: Dict[Any, Any]) -> Dict[Any, Any]:
    return {k: v for k, v in obj.items() if v is not None}


def is_number(n: Any) -> bool:
    if isinstance(n, (int, float, str)):
        try:
            float(n)
            return True
        except (ValueError, TypeError):
            return False
    return False


def to_capitalized(words: str) -> str:
    return words.title()


async def sleep(delay_in_second: float):
    await asyncio.sleep(delay_in_second)


def remove_duplicate_obj_array(arr: List[Dict[str, Any]], key: str) -> List[Dict[str, Any]]:
    return list({item[key]: item for item in arr}.values())


def remove_duplicate_array(arr: List[T]) -> List[T]:
    return list(set(arr))


def stringify(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value)


def chunk_array(array: List[T], chunk_size: int) -> List[List[T]]:
    """
    Splits a list into smaller chunks of a specified size.
    """
    result = []
    for i in range(0, len(array), chunk_size):
        chunk = array[i:i + chunk_size]
        result.append(chunk)
    return result

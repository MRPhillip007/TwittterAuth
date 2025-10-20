from http.cookies import SimpleCookie
from random import randint, choices
from datetime import datetime
from decimal import Decimal
from loguru import logger
from time import sleep
from web3 import Web3
from tqdm import tqdm
import string
import sys
sys.__stdout__ = sys.stdout # error with `import inquirer` without this string in some system


logger.remove()
logger.add(sys.stderr, format="<white>{time:HH:mm:ss}</white> | <level>{message}</level>")


def sleeping(*timing):
    if type(timing[0]) == list: timing = timing[0]
    if len(timing) == 2: x = randint(timing[0], timing[1])
    else: x = timing[0]
    desc = datetime.now().strftime('%H:%M:%S')
    if x <= 0: return
    for _ in tqdm(range(x), desc=desc, bar_format='{desc} | [•] Sleeping {n_fmt}/{total_fmt}'):
        sleep(1)


def make_border(table_elements: dict):
    left_margin = 22
    space = 2
    horiz = '━'
    vert = '║'
    conn = 'o'

    if not table_elements: return "No text"

    key_len = max([len(key) for key in table_elements.keys()])
    val_len = max([len(str(value)) for value in table_elements.values()])
    text = f'{" " * left_margin}{conn}{horiz * space}'

    text += horiz * (key_len + space) + conn
    text += horiz * space
    text += horiz * (val_len + space) + conn

    text += '\n'

    for table_index, element in enumerate(table_elements):
        text += f'{" " * left_margin}{vert}{" " * space}'

        text += f'{element}{" " * (key_len - len(element) + space)}{vert}{" " * space}'
        text += f'{table_elements[element]}{" " * (val_len - len(str(table_elements[element])) + space)}{vert}'			# oj
        text += "\n" + " " * left_margin + conn + horiz * space
        text += horiz * (key_len + space) + conn
        text += horiz * (space * 2 + val_len) + conn + '\n'
    return text


def format_password(password: str):
    # ADD UPPER CASE
    if not any([password_symbol in string.ascii_uppercase for password_symbol in password]):
        first_letter = next(
            (symbol for symbol in password if symbol in string.ascii_letters),
            "i"
        )
        password += first_letter.upper()

    # add lower case
    if not any([password_symbol in string.ascii_lowercase for password_symbol in password]):
        first_letter = next(
            (symbol for symbol in password if symbol in string.ascii_letters),
            "f"
        )
        password += first_letter.lower()

    # add numb3r5
    if not any([password_symbol in string.digits for password_symbol in password]):
        password += str(len(password))[0]

    # add $ymbol$
    symbols_list = '!"#$%&\'()*+,-./:;<=>?@[]^_`{|}~'
    if not any([password_symbol in symbols_list for password_symbol in password]):
        password += symbols_list[sum(ord(c) for c in password) % len(symbols_list)]

    # add 8 characters
    if len(password) < 8:
        all_symbols = string.digits + string.ascii_letters
        password += ''.join(
            all_symbols[sum(ord(c) for c in password[:i+1]) % len(symbols_list)]
            for i in range(max(0, 8 - len(password)))
        )

    return password


def get_address(pk: str):
    return Web3().eth.account.from_key(pk).address


def parse_cookies(cookies: str, key: str):
    cookie = SimpleCookie()
    cookie.load(cookies)
    return cookie[key].value if cookie.get(key) else None


def get_response_error_reason(response: dict):
    return str(response.get("errors", [{}])[0].get("message", response)).removeprefix("Authorization: ")


def round_cut(value: float | str | Decimal, digits: int):
    return Decimal(str(int(float(value) * 10 ** digits) / 10 ** digits))


def generate_multipart_boundary(payload: dict):
    boundary = "".join(choices(string.ascii_letters + string.digits, k=16))
    boundary_str = f"------WebKitFormBoundary{boundary}"

    full_bondary_str = "".join([
        f'{boundary_str}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
        for k, v in payload.items()
    ]) + boundary_str + "--"

    return {
        "body": full_bondary_str.encode('utf-8'),
        "content_type": f"multipart/form-data; boundary=----WebKitFormBoundary{boundary}",
    }


def format_seconds(seconds: int | float):
    seconds = max(0, seconds)
    format_str = ""

    for time_type in [
        {"type": "hour", "value": int(seconds // 3600)},
        {"type": "minute", "value": int((seconds % 3600) // 60)},
        {"type": "sec", "value": int(seconds % 60)},
    ]:
        if time_type["value"] or (time_type["type"] == "sec" and not format_str):
            format_str += f"{time_type['value']} {time_type['type']}{'s' if time_type['value'] > 1 else ''} "

    return format_str.strip()

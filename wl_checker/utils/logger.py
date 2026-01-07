from typing import Literal

ColorKey = Literal['red', 'green', 'yellow', 'blue',
                   'magenta', 'cyan', 'white', 'gray', 'black']
BgKey = Literal['bgRed', 'bgGreen', 'bgYellow',
                'bgBlue', 'bgMagenta', 'bgCyan', 'bgWhite']


class CustomLogger:
    # ANSI Escape Codes
    _colors = {
        'red': '\x1b[31m',
        'green': '\x1b[32m',
        'yellow': '\x1b[33m',
        'blue': '\x1b[34m',
        'magenta': '\x1b[35m',
        'cyan': '\x1b[36m',
        'white': '\x1b[37m',
        'gray': '\x1b[90m',
        'black': '\x1b[30m',
    }

    _backgrounds = {
        'bgRed': '\x1b[41m',
        'bgGreen': '\x1b[42m',
        'bgYellow': '\x1b[43m',
        'bgBlue': '\x1b[44m',
        'bgMagenta': '\x1b[45m',
        'bgCyan': '\x1b[46m',
        'bgWhite': '\x1b[47m',
    }

    _reset = '\x1b[0m'
    _bold = '\x1b[1m'

    def _format(self, text: str, color: ColorKey = None, bg: BgKey = None, is_bold: bool = False) -> str:
        color_code = self._colors.get(color, '')
        bg_code = self._backgrounds.get(bg, '')
        bold_code = self._bold if is_bold else ''

        return f"{bold_code}{color_code}{bg_code}{text}{self._reset}"

    def info(self, *values: object):
        print(self._format('[INFO]', 'cyan', is_bold=True), *values)

    def success(self, *values: object):
        print(self._format(' SUCCESS ', 'white', 'bgGreen', is_bold=True), *values)

    def warn(self, *values: object):
        print(self._format(' WARNING ', 'black',
              'bgYellow', is_bold=True), *values)

    def error(self, *values: object):
        print(self._format(' ERROR ', 'white', 'bgRed', is_bold=True), *values)

    def custom(self, message: str, color: ColorKey, bg: BgKey = None):
        print(self._format(message, color, bg))


# Export a single instance (Singleton pattern)
logger = CustomLogger()

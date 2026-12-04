from dataclasses import dataclass


def rgb_channels(value):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError('色样需要三个 RGB 通道')
    if any(type(channel) is not int or not 0 <= channel <= 255 for channel in value):
        raise ValueError('RGB 通道须为 0–255 的整数')
    return tuple(value)


@dataclass(frozen=True)
class Swatch:
    name: str
    rgb: tuple[int, int, int]


def load_swatches(config):
    rows = config.get('swatches') if isinstance(config, dict) else None
    if not isinstance(rows, dict) or not rows:
        raise ValueError('配置需要具名色样')
    result = {}
    for name, color in rows.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError('色名不能为空')
        result[name] = Swatch(name, rgb_channels(color))
    return result


def require_swatch(swatches, name):
    if not isinstance(name, str) or name not in swatches:
        raise ValueError(f'未知色样 {name!r}')
    return swatches[name]

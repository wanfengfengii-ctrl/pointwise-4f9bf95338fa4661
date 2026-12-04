from dataclasses import dataclass

from wall.cells import CanvasCell, CellIndex, require_identifier


class WallNotFound(LookupError):
    pass


@dataclass(frozen=True)
class Canvas:
    name: str
    cells: CellIndex


def load_canvases(config):
    walls = config.get('walls') if isinstance(config, dict) else None
    if not isinstance(walls, list) or not walls:
        raise ValueError('配置需要至少一面墙')
    canvases = {}
    for row in walls:
        if not isinstance(row, dict) or not isinstance(row.get('cells'), list):
            raise ValueError('墙需要格位清单')
        name = require_identifier(row.get('id'))
        if name in canvases:
            raise ValueError('墙号重复')
        canvases[name] = Canvas(name, CellIndex(map(CanvasCell.from_config, row['cells'])))
    return canvases


def require_canvas(canvases, name):
    if not isinstance(name, str) or name not in canvases:
        raise WallNotFound('未知墙号')
    return canvases[name]

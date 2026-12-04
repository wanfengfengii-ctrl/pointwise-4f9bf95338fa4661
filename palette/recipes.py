from dataclasses import dataclass

from palette.swatches import require_swatch


class RecipeError(ValueError):
    pass


@dataclass(frozen=True)
class Recipe:
    parts: tuple[tuple[str, int], ...]
    total: int


def parse_recipe(value, swatches):
    if not isinstance(value, dict):
        raise RecipeError('配方须按色名提供份数')
    parts = {}
    for name, amount in value.items():
        try:
            require_swatch(swatches, name)
            if isinstance(amount, str) and amount.isascii() and amount.isdecimal():
                amount = int(amount)
        except ValueError as error:
            raise RecipeError(str(error)) from error
        if type(amount) is not int or amount < 0:
            raise RecipeError('份数须为非负整数')
        parts[name] = amount
    total = sum(parts.values())
    if total == 0:
        raise RecipeError('至少一项份数须大于零')
    return Recipe(tuple(sorted(parts.items())), total)

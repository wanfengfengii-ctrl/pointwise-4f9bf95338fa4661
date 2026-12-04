import itertools
from dataclasses import dataclass

from palette.mix import mix_recipe
from palette.recipes import Recipe
from palette.swatches import require_swatch


class AmountError(ValueError):
    pass


# 两份杯底之外的所有追加都要从共料里枚举；份量过大时无法穷举，按非法份量处理。
MAX_COMBINATIONS = 2_000_000


def parse_amounts(value, swatches, *, label, minimum_total=0):
    if not isinstance(value, dict):
        raise AmountError(f'{label}须按色名提供份数')
    parts = {}
    for name, amount in value.items():
        try:
            require_swatch(swatches, name)
        except ValueError as error:
            raise AmountError(str(error)) from error
        if isinstance(amount, str) and amount.isascii() and amount.isdecimal():
            amount = int(amount)
        if type(amount) is not int or amount < 0:
            raise AmountError(f'{label}份数须为非负整数')
        if amount:
            parts[name] = amount
    if sum(parts.values()) < minimum_total:
        raise AmountError(f'{label}至少需要一份颜料')
    return parts


def full_recipe(base, add):
    parts = {}
    for source in (base, add):
        for name, amount in source.items():
            parts[name] = parts.get(name, 0) + amount
    parts = {name: amount for name, amount in parts.items() if amount}
    return Recipe(tuple(sorted(parts.items())), sum(parts.values()))


def cup_color(base, add, swatches):
    return mix_recipe(full_recipe(base, add), swatches)


def fits(add, limit):
    return all(amount <= limit.get(name, 0) for name, amount in add.items())


def within(first, second, limit):
    return all(first.get(name, 0) + second.get(name, 0) <= limit.get(name, 0)
               for name in set(first) | set(second))


def _vectors(limit):
    names = sorted(name for name, amount in limit.items() if amount > 0)
    combinations = 1
    for name in names:
        combinations *= limit[name] + 1
        if combinations > MAX_COMBINATIONS:
            raise AmountError('共料份量过大，无法逐个枚举补法')
    for values in itertools.product(*(range(limit[name] + 1) for name in names)):
        yield {name: value for name, value in zip(names, values) if value}


def _order(add):
    return (sum(add.values()), tuple(sorted(add.items())))


def matching_adds(base, target, limit, swatches):
    """列出所有能从杯底调到目标成色的追加，按耗量和色名有序。"""
    target = tuple(target)
    found = []
    for add in _vectors(limit):
        if cup_color(base, add, swatches) == target:
            found.append(add)
    found.sort(key=_order)
    return tuple(found)


def _pair_key(pair):
    first, second = pair
    return (sum(first.values()) + sum(second.values()), tuple(sorted(first.items())),
            tuple(sorted(second.items())))


@dataclass(frozen=True)
class RoundPlan:
    policy: str
    issued: dict | None


def plan_round(jia, yi, stock, swatches):
    """jia/yi 为 (base, target)；返回 None 表示没有共同补法。"""
    first = matching_adds(jia[0], jia[1], stock, swatches)
    second = matching_adds(yi[0], yi[1], stock, swatches)
    feasible = [(a, b) for a in first for b in second if within(a, b, stock)]
    if not feasible:
        return None
    best = min(feasible, key=_pair_key)
    if len(feasible) == 1:
        return RoundPlan('fixed', {'jia': best[0], 'yi': best[1]})
    return RoundPlan('flexible', None)


def allowed_adds(base, target, remaining, swatches):
    return matching_adds(base, target, remaining, swatches)

def mix_recipe(recipe, swatches):
    sums = [0, 0, 0]
    for name, amount in recipe.parts:
        for channel, value in enumerate(swatches[name].rgb):
            sums[channel] += value * amount
    return tuple((2 * value + recipe.total) // (2 * recipe.total) for value in sums)

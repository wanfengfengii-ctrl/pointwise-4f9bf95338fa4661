def edge_neighbors(canvas, cell):
    offsets = ((-1, 0), (0, -1), (0, 1), (1, 0))
    for row_delta, col_delta in offsets:
        neighbor = canvas.cells.at(cell.row + row_delta, cell.col + col_delta)
        if neighbor is not None and neighbor.drawable:
            yield neighbor


def adjacent_pairs(canvas):
    for cell in canvas.cells.ordered:
        if not cell.drawable:
            continue
        for neighbor in edge_neighbors(canvas, cell):
            if (neighbor.row, neighbor.col) > (cell.row, cell.col):
                yield cell, neighbor

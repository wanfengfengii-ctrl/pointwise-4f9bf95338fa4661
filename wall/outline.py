def outline_rows(canvas):
    cells = canvas.cells.ordered
    first_row, last_row = cells[0].row, cells[-1].row
    first_col = min(cell.col for cell in cells)
    last_col = max(cell.col for cell in cells)
    return tuple(
        tuple(canvas.cells.at(row, col) for col in range(first_col, last_col + 1))
        for row in range(first_row, last_row + 1)
    )


def ordered_drawable_cells(canvas):
    return tuple(cell for cell in canvas.cells.ordered if cell.drawable)

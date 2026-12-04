from contextlib import ExitStack, closing

from desk.local_store import desk_transaction, open_desk_store
from proof.assemble import assemble_wall
from proof.coverage import review_coverage
from proof.store import insert_proof


class ProofIncomplete(ValueError):
    def __init__(self, review):
        super().__init__('墙稿待完成')
        self.review = review


def freeze_wall(canvas, paths, proof_path):
    with ExitStack() as stack:
        desks = {}
        # Both write reservations hold the read view stable through snapshot storage.
        # Ordinary desk operations hold only their own reservation.
        for desk in ('jia', 'yi'):
            db = stack.enter_context(closing(open_desk_store(paths[desk])))
            desks[desk] = stack.enter_context(desk_transaction(db, write=True))
        wall = assemble_wall(canvas, desks['jia'], desks['yi'])
        review = review_coverage(canvas, wall)
        if not review.complete:
            raise ProofIncomplete(review)
        return insert_proof(proof_path, canvas.name, [cell.as_dict() for cell in wall.cells], list(review.edges))

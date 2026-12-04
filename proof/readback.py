from proof.store import find_proof


class ProofNotFound(LookupError):
    pass


def read_proof(path, number):
    proof = find_proof(path, number)
    if proof is None:
        raise ProofNotFound('未知定稿号')
    return proof

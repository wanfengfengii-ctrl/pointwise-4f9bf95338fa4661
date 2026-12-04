import hashlib
import hmac
import json
from dataclasses import dataclass


class FormError(ValueError):
    pass


@dataclass(frozen=True)
class EditForm:
    wall: str
    cell: str
    token: str


def make_edit_form(secret, desk, session, wall, cell):
    binding = json.dumps([desk, session, wall, cell], separators=(',', ':')).encode()
    token = hmac.new(secret, binding, hashlib.sha256).hexdigest()
    return EditForm(wall, cell, token)


def require_form_target(secret, desk, session, wall, cell, token):
    expected = make_edit_form(secret, desk, session, wall, cell).token
    if not isinstance(token, str) or not token.isascii() or not hmac.compare_digest(token, expected):
        raise FormError('编辑表单与本台会话或墙格不符')


def recipe_fields(fields):
    if 'recipe' in fields:
        return fields['recipe']
    return {name[5:]: value for name, value in fields.items()
            if name.startswith('part.') and value != ''}

"""
Schemas públicos de usuário.

Utilizados para retornar informações
seguras do usuário sem expor senha.

Exemplo:
- id
- nome
- email
- data de criação
"""

from datetime import datetime
from pydantic import BaseModel


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    created_at: datetime

    class Config:
        from_attributes = True
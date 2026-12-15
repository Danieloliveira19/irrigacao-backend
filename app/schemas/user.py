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
from pydantic import BaseModel, ConfigDict


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    created_at: datetime


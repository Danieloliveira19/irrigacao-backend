"""
Dependências compartilhadas do FastAPI.

Fornece:
- Sessão do banco de dados

Utilizado por praticamente todas as rotas.
"""

from sqlalchemy.orm import DeclarativeBase
class Base(DeclarativeBase):
    pass

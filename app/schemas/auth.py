"""
Schemas de autenticação.

Utilizados para:
- Cadastro
- Login
- Resposta JWT

Controlam os dados recebidos e enviados pela API.
"""

from pydantic import BaseModel, EmailStr


class UserRegister(BaseModel):
    name: str
    email: EmailStr
    password: str


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
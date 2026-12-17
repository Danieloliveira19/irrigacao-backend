"""
Configurações centrais da aplicação.

Os valores vêm de variáveis de ambiente (ou do arquivo .env na raiz do
IrrigacaoBackend). Veja .env.example para a lista completa.
"""

import os
import warnings
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]  # pasta IrrigacaoBackend

try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except ImportError:  # python-dotenv é opcional
    pass

_DEV_SECRET = "dev-insecure-secret-change-me"


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings:
    APP_NAME: str = os.getenv("APP_NAME", "Irriva API")

    # Banco de dados. Padrão: PostgreSQL do docker-compose.yml.
    # SQLite continua aceito (ex.: sqlite:///./irrigacao.db) para testes.
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://irriva:irriva@localhost:5432/irriva",
    )
    DB_POOL_SIZE: int = int(os.getenv("DB_POOL_SIZE", "5"))
    DB_MAX_OVERFLOW: int = int(os.getenv("DB_MAX_OVERFLOW", "10"))

    SECRET_KEY: str = os.getenv("SECRET_KEY", _DEV_SECRET)
    ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
        os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", str(60 * 24))
    )

    ALLOWED_ORIGINS: list[str] = _split_csv(
        os.getenv(
            "ALLOWED_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000",
        )
    )

    # ===== Previsão do tempo (Open-Meteo) =====
    # Uso não comercial é gratuito e sem chave. Para uso comercial a
    # Open-Meteo exige plano pago: informe a chave e a URL "customer-".
    OPEN_METEO_URL: str = os.getenv(
        "OPEN_METEO_URL", "https://api.open-meteo.com/v1/forecast"
    )
    OPEN_METEO_API_KEY: str | None = os.getenv("OPEN_METEO_API_KEY") or None

    # Previsão guardada por quantas horas antes de buscar de novo
    WEATHER_CACHE_HOURS: int = int(os.getenv("WEATHER_CACHE_HOURS", "3"))

    # Probabilidade mínima de chuva (%) para a previsão suspender a irrigação
    RAIN_FORECAST_MIN_PROBABILITY: float = float(
        os.getenv("RAIN_FORECAST_MIN_PROBABILITY", "70")
    )

    # Fazenda virtual: de quantos em quantos segundos as simulações avançam
    # (0 desliga o laço; os testes usam 0)
    SIMULATOR_TICK_SECONDS: int = int(os.getenv("SIMULATOR_TICK_SECONDS", "60"))


settings = Settings()

if settings.SECRET_KEY == _DEV_SECRET:
    warnings.warn(
        "SECRET_KEY não definida: usando chave de desenvolvimento. "
        "Defina SECRET_KEY no arquivo .env antes de usar com clientes reais.",
        stacklevel=1,
    )

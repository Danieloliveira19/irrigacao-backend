"""
Previsão do tempo pela Open-Meteo (https://open-meteo.com).

- Busca a previsão diária de 7 dias para a latitude/longitude da propriedade.
- Guarda em weather_forecasts (cache) e só busca de novo depois de
  WEATHER_CACHE_HOURS horas.
- O motor de irrigação lê apenas o cache (nunca chama a internet), então
  uma falha na Open-Meteo nunca trava a irrigação.

Uso não comercial é gratuito. Para uso comercial, a Open-Meteo exige
plano pago: configure OPEN_METEO_URL e OPEN_METEO_API_KEY no .env.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.property import Property
from app.models.weather_forecast import WeatherForecast

DAILY_VARS = [
    "precipitation_sum",
    "precipitation_probability_max",
    "et0_fao_evapotranspiration",
    "temperature_2m_max",
    "temperature_2m_min",
]


class WeatherError(Exception):
    pass


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def property_tz(prop: Property) -> ZoneInfo:
    try:
        return ZoneInfo(prop.timezone or "America/Sao_Paulo")
    except Exception:  # noqa: BLE001
        return ZoneInfo("America/Sao_Paulo")


def local_today(prop: Property, at: datetime | None = None) -> date:
    """Data local da propriedade agora (ou no instante `at`)."""
    tz = property_tz(prop)
    return (_aware(at).astimezone(tz) if at else datetime.now(tz)).date()


def fetch_open_meteo(latitude: float, longitude: float, tz: str) -> list[dict]:
    """Chama a API e devolve uma lista de dias. Levanta WeatherError."""
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "daily": ",".join(DAILY_VARS),
        "timezone": tz or "America/Sao_Paulo",
        "forecast_days": 7,
    }
    if settings.OPEN_METEO_API_KEY:
        params["apikey"] = settings.OPEN_METEO_API_KEY

    try:
        response = httpx.get(settings.OPEN_METEO_URL, params=params, timeout=10)
        response.raise_for_status()
        daily = response.json()["daily"]
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise WeatherError(f"Falha ao consultar a Open-Meteo: {exc}") from exc

    days = []
    for i, day in enumerate(daily.get("time", [])):
        def val(name: str):
            values = daily.get(name) or []
            return values[i] if i < len(values) else None

        days.append(
            {
                "forecast_date": date.fromisoformat(day),
                "precipitation_mm": val("precipitation_sum"),
                "precipitation_probability": val("precipitation_probability_max"),
                "et0_mm": val("et0_fao_evapotranspiration"),
                "temp_max_c": val("temperature_2m_max"),
                "temp_min_c": val("temperature_2m_min"),
            }
        )
    return days


class WeatherService:

    def __init__(self, db: Session):
        self.db = db

    def cached_days(self, prop: Property, from_date: date | None = None):
        q = self.db.query(WeatherForecast).filter(
            WeatherForecast.property_id == prop.id
        )
        if from_date:
            q = q.filter(WeatherForecast.forecast_date >= from_date)
        return q.order_by(WeatherForecast.forecast_date).all()

    def last_fetch(self, prop: Property) -> datetime | None:
        days = self.cached_days(prop)
        if not days:
            return None
        return max(_aware(d.fetched_at) for d in days if d.fetched_at)

    def is_stale(self, prop: Property) -> bool:
        fetched = self.last_fetch(prop)
        if fetched is None:
            return True
        return _utcnow() - fetched > timedelta(hours=settings.WEATHER_CACHE_HOURS)

    def refresh(self, prop: Property) -> list[WeatherForecast]:
        if prop.latitude is None or prop.longitude is None:
            raise WeatherError("Cadastre a latitude e a longitude da propriedade")

        days = fetch_open_meteo(prop.latitude, prop.longitude, prop.timezone)
        now = _utcnow()

        for day in days:
            row = (
                self.db.query(WeatherForecast)
                .filter(
                    WeatherForecast.property_id == prop.id,
                    WeatherForecast.forecast_date == day["forecast_date"],
                )
                .first()
            )
            if row is None:
                row = WeatherForecast(property_id=prop.id, **day)
            else:
                for key, value in day.items():
                    setattr(row, key, value)
            row.fetched_at = now
            self.db.add(row)

        self.db.commit()
        return self.cached_days(prop, local_today(prop))

    def get_forecast(self, prop: Property, force: bool = False) -> dict:
        """
        Devolve a previsão (do cache ou atualizada). Se a Open-Meteo falhar,
        devolve o que houver no cache com stale=True e a mensagem de erro.
        """
        error = None
        if force or self.is_stale(prop):
            try:
                self.refresh(prop)
            except WeatherError as exc:
                error = str(exc)

        return {
            "property_id": prop.id,
            "fetched_at": self.last_fetch(prop),
            "stale": self.is_stale(prop),
            "error": error,
            "days": self.cached_days(prop, local_today(prop)),
        }

    def refresh_if_stale(self, prop: Property) -> None:
        """Atualização silenciosa (usada antes de rodar o motor)."""
        if prop.latitude is None or prop.longitude is None:
            return
        if self.is_stale(prop):
            try:
                self.refresh(prop)
            except WeatherError:
                pass

    def today(self, prop: Property, at: datetime | None = None) -> WeatherForecast | None:
        """Previsão do dia de hoje (ou do dia local do instante `at`)."""
        return self.day(prop, local_today(prop, at))

    def day(self, prop: Property, d: date) -> WeatherForecast | None:
        return (
            self.db.query(WeatherForecast)
            .filter(
                WeatherForecast.property_id == prop.id,
                WeatherForecast.forecast_date == d,
            )
            .first()
        )

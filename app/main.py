import asyncio
import math
import sys
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.config import settings
from app.db import DBPool, lifespan

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

app = FastAPI(title="QGIS Environmental Sensor Dashboard", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def sanitize_records(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extra safety net: converts any stray float('nan')/inf or literal 'NaN' string to None."""
    cleaned = []
    for row in rows:
        item = {}
        for k, v in row.items():
            if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
                item[k] = None
            elif v == "NaN":
                item[k] = None
            else:
                item[k] = v
        cleaned.append(item)
    return cleaned


@app.get("/health")
async def health_check(pool: DBPool):
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT current_database() AS db, current_user AS usr, current_schema() AS schema;"
            )
            info = await cur.fetchone()
    return {"status": "ok", "pg_service": settings.pg_service, "connection": info}


@app.get("/api/puntos")
async def list_puntos(
    pool: DBPool,
    only_with_samples: bool = Query(
        default=False,
        description="If true, only return points that have rows in muestra_agua",
    ),
):
    """Returns investigation points plus sample count so active sensors are easy to spot."""
    query = """
        SELECT
            p.id,
            NULLIF(p.punto_investigacion, 'NaN') AS punto_investigacion,
            NULLIF(p.piezometro, 'NaN') AS piezometro,
            NULLIF(p.operativo, 'NaN') AS operativo,
            NULLIF(p.prof_investigacion, 'NaN'::numeric)::float8 AS prof_investigacion,
            COUNT(m.id) AS num_muestras
        FROM punto_investigacion p
        LEFT JOIN muestra_agua m
            ON p.punto_investigacion = m.puntoinvest
        WHERE p.punto_investigacion IS NOT NULL
          AND p.punto_investigacion <> 'NaN'
        GROUP BY p.id, p.punto_investigacion, p.piezometro, p.operativo, p.prof_investigacion
        HAVING (NOT %s) OR COUNT(m.id) > 0
        ORDER BY COUNT(m.id) DESC, p.punto_investigacion ASC;
    """
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(query, (only_with_samples,))
            rows = await cur.fetchall()
    return sanitize_records(rows)


@app.get("/api/parametros")
async def list_parametros(pool: DBPool):
    """Returns water analysis parameters and NaN-safe VGNR/VGI thresholds."""
    query = """
        SELECT
            id,
            NULLIF(parametro, 'NaN') AS parametro,
            NULLIF(unidades, 'NaN') AS unidades,
            NULLIF(familia, 'NaN') AS familia,
            NULLIF(vgnr, 'NaN'::numeric)::float8 AS vgnr,
            NULLIF(vgi, 'NaN'::numeric)::float8 AS vgi
        FROM tipo_analisis_agua
        WHERE parametro IS NOT NULL AND parametro <> 'NaN'
        ORDER BY NULLIF(familia, 'NaN') NULLS LAST, parametro;
    """
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(query)
            rows = await cur.fetchall()
    return sanitize_records(rows)


@app.get("/api/series")
async def get_series(
    pool: DBPool,
    puntos: Annotated[list[str], Query(description="One or more punto_investigacion codes")],
    parametro_id: Annotated[int, Query(description="ID from tipo_analisis_agua")],
):
    """
    Fetches water level (from muestra_agua) + chemical parameter concentration.
    LEFT JOINs parameter results so nivelagua still plots on dates without that specific chemical test.
    """
    query = """
        WITH samples AS (
            SELECT
                m.codigomuestra,
                m.puntoinvest AS punto,
                NULLIF(m.fecha, 'NaN') AS fecha,
                NULLIF(m.nivelagua, 'NaN'::numeric)::float8 AS nivelagua,
                NULLIF(m.espesorfaselibre, 'NaN'::numeric)::float8 AS espesorfaselibre
            FROM muestra_agua m
            WHERE m.puntoinvest = ANY(%s)
              AND m.fecha IS NOT NULL
              AND m.fecha <> 'NaN'
        )
        SELECT
            s.punto,
            s.fecha,
            s.nivelagua,
            s.espesorfaselibre,
            COALESCE(
                NULLIF(r.resultado_2, 'NaN'::numeric),
                NULLIF(r.resultado1, 'NaN'::numeric)
            )::float8 AS valor,
            NULLIF(r.resultado, 'NaN') AS valor_texto,
            NULLIF(t.parametro, 'NaN') AS nombre_parametro,
            NULLIF(t.unidades, 'NaN') AS unidades,
            NULLIF(t.familia, 'NaN') AS familia,
            NULLIF(t.vgnr, 'NaN'::numeric)::float8 AS vgnr,
            NULLIF(t.vgi, 'NaN'::numeric)::float8 AS vgi,
            NULLIF(t.solubilidad, 'NaN'::numeric)::float8 AS solubilidad
        FROM samples s
        CROSS JOIN tipo_analisis_agua t
        LEFT JOIN result_param_agua r
            ON s.codigomuestra = r.codigomuest
           AND r.parametro = t.id
        WHERE t.id = %s
          AND (
              s.nivelagua IS NOT NULL
              OR r.id IS NOT NULL
          )
        ORDER BY s.fecha ASC;
    """
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(query, (puntos, parametro_id))
            rows = await cur.fetchall()
    return sanitize_records(rows)


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard_view(request: Request):
    return templates.TemplateResponse(request=request, name="dashboard.html")
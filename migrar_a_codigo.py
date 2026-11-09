"""
Pasa el portal de la llave por descripcion a la llave por codigo.

    python migrar_a_codigo.py --ver     muestra que haria, sin tocar nada
    python migrar_a_codigo.py           migra las dos bases

Por que:

    dim_productos guarda el mismo pr_codigo una vez por empresa, y las copias
    no siempre tienen la descripcion escrita igual: un espacio de mas, un
    punto al final, ARCTIC contra ARTIC, WOLF contra WOLF*. Como la llave de
    por_ordenes_portal era (proveedor, id_importacion, descripcion), cada
    variante entraba como una orden aparte y el proveedor veia la misma moto
    dos veces en la misma importacion.

Que hace, en este orden y dentro de una sola transaccion por base:

    1. Agrega la columna codigo (en ordenes y en bitacora).
    2. La llena cruzando contra el DWH: (proveedor, importacion, descripcion)
       -> codigo. El mapa sale SIEMPRE del DWH local, porque Neon no tiene
       dim_productos ni tmp_imp_*: alla solo viven las tablas por_.
    3. Fusiona las lineas que resultan ser la misma. De cada grupo sobrevive
       una sola fila, y los campos del proveedor se toman de la version mas
       reciente que los tenga; asi no se pierde nada aunque las dos filas
       esten respondidas distinto.
    4. Deja la descripcion canonica: la del maestro de la empresa que hizo la
       importacion.
    5. Cambia la llave primaria a (proveedor, id_importacion, codigo).

Las dos bases quedan con el mismo contenido, que es lo que la fase 'traer' de
sincronizar_neon.py da por sentado.
"""
import os
import sys

import psycopg2
from psycopg2.extras import execute_values

from db import get_connection

ORDENES = "dsa.por_ordenes_portal"
BITACORA = "dsa.por_bitacora_portal"

# Lo que llena el proveedor. Al fusionar, de cada campo se toma el valor de la
# fila mas reciente que lo tenga.
CAMPOS_PROVEEDOR = (
    "cantidad",
    "pago_recibido",
    "fecha_pago",
    "fecha_listo",
    "estado_orden",
    "observaciones",
    "actualizado_por",
)

# El mapa descripcion -> codigo, con la descripcion canonica al lado.
#
# distinct on deja una fila por (proveedor, importacion, descripcion vieja).
# El order by elige que codigo y que descripcion nueva ganan: primero los del
# maestro de la empresa que hizo la importacion. El nombre no coincide entre
# las dos tablas, la importacion dice 'ASSEMBLY MOTOS' y el maestro dice
# 'ASSEMBLY', de ahi el case.
SQL_MAPA = r"""
with pares as (
  select a.proveedor,
         a.id_importacion,
         trim(c.pr_descripcion) as descripcion_vieja,
         a.codigo,
         regexp_replace(trim(c.pr_descripcion), '\s+', ' ', 'g') as descripcion,
         coalesce(c.pr_empresa = case when a.empresa = 'ASSEMBLY MOTOS'
                                      then 'ASSEMBLY' else a.empresa end,
                  false) as es_de_la_empresa
    from dsa.tmp_imp_productos a
    join dim_productos c on c.pr_codigo = a.codigo
   -- Solo las importaciones que el portal tiene cargadas. Sin esto el mapa
   -- trae mil y pico de filas que no le sirven a nadie y viajan a Neon.
   where exists (select 1 from dsa.por_ordenes_portal o
                  where o.proveedor = a.proveedor
                    and o.id_importacion = a.id_importacion)
),
canonica as (
  select distinct on (proveedor, id_importacion, codigo)
         proveedor, id_importacion, codigo, descripcion
    from pares
   order by proveedor, id_importacion, codigo, es_de_la_empresa desc, descripcion
)
select distinct on (p.proveedor, p.id_importacion, p.descripcion_vieja)
       p.proveedor, p.id_importacion, p.descripcion_vieja, p.codigo, k.descripcion
  from pares p
  join canonica k
    on k.proveedor = p.proveedor
   and k.id_importacion = p.id_importacion
   and k.codigo = p.codigo
 order by p.proveedor, p.id_importacion, p.descripcion_vieja,
          p.es_de_la_empresa desc, p.codigo
"""


def conexion_neon():
    url = os.environ.get("NEON_URL")
    if not url:
        sys.exit("Falta NEON_URL en el .env.")
    return psycopg2.connect(url)


def leer_mapa(local) -> list:
    with local.cursor() as cur:
        cur.execute(SQL_MAPA)
        return cur.fetchall()


def revisar(conn, mapa, etiqueta) -> None:
    """Cuenta, sin escribir, cuantas filas se mapean y cuantas se fusionan."""
    with conn.cursor() as cur:
        cur.execute(f"select count(*) from {ORDENES}")
        total = cur.fetchone()[0]

        cur.execute("create temp table mapa_tmp (proveedor text, id_importacion text, "
                    "descripcion_vieja text, codigo text, descripcion text) on commit drop")
        execute_values(cur, "insert into mapa_tmp values %s", mapa, page_size=2000)
        cur.execute(
            f"""select count(*) from {ORDENES} o
                 where not exists (select 1 from mapa_tmp m
                                    where m.proveedor = o.proveedor
                                      and m.id_importacion = o.id_importacion
                                      and m.descripcion_vieja = o.descripcion)"""
        )
        sin_mapa = cur.fetchone()[0]
        cur.execute(
            f"""select count(*) - count(distinct (o.proveedor, o.id_importacion, m.codigo))
                  from {ORDENES} o
                  join mapa_tmp m
                    on m.proveedor = o.proveedor
                   and m.id_importacion = o.id_importacion
                   and m.descripcion_vieja = o.descripcion"""
        )
        fusionadas = cur.fetchone()[0]
    conn.rollback()
    print(f"  {etiqueta}: {total} fila(s), {sin_mapa} sin codigo, "
          f"{fusionadas} se fusionan -> quedarian {total - sin_mapa - fusionadas}")


def migrar(conn, mapa, etiqueta) -> None:
    with conn.cursor() as cur:
        # 1. La columna, en las dos tablas.
        cur.execute(f"alter table {ORDENES} add column if not exists codigo text")
        cur.execute(f"alter table {BITACORA} add column if not exists codigo text")

        # 2. El mapa viaja a una tabla temporal para poder cruzarlo con un
        #    update normal; en Neon no existe dim_productos.
        cur.execute("create temp table mapa_tmp (proveedor text, id_importacion text, "
                    "descripcion_vieja text, codigo text, descripcion text) on commit drop")
        execute_values(cur, "insert into mapa_tmp values %s", mapa, page_size=2000)
        cur.execute("create index on mapa_tmp (proveedor, id_importacion, descripcion_vieja)")

        cur.execute(
            f"""update {ORDENES} o
                   set codigo = m.codigo
                  from mapa_tmp m
                 where m.proveedor = o.proveedor
                   and m.id_importacion = o.id_importacion
                   and m.descripcion_vieja = o.descripcion
                   and o.codigo is distinct from m.codigo"""
        )
        con_codigo = cur.rowcount

        cur.execute(f"select count(*) from {ORDENES} where codigo is null")
        huerfanas = cur.fetchone()[0]
        if huerfanas:
            raise RuntimeError(
                f"{etiqueta}: {huerfanas} fila(s) sin codigo. El DWH no las reconoce; "
                "hay que revisarlas a mano antes de migrar."
            )

        # 3. Fusionar. De cada grupo sobrevive la fila con la respuesta mas
        #    reciente (y si ninguna tiene, cualquiera, pero siempre la misma).
        asignaciones = ",\n                     ".join(
            f"{c} = coalesce(o.{c}, g.{c})" for c in CAMPOS_PROVEEDOR
        )
        primeros = ",\n                      ".join(
            f"(array_agg(o2.{c} order by o2.actualizado_en desc nulls last) "
            f"filter (where o2.{c} is not null))[1] as {c}"
            for c in CAMPOS_PROVEEDOR
        )
        cur.execute(
            f"""with grupos as (
                  select o2.proveedor, o2.id_importacion, o2.codigo,
                         {primeros},
                      max(o2.actualizado_en) as actualizado_en
                    from {ORDENES} o2
                   group by 1,2,3
                  having count(*) > 1
                )
                update {ORDENES} o
                   set {asignaciones},
                     actualizado_en = coalesce(o.actualizado_en, g.actualizado_en)
                  from grupos g
                 where g.proveedor = o.proveedor
                   and g.id_importacion = o.id_importacion
                   and g.codigo = o.codigo"""
        )

        # Sobrevive una sola por grupo: la de la respuesta mas reciente.
        cur.execute(
            f"""delete from {ORDENES} o
                 where exists (
                   select 1 from {ORDENES} o2
                    where o2.proveedor = o.proveedor
                      and o2.id_importacion = o.id_importacion
                      and o2.codigo = o.codigo
                      and (o2.actualizado_en, o2.descripcion)
                          is distinct from (o.actualizado_en, o.descripcion)
                      and (coalesce(o2.actualizado_en, '-infinity'::timestamptz),
                           o2.descripcion)
                        > (coalesce(o.actualizado_en, '-infinity'::timestamptz),
                           o.descripcion))"""
        )
        borradas = cur.rowcount

        # 4. La descripcion canonica, para que las dos bases digan lo mismo.
        cur.execute(
            f"""update {ORDENES} o
                   set descripcion = m.descripcion
                  from (select distinct proveedor, id_importacion, codigo, descripcion
                          from mapa_tmp) m
                 where m.proveedor = o.proveedor
                   and m.id_importacion = o.id_importacion
                   and m.codigo = o.codigo
                   and o.descripcion is distinct from m.descripcion"""
        )
        renombradas = cur.rowcount

        # La bitacora es historia: no se fusiona ni se reescribe, solo se le
        # pone el codigo a las lineas que se puedan reconocer.
        cur.execute(
            f"""update {BITACORA} b
                   set codigo = m.codigo
                  from mapa_tmp m
                 where m.proveedor = b.proveedor
                   and m.id_importacion = b.id_importacion
                   and m.descripcion_vieja = b.descripcion
                   and b.codigo is null"""
        )
        bitacora = cur.rowcount

        # 5. La llave nueva.
        cur.execute(
            f"""select conname from pg_constraint
                 where conrelid = '{ORDENES}'::regclass
                   and contype = 'p'
                   and pg_get_constraintdef(oid) like '%descripcion%'"""
        )
        vieja = cur.fetchone()
        if vieja:
            cur.execute(f"alter table {ORDENES} drop constraint {vieja[0]}")
            cur.execute(f"alter table {ORDENES} alter column codigo set not null")
            cur.execute(
                f"alter table {ORDENES} add primary key (proveedor, id_importacion, codigo)"
            )
            llave = "cambiada"
        else:
            llave = "ya estaba"

        cur.execute(f"select count(*) from {ORDENES}")
        quedan = cur.fetchone()[0]

    conn.commit()
    print(f"  {etiqueta}: {con_codigo} con codigo, {borradas} fusionada(s), "
          f"{renombradas} descripcion(es) corregida(s)")
    print(f"          {bitacora} linea(s) de bitacora con codigo, llave {llave}, "
          f"{quedan} orden(es) en total")


def main() -> int:
    solo_ver = "--ver" in sys.argv

    local = get_connection()
    try:
        mapa = leer_mapa(local)
        print(f"mapa del DWH: {len(mapa)} combinacion(es) descripcion -> codigo\n")

        neon = conexion_neon()
        try:
            if solo_ver:
                revisar(neon, mapa, "Neon")
                revisar(local, mapa, "DWH ")
                print("\nNada se escribio. Corre sin --ver para migrar.")
                return 0

            migrar(neon, mapa, "Neon")
            migrar(local, mapa, "DWH ")
        finally:
            neon.close()
    finally:
        local.close()

    print("\nListo. Las dos bases quedaron con la llave (proveedor, importacion, codigo).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

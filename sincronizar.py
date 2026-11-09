"""
Sincroniza las tablas del portal de proveedores con el DWH.

    python sincronizar.py            sincroniza
    python sincronizar.py --crear    crea las tablas primero (solo la 1a vez)

USUARIOS (dsa.por_usuarios_portal)
    Si el proveedor ya existe, no hace nada.
    Si no existe, lo agrega con su propio nombre como clave inicial.

ORDENES (dsa.por_ordenes_portal)
    La linea se identifica por (proveedor, id_importacion, codigo). Nunca por
    la descripcion: el mismo codigo esta en dim_productos una vez por empresa
    y las copias no siempre lo escriben igual, asi que usarla de llave
    duplicaba lineas.

    El select trae solo las ordenes En Produccion. Sobre eso, tres reglas:

    No esta en por_            -> la inserta, con estado_importacion.
    Esta y viene en el select   -> actualiza numero_proforma y descripcion.
    Esta y NO viene en el select -> no se toca. Se queda como estaba.

    estado_importacion se escribe una sola vez, en el insert. Despues de eso
    ningun update lo vuelve a tocar.

    Nunca se borra una fila.
    Lo que respondio el proveedor (cantidad, fechas, estado_orden,
    observaciones) no se toca nunca.

Las dos van en una sola transaccion: o entran ambas o no entra ninguna.
"""
import hashlib
import os
import secrets
import sys
from datetime import datetime

from db import get_connection

# Mismos parametros que crypto.scryptSync de Node, para que el hash que
# genera este script lo pueda verificar la app. Formato: scrypt$sal$derivada
SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_LEN = 64


def hash_clave(clave: str) -> str:
    sal = secrets.token_hex(16)
    derivada = hashlib.scrypt(
        clave.encode("utf-8"),
        salt=sal.encode("utf-8"),
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_LEN,
        maxmem=64 * 1024 * 1024,
    )
    return f"scrypt${sal}${derivada.hex()}"


# SELECT 1 — quienes son los usuarios del portal
SQL_PROVEEDORES = """
select a.proveedor
from dsa.tmp_imp_productos a, dsa.tmp_imp_importaciones b, dim_productos c
where a.id_importacion = b.id_importacion
  and b.estado = 'En Produccion'
  and a.codigo = c.pr_codigo
group by a.proveedor
order by a.proveedor
"""

# SELECT 2 — las ordenes en produccion de todos los proveedores.
#
# La linea se identifica por CODIGO, no por descripcion. dim_productos guarda
# el mismo pr_codigo una vez por empresa y las copias no siempre tienen la
# descripcion escrita igual: un espacio de mas, un punto al final, ARCTIC
# contra ARTIC, WOLF contra WOLF*. Con la descripcion como llave cada variante
# entraba como una orden aparte y el proveedor veia la misma moto dos veces.
#
# distinct on deja una sola fila por (proveedor, importacion, codigo). Cual de
# las descripciones gana lo decide el order by: primero la del maestro de la
# empresa que hizo la importacion, y si ahi no esta el codigo, la primera en
# orden alfabetico. Nunca al azar.
#
# El nombre de la empresa no coincide entre las dos tablas: la importacion
# dice 'ASSEMBLY MOTOS' y el maestro dice 'ASSEMBLY'. De ahi el case.
EMPRESA_IMPORTACION = (
    "case when a.empresa = 'ASSEMBLY MOTOS' then 'ASSEMBLY' else a.empresa end"
)

# Colapsa los espacios de adentro ademas de los de las puntas.
DESCRIPCION = r"regexp_replace(trim(c.pr_descripcion), '\s+', ' ', 'g')"

SQL_ORDENES = f"""
select distinct on (a.proveedor, a.id_importacion, a.codigo)
       b.numero_proforma,
       a.id_importacion,
       a.codigo,
       {DESCRIPCION} as descripcion,
       a.proveedor
from dsa.tmp_imp_productos a
join dsa.tmp_imp_importaciones b on a.id_importacion = b.id_importacion
join dim_productos c on c.pr_codigo = a.codigo
where b.estado = 'En Produccion'
order by a.proveedor, a.id_importacion, a.codigo,
         coalesce(c.pr_empresa = {EMPRESA_IMPORTACION}, false) desc,
         {DESCRIPCION}
"""

# El unico estado que escribe la sincronizacion. Va en ingles, como todo lo
# que puede llegar a ver el proveedor. El SELECT 2 trae solo las ordenes en
# produccion; la que deja de venir en el select se queda tal cual estaba, el
# portal ya no la marca de ninguna manera.
ESTADO_PRODUCCION = "IN PRODUCTION"

SQL_CREAR = os.path.join(os.path.dirname(__file__), "portal", "sql", "init.sql")


def sincronizar_usuarios(cur) -> tuple:
    cur.execute(SQL_PROVEEDORES)
    proveedores = [f[0] for f in cur.fetchall()]

    nuevos = []
    for proveedor in proveedores:
        cur.execute(
            """insert into dsa.por_usuarios_portal (proveedor, clave_hash, debe_cambiar)
               values (%s, %s, true)
               on conflict (proveedor) do nothing""",
            (proveedor, hash_clave(proveedor)),
        )
        if cur.rowcount > 0:
            nuevos.append(proveedor)

    return len(proveedores), nuevos


def sincronizar_ordenes(cur) -> tuple:
    """Solo inserta las lineas nuevas. Una linea que ya existe no se toca
    aqui: sus campos del DWH los actualiza actualizar_estados()."""
    cur.execute(
        f"""insert into dsa.por_ordenes_portal
              (proveedor, id_importacion, codigo, descripcion, numero_proforma,
               estado_importacion)
            select o.proveedor, o.id_importacion, o.codigo, o.descripcion,
                   o.numero_proforma, %s
            from ({SQL_ORDENES}) o
            on conflict (proveedor, id_importacion, codigo) do nothing""",
        (ESTADO_PRODUCCION,),
    )
    nuevas = cur.rowcount
    cur.execute("select count(*) from dsa.por_ordenes_portal")
    return nuevas, cur.fetchone()[0]


def actualizar_estados(cur) -> int:
    """Las lineas que ya estaban guardadas y vuelven a venir en el select:
    se les refresca la proforma y la descripcion, y NADA mas.

    La descripcion se refresca porque ya no es parte de la llave: es texto que
    se le muestra al proveedor, asi que si en el maestro la corrigen, el
    portal tiene que mostrar la version corregida.

    estado_importacion no se toca aqui a proposito. Se escribe una sola vez,
    en el insert, y de ahi en adelante se queda como quedo.

    La linea que ya NO viene en el select tampoco se toca. Y lo que respondio
    el proveedor no se toca nunca, en ningun caso.
    """
    cur.execute(
        f"""update dsa.por_ordenes_portal t
              set numero_proforma = o.numero_proforma,
                  descripcion = o.descripcion
             from ({SQL_ORDENES}) o
            where o.proveedor = t.proveedor
              and o.id_importacion = t.id_importacion
              and o.codigo = t.codigo
              and (t.numero_proforma is distinct from o.numero_proforma
                   or t.descripcion is distinct from o.descripcion)"""
    )
    return cur.rowcount


def main() -> int:
    marca = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{marca}] sincronizando con {os.environ.get('DB_HOST')}/{os.environ.get('DB_NAME')}")

    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                if "--crear" in sys.argv:
                    with open(SQL_CREAR, encoding="utf-8") as f:
                        cur.execute(f.read())
                    print("  tablas creadas o ya existentes")

                total_prov, nuevos = sincronizar_usuarios(cur)
                nuevas, total_ord = sincronizar_ordenes(cur)
                actualizadas = actualizar_estados(cur)

        print(f"  usuarios : {len(nuevos)} nuevo(s) de {total_prov} proveedor(es)")
        for p in nuevos:
            print(f"             + {p}")
        print(f"  ordenes  : {nuevas} nueva(s), {total_ord} en total")
        print(f"  proforma : {actualizadas} con proforma nueva")
        print("  listo")
        return 0
    except Exception as error:
        print(f"  ERROR: {error}")
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())

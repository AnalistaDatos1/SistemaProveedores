"""
Sincroniza las tablas del portal de proveedores con el DWH.

    python sincronizar.py            sincroniza
    python sincronizar.py --crear    crea las tablas primero (solo la 1a vez)

USUARIOS (dsa.por_usuarios_portal)
    Si el proveedor ya existe, no hace nada.
    Si no existe, lo agrega con su propio nombre como clave inicial.

ORDENES (dsa.por_ordenes_portal)
    Si la orden no existe, la inserta.
    Si ya existe, actualiza SOLO numero_proforma, que es el unico campo del
    select que no es parte de la llave. Lo que respondio el proveedor
    (cantidad, fechas, estado, observaciones) no se toca nunca.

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
# trim() sobre pr_descripcion es indispensable: dim_productos guarda el mismo
# pr_codigo una vez por empresa y algunas descripciones traen un espacio al
# final, asi que sin trim el group by duplica lineas.
SQL_ORDENES = """
select b.numero_proforma, a.id_importacion, trim(c.pr_descripcion) as descripcion, a.proveedor
from dsa.tmp_imp_productos a, dsa.tmp_imp_importaciones b, dim_productos c
where a.id_importacion = b.id_importacion
  and b.estado = 'En Produccion'
  and a.codigo = c.pr_codigo
group by trim(c.pr_descripcion), a.id_importacion, a.proveedor, b.numero_proforma
"""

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
    cur.execute(
        f"""insert into dsa.por_ordenes_portal
              (proveedor, id_importacion, descripcion, numero_proforma)
            select o.proveedor, o.id_importacion, o.descripcion, o.numero_proforma
            from ({SQL_ORDENES}) o
            on conflict (proveedor, id_importacion, descripcion) do update set
              numero_proforma = excluded.numero_proforma
            where dsa.por_ordenes_portal.numero_proforma
                  is distinct from excluded.numero_proforma"""
    )
    tocadas = cur.rowcount
    cur.execute("select count(*) from dsa.por_ordenes_portal")
    return tocadas, cur.fetchone()[0]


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
                tocadas, total_ord = sincronizar_ordenes(cur)

        print(f"  usuarios : {len(nuevos)} nuevo(s) de {total_prov} proveedor(es)")
        for p in nuevos:
            print(f"             + {p}")
        print(f"  ordenes  : {tocadas} insertada(s) o actualizada(s), {total_ord} en total")
        print("  listo")
        return 0
    except Exception as error:
        print(f"  ERROR: {error}")
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())

"""
Devuelve a un proveedor su clave inicial, cuando se le olvido la que puso.

    python resetear_clave.py SONLINK          deja la clave = su propio nombre
    python resetear_clave.py SONLINK --ver    muestra como esta y no cambia nada
    python resetear_clave.py --listar         quien ya cambio su clave y quien no

El portal no tiene pantalla de recuperacion a proposito: no hay forma de
verificar por correo quien es el que pide el reseteo. Asi que el pedido llega
por mail a importaciones@ y se resuelve con este script.

Escribe en las DOS bases a la vez: Neon (que es contra la que corre el portal
publicado) y el DWH local. El mismo hash en las dos, para que la fase 'traer'
de la rutina no vea una diferencia que no existe.

Despues de correrlo, el proveedor entra con su propio nombre como clave y el
portal le vuelve a exigir que ponga una nueva, igual que la primera vez.

Tambien borra la fecha de ultimo ingreso, asi que queda como si nunca hubiera
entrado: el panel lo vuelve a contar entre los que no han ingresado.
"""
import os
import sys

import psycopg2

from db import get_connection
from sincronizar import hash_clave

NOMBRE = "dsa.por_usuarios_portal"


def conexion_neon():
    url = os.environ.get("NEON_URL")
    if not url:
        sys.exit("Falta NEON_URL en el .env.")
    return psycopg2.connect(url)


def normalizar(texto: str) -> str:
    """Los nombres del DWH traen dobles espacios y mayusculas inconsistentes."""
    return " ".join(str(texto or "").split()).upper()


def buscar(cur, pedido: str):
    """Devuelve el nombre canonico, para no depender de como lo escribieron."""
    cur.execute(f"select proveedor from {NOMBRE}")
    for (proveedor,) in cur.fetchall():
        if normalizar(proveedor) == normalizar(pedido):
            return proveedor
    return None


def listar() -> int:
    with conexion_neon() as neon, neon.cursor() as cur:
        cur.execute(
            f"""select proveedor, debe_cambiar, clave_cambiada_en, ultimo_ingreso
                  from {NOMBRE} order by proveedor"""
        )
        filas = cur.fetchall()

    pendientes = [f for f in filas if f[1]]
    print(f"{len(filas)} proveedor(es) en Neon\n")
    print(f"  Ya pusieron su propia clave ({len(filas) - len(pendientes)}):")
    for p, _, cambiada, _ in filas:
        if cambiada:
            print(f"    {p:<24} {cambiada:%Y-%m-%d %H:%M}")
    print(f"\n  Siguen con la clave inicial ({len(pendientes)}):")
    for p, _, _, ingreso in pendientes:
        marca = f"{ingreso:%Y-%m-%d}" if ingreso else "nunca entro"
        print(f"    {p:<24} {marca}")
    return 0


def ver(proveedor: str) -> int:
    with conexion_neon() as neon, neon.cursor() as cur:
        canonico = buscar(cur, proveedor)
        if not canonico:
            print(f"No existe ningun proveedor llamado '{proveedor}'.")
            return 1
        cur.execute(
            f"""select debe_cambiar, activo, ultimo_ingreso, clave_cambiada_en
                  from {NOMBRE} where proveedor = %s""",
            (canonico,),
        )
        debe, activo, ingreso, cambiada = cur.fetchone()

    print(f"{canonico}")
    print(f"  activo          : {activo}")
    print(f"  clave inicial   : {'si' if debe else 'no, ya puso la suya'}")
    print(f"  clave cambiada  : {cambiada or '-'}")
    print(f"  ultimo ingreso  : {ingreso or 'nunca'}")
    return 0


def resetear(proveedor: str) -> int:
    neon = conexion_neon()
    with neon, neon.cursor() as cur:
        canonico = buscar(cur, proveedor)
    if not canonico:
        neon.close()
        print(f"No existe ningun proveedor llamado '{proveedor}'.")
        return 1

    # Un solo hash para las dos bases. Si cada una generara el suyo, la fase
    # 'traer' veria una diferencia y bajaria una sobre la otra sin motivo.
    nuevo = hash_clave(canonico)
    # ultimo_ingreso tambien vuelve a null: el reseteo deja al proveedor como
    # si nunca hubiera entrado, asi que el panel lo cuenta otra vez entre los
    # que no han ingresado y el seguimiento parte de cero.
    sql = f"""update {NOMBRE}
                 set clave_hash = %s,
                     debe_cambiar = true,
                     clave_cambiada_en = null,
                     ultimo_ingreso = null
               where proveedor = %s"""

    local = get_connection()
    try:
        for etiqueta, conn in (("Neon", neon), ("DWH ", local)):
            with conn, conn.cursor() as cur:
                cur.execute(sql, (nuevo, canonico))
                if cur.rowcount != 1:
                    raise RuntimeError(f"{etiqueta}: se tocaron {cur.rowcount} filas")
                print(f"  {etiqueta}: clave reseteada")
    finally:
        neon.close()
        local.close()

    print()
    print(f"{canonico} vuelve a entrar con su propio nombre como clave.")
    print("El portal le va a pedir una nueva apenas entre.")
    print("Queda como si nunca hubiera ingresado: sin fecha de ultimo ingreso.")
    return 0


def main() -> int:
    argumentos = [a for a in sys.argv[1:] if not a.startswith("--")]
    banderas = [a for a in sys.argv[1:] if a.startswith("--")]

    if "--listar" in banderas:
        return listar()
    if not argumentos:
        print(__doc__.strip())
        return 1
    proveedor = " ".join(argumentos)
    return ver(proveedor) if "--ver" in banderas else resetear(proveedor)


if __name__ == "__main__":
    sys.exit(main())

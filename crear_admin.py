"""
Crea (o actualiza) el usuario administrador del portal.

    python crear_admin.py                   crea 'admin' con la clave 'david'
    python crear_admin.py NOMBRE CLAVE      crea otro, o le cambia la clave
    python crear_admin.py --ver             muestra los admins que existen

Que es un admin:

  - Entra por la misma pantalla de login que los proveedores, pero cae en
    /panel en vez de /ordenes.
  - Ve el resumen de TODOS los proveedores y puede abrir el detalle de
    cualquiera, en modo lectura. No edita ordenes ni escribe en la bitacora.
  - No pasa por la pantalla de cambio de clave obligatorio: entra con la que
    se le pone aqui y se queda con esa (debe_cambiar = false).

Escribe en las DOS bases a la vez: Neon (contra la que corre el portal
publicado) y el DWH local, con el mismo hash, para que la fase 'traer' de
sincronizar_neon.py no vea una diferencia que no existe.

La sincronizacion no lo toca: inserta usuarios con 'on conflict do nothing' y
nunca escribe la columna rol.
"""
import os
import sys

import psycopg2

from db import get_connection
from sincronizar import hash_clave

NOMBRE = "dsa.por_usuarios_portal"

USUARIO_POR_DEFECTO = "admin"
CLAVE_POR_DEFECTO = "david"

# Por si la tabla es anterior a la columna rol. Es el mismo bloque que esta en
# portal/sql/init.sql; corre dos veces sin hacer dano.
SQL_COLUMNA = f"""
alter table {NOMBRE} add column if not exists rol text not null default 'proveedor';
do $$
begin
  alter table {NOMBRE}
    add constraint por_usuarios_rol_chk check (rol in ('proveedor', 'admin'));
exception
  when duplicate_object then null;
end $$;
"""

SQL_GUARDAR = f"""
insert into {NOMBRE} (proveedor, clave_hash, debe_cambiar, activo, rol)
values (%s, %s, false, true, 'admin')
on conflict (proveedor) do update
   set clave_hash = excluded.clave_hash,
       debe_cambiar = false,
       activo = true,
       rol = 'admin',
       clave_cambiada_en = now()
"""


def conexion_neon():
    url = os.environ.get("NEON_URL")
    if not url:
        sys.exit("Falta NEON_URL en el .env.")
    return psycopg2.connect(url)


def ver() -> int:
    neon = conexion_neon()
    try:
        with neon, neon.cursor() as cur:
            cur.execute(SQL_COLUMNA)
            cur.execute(
                f"""select proveedor, activo, ultimo_ingreso
                      from {NOMBRE} where rol = 'admin' order by proveedor"""
            )
            filas = cur.fetchall()
    finally:
        neon.close()

    if not filas:
        print("No hay ningun usuario admin. Corre: python crear_admin.py")
        return 1

    print(f"{len(filas)} usuario(s) admin en Neon\n")
    for usuario, activo, ingreso in filas:
        marca = f"{ingreso:%Y-%m-%d %H:%M}" if ingreso else "nunca entro"
        estado = "activo" if activo else "DESACTIVADO"
        print(f"  {usuario:<24} {estado:<12} {marca}")
    return 0


def crear(usuario: str, clave: str) -> int:
    # Un solo hash para las dos bases: si cada una generara el suyo, la fase
    # 'traer' veria una diferencia y bajaria una sobre la otra sin motivo.
    nuevo = hash_clave(clave)

    neon = conexion_neon()
    local = get_connection()
    try:
        for etiqueta, conn in (("Neon", neon), ("DWH ", local)):
            with conn, conn.cursor() as cur:
                cur.execute(SQL_COLUMNA)
                cur.execute(SQL_GUARDAR, (usuario, nuevo))
                print(f"  {etiqueta}: usuario '{usuario}' listo como admin")
    finally:
        neon.close()
        local.close()

    print()
    print(f"Entra en el portal con el nombre '{usuario}' y la clave que pusiste.")
    print("Cae directo en /panel y no le pide cambiar la clave.")
    return 0


def main() -> int:
    argumentos = [a for a in sys.argv[1:] if not a.startswith("--")]
    banderas = [a for a in sys.argv[1:] if a.startswith("--")]

    if "--ver" in banderas:
        return ver()
    if len(argumentos) >= 2:
        return crear(argumentos[0], " ".join(argumentos[1:]))
    if len(argumentos) == 1:
        print("Falta la clave: python crear_admin.py NOMBRE CLAVE")
        return 1
    return crear(USUARIO_POR_DEFECTO, CLAVE_POR_DEFECTO)


if __name__ == "__main__":
    sys.exit(main())

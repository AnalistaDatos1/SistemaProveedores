"""
Migra una tabla de la BD local (DWH) a Neon.

Uso:
    python migrar_a_neon.py --listar
    python migrar_a_neon.py --tabla public.proveedores
    python migrar_a_neon.py --tabla public.proveedores --recrear

Requiere en .env la variable NEON_URL con la cadena de conexion de Neon.
"""
import argparse
import os
import sys
import tempfile

import psycopg2
from psycopg2 import sql
from dotenv import load_dotenv

load_dotenv()


def conexion_local():
    return psycopg2.connect(
        host=os.environ["DB_HOST"],
        port=os.environ["DB_PORT"],
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
    )


def conexion_neon():
    url = os.environ.get("NEON_URL")
    if not url:
        sys.exit("Falta NEON_URL en el .env (cadena de conexion de Neon).")
    return psycopg2.connect(url)


def partir_nombre(tabla):
    if "." in tabla:
        esquema, nombre = tabla.split(".", 1)
    else:
        esquema, nombre = "public", tabla
    return esquema, nombre


def listar_tablas(conn):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT n.nspname, c.relname, c.reltuples::bigint
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE c.relkind = 'r'
              AND n.nspname NOT IN ('pg_catalog', 'information_schema')
            ORDER BY c.reltuples DESC, n.nspname, c.relname
        """)
        filas = cur.fetchall()

    print(f"{'ESQUEMA.TABLA':<55} FILAS (aprox)")
    print("-" * 75)
    for esquema, nombre, filas_aprox in filas:
        print(f"{esquema + '.' + nombre:<55} {max(filas_aprox, 0):>12,}")
    print(f"\n{len(filas)} tablas encontradas.")


def generar_ddl(conn, esquema, nombre):
    """Reconstruye el CREATE TABLE leyendo el catalogo de Postgres."""
    ident = sql.Identifier(esquema, nombre).as_string(conn)

    with conn.cursor() as cur:
        cur.execute("""
            SELECT a.attname,
                   format_type(a.atttypid, a.atttypmod),
                   a.attnotnull,
                   pg_get_expr(d.adbin, d.adrelid)
            FROM pg_attribute a
            LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
            WHERE a.attrelid = %s::regclass
              AND a.attnum > 0
              AND NOT a.attisdropped
            ORDER BY a.attnum
        """, (ident,))
        columnas = cur.fetchall()

        if not columnas:
            sys.exit(f"La tabla {esquema}.{nombre} no existe o no tiene columnas.")

        # Llaves primarias, unicas y CHECK
        cur.execute("""
            SELECT pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conrelid = %s::regclass AND contype IN ('p', 'u', 'c')
        """, (ident,))
        restricciones = [r[0] for r in cur.fetchall()]

        # Indices que no respaldan una restriccion (esos ya vienen arriba)
        cur.execute("""
            SELECT i.indexdef
            FROM pg_indexes i
            WHERE i.schemaname = %s AND i.tablename = %s
              AND NOT EXISTS (
                  SELECT 1 FROM pg_constraint c
                  JOIN pg_class ci ON ci.oid = c.conindid
                  WHERE c.conrelid = %s::regclass AND ci.relname = i.indexname
              )
        """, (esquema, nombre, ident))
        indices = [r[0] for r in cur.fetchall()]

    # Una columna con DEFAULT nextval(...) apunta a una secuencia que no
    # existe en el destino. serial/bigserial la crea sola al crear la tabla.
    SERIALES = {
        "bigint": "bigserial",
        "integer": "serial",
        "smallint": "smallserial",
    }

    partes = []
    for col, tipo, no_nulo, defecto in columnas:
        es_serial = defecto and "nextval(" in defecto and tipo in SERIALES
        tipo_final = SERIALES[tipo] if es_serial else tipo

        linea = f"  {sql.Identifier(col).as_string(conn)} {tipo_final}"
        if defecto and not es_serial:
            linea += f" DEFAULT {defecto}"
        if no_nulo and not es_serial:
            linea += " NOT NULL"
        partes.append(linea)
    partes.extend(f"  {r}" for r in restricciones)

    ddl = f"CREATE TABLE {ident} (\n" + ",\n".join(partes) + "\n);"
    return ddl, indices, [c[0] for c in columnas]


def copiar_datos(local, neon, esquema, nombre, columnas):
    ident_local = sql.Identifier(esquema, nombre).as_string(local)
    ident_neon = sql.Identifier(esquema, nombre).as_string(neon)
    lista_cols = ", ".join(sql.Identifier(c).as_string(local) for c in columnas)

    with tempfile.TemporaryFile(mode="w+", encoding="utf-8", newline="") as buffer:
        with local.cursor() as cur:
            cur.copy_expert(
                f"COPY (SELECT {lista_cols} FROM {ident_local}) TO STDOUT WITH (FORMAT CSV)",
                buffer,
            )
        tam = buffer.tell()
        buffer.seek(0)
        print(f"  Exportados {tam:,} bytes desde la BD local.")

        with neon.cursor() as cur:
            cur.copy_expert(
                f"COPY {ident_neon} ({lista_cols}) FROM STDIN WITH (FORMAT CSV)",
                buffer,
            )
    neon.commit()


def main():
    p = argparse.ArgumentParser(description="Migra una tabla del DWH local a Neon.")
    p.add_argument("--listar", action="store_true", help="Lista las tablas de la BD local y sale.")
    p.add_argument("--tabla", help="Tabla a migrar, en formato esquema.tabla")
    p.add_argument("--recrear", action="store_true",
                   help="Borra la tabla en Neon si ya existe, antes de crearla.")
    p.add_argument("--solo-ddl", action="store_true",
                   help="Muestra el CREATE TABLE generado y sale, sin tocar Neon.")
    args = p.parse_args()

    local = conexion_local()
    print(f"Conectado a la BD local: {os.environ['DB_HOST']}/{os.environ['DB_NAME']}")

    if args.listar:
        listar_tablas(local)
        return

    if not args.tabla:
        p.error("Indica --tabla esquema.tabla (o usa --listar para verlas).")

    esquema, nombre = partir_nombre(args.tabla)
    ddl, indices, columnas = generar_ddl(local, esquema, nombre)

    if args.solo_ddl:
        print("\n" + ddl)
        for idx in indices:
            print(idx + ";")
        return

    neon = conexion_neon()
    print("Conectado a Neon.")

    ident = sql.Identifier(esquema, nombre).as_string(neon)
    with neon.cursor() as cur:
        cur.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(esquema)))

        cur.execute("SELECT to_regclass(%s)", (f"{esquema}.{nombre}",))
        existe = cur.fetchone()[0] is not None

        if existe and not args.recrear:
            sys.exit(
                f"La tabla {esquema}.{nombre} ya existe en Neon.\n"
                f"Usa --recrear si quieres borrarla y volver a cargarla desde cero."
            )
        if existe:
            print(f"  Borrando {esquema}.{nombre} en Neon...")
            cur.execute(sql.SQL("DROP TABLE {} CASCADE").format(sql.Identifier(esquema, nombre)))

        print(f"  Creando {esquema}.{nombre} en Neon...")
        cur.execute(ddl)
        for idx in indices:
            cur.execute(idx)
    neon.commit()

    print(f"  Copiando datos ({len(columnas)} columnas)...")
    copiar_datos(local, neon, esquema, nombre, columnas)

    with neon.cursor() as cur:
        cur.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(esquema, nombre)))
        total_neon = cur.fetchone()[0]
    with local.cursor() as cur:
        cur.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(esquema, nombre)))
        total_local = cur.fetchone()[0]

    print(f"\nListo. Local: {total_local:,} filas  |  Neon: {total_neon:,} filas")
    if total_local != total_neon:
        print("ATENCION: los conteos no coinciden, revisa la carga.")

    local.close()
    neon.close()


if __name__ == "__main__":
    main()

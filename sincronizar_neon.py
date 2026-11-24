"""
La rutina completa del portal: tres fases.

Las tres escriben columnas distintas de la misma fila, asi que ninguna puede
pisar a la otra y ninguna borra nada. El orden solo importa por frescura: si
'empujar' corre despues de 'local', las ordenes nuevas del dia llegan a Neon
en la misma corrida en vez de esperar hasta mañana.

1. TRAER    Neon --> por (local)
       Baja lo que el proveedor respondio en el portal: cantidad, pago_recibido,
       fecha_pago, fecha_listo, estado_orden, observaciones, actualizado_por,
       actualizado_en. Mas las lineas nuevas de la bitacora y las claves.

1b. CARGA   por_ordenes_portal --> tmp_imp_transitos (local)
       La fecha_listo del proveedor pasa a ser la fecha 'cargaDate' de la
       importacion: update de fecha si ya existe, insert si no. Nunca borra.
       Solo las lineas que el proveedor respondio en los ultimos 15 dias.

1c. PAGO    por_ordenes_portal --> tmp_imp_transitos (local)
       Igual que la carga, pero con la fecha_pago y el tipo_fecha
       'downpaymentproveDate'. La primera vez toma toda la tabla; despues solo
       las lineas respondidas en los ultimos 15 dias.

2. LOCAL    tmp --> por (local)
       Es sincronizar.py. Usuarios: el que no existe se agrega, el que existe
       no se toca. Ordenes: la que no existe se inserta y la que existe recibe
       update solo de numero_proforma. La que ya no viene en el select no se
       toca: se queda tal como estaba.

3. EMPUJAR  por (local) --> Neon
       Refleja en Neon lo que la fase 2 dejo en las tablas por_. Lee de por_,
       no de tmp, asi que hay una sola fuente de verdad y las dos bases no
       pueden discrepar. Nada de lo que respondio el proveedor se pisa jamas.

Ninguna fila se borra de ningun lado.

Uso:
    python sincronizar_neon.py --crear      crea las tablas en Neon (1a vez)
    python sincronizar_neon.py              las cinco fases, en orden
    python sincronizar_neon.py --todo       carga y pago sin la ventana de dias
    python sincronizar_neon.py --solo-traer
    python sincronizar_neon.py --solo-carga
    python sincronizar_neon.py --solo-pago
    python sincronizar_neon.py --solo-local
    python sincronizar_neon.py --solo-empujar

Requiere NEON_URL en el .env.
"""
import os
import sys
from datetime import datetime

import psycopg2
from psycopg2.extras import execute_values

from db import get_connection
from sincronizar import (
    ESTADO_PRODUCCION,
    actualizar_estados,
    sincronizar_ordenes,
    sincronizar_usuarios,
)

SQL_CREAR = os.path.join(os.path.dirname(__file__), "portal", "sql", "init.sql")

# Lo que llena el proveedor en el portal. Viaja de Neon hacia la base local y
# nunca al reves.
CAMPOS_RESPUESTA = (
    "cantidad",
    "pago_recibido",
    "fecha_pago",
    "fecha_listo",
    "estado_orden",
    "observaciones",
    "actualizado_por",
    "actualizado_en",
)

# La linea se identifica por codigo. La descripcion es texto que se muestra.
LLAVE = ("proveedor", "id_importacion", "codigo")


def conexion_neon():
    url = os.environ.get("NEON_URL")
    if not url:
        sys.exit("Falta NEON_URL en el .env (cadena de conexion de Neon, la -pooler).")
    return psycopg2.connect(url)


def crear_tablas(neon) -> None:
    with neon.cursor() as cur:
        cur.execute("create schema if not exists dsa")
        with open(SQL_CREAR, encoding="utf-8") as f:
            cur.execute(f.read())
    print("  Neon: esquema dsa y tablas por_* listas")


# ------------------------------------------------------------------ viaje 1
def traer(local, neon) -> None:
    """Neon -> DWH local. Respuestas, bitacora y claves."""
    columnas = ", ".join(CAMPOS_RESPUESTA)
    posicion_marca = 3 + CAMPOS_RESPUESTA.index("actualizado_en")

    with neon.cursor() as cur:
        cur.execute(
            f"""select proveedor, id_importacion, codigo, {columnas}
                  from dsa.por_ordenes_portal
                 where actualizado_en is not null"""
        )
        respuestas = cur.fetchall()

        cur.execute(
            """select proveedor, clave_hash, debe_cambiar, ultimo_ingreso,
                      clave_cambiada_en
                 from dsa.por_usuarios_portal"""
        )
        usuarios = cur.fetchall()

    asignaciones = ", ".join(f"{c} = %s" for c in CAMPOS_RESPUESTA)
    condicion = " and ".join(f"{c} = %s" for c in LLAVE)
    aplicadas = 0
    claves = 0

    with local.cursor() as cur:
        for fila in respuestas:
            llave, valores = fila[:3], fila[3:]
            cur.execute(
                f"""update dsa.por_ordenes_portal set {asignaciones}
                     where {condicion}
                       and actualizado_en is distinct from %s""",
                (*valores, *llave, fila[posicion_marca]),
            )
            aplicadas += cur.rowcount

        # La clave la cambia el proveedor en el portal, asi que del lado de
        # Neon esta la version buena.
        #
        # ultimo_ingreso va con greatest() a proposito: si en Neon esta en null
        # porque el proveedor todavia no entro ahi, un update directo borraria
        # la fecha que ya tenia la base local. greatest() ignora los nulls en
        # Postgres, asi que siempre se queda la mas reciente de las dos.
        if usuarios:
            execute_values(
                cur,
                """update dsa.por_usuarios_portal u set
                     clave_hash = v.clave_hash,
                     debe_cambiar = v.debe_cambiar,
                     ultimo_ingreso = greatest(u.ultimo_ingreso, v.ultimo_ingreso),
                     clave_cambiada_en = greatest(u.clave_cambiada_en,
                                                  v.clave_cambiada_en)
                   from (values %s)
                     as v(proveedor, clave_hash, debe_cambiar, ultimo_ingreso,
                          clave_cambiada_en)
                   where u.proveedor = v.proveedor
                     and (u.clave_hash, u.debe_cambiar, u.ultimo_ingreso,
                          u.clave_cambiada_en)
                         is distinct from
                         (v.clave_hash, v.debe_cambiar,
                          greatest(u.ultimo_ingreso, v.ultimo_ingreso),
                          greatest(u.clave_cambiada_en, v.clave_cambiada_en))""",
                usuarios,
                template="(%s, %s, %s::boolean, %s::timestamptz, %s::timestamptz)",
                page_size=5000,
            )
            claves = cur.rowcount

        # Bitacora: se trae por marca de tiempo. El id lo asigna la secuencia
        # local, porque las dos bases numeran por su cuenta.
        cur.execute(
            "select coalesce(max(cuando), '-infinity'::timestamptz) "
            "from dsa.por_bitacora_portal"
        )
        desde = cur.fetchone()[0]

    with neon.cursor() as cur:
        cur.execute(
            """select proveedor, id_importacion, codigo, descripcion, campo,
                      valor_anterior, valor_nuevo, usuario, cuando
                 from dsa.por_bitacora_portal
                where cuando > %s
                order by cuando""",
            (desde,),
        )
        bitacora = cur.fetchall()

    if bitacora:
        with local.cursor() as cur:
            execute_values(
                cur,
                """insert into dsa.por_bitacora_portal
                     (proveedor, id_importacion, codigo, descripcion, campo,
                      valor_anterior, valor_nuevo, usuario, cuando)
                   values %s""",
                bitacora,
                page_size=5000,
            )

    print(f"  traer   : {aplicadas} respuesta(s) bajada(s) al DWH")
    print(f"            {len(bitacora)} linea(s) nueva(s) de bitacora")
    print(f"            {claves} clave(s) o ingreso(s) actualizado(s)")


# ---------------------------------------------------------------- fase 1b
def fecha_carga(local, todo: bool = False) -> None:
    """por_ordenes_portal -> tmp_imp_transitos, dentro del DWH.

    La fecha_listo que puso el proveedor es la fecha de carga de la
    importacion (tipo_fecha 'cargaDate'). Si la fila ya existe se actualiza
    solo la fecha; si no, se inserta con fecha_ingreso = ahora (id_transito
    lo pone la secuencia). Si el proveedor borra la fecha_listo, aca no se
    borra nada.

    Solo cuentan las lineas que el proveedor respondio en los ultimos 15 dias
    (actualizado_en >= current_date - 15). El valor de la fecha no importa: una
    fecha_listo de hace meses, confirmada hoy en el portal, entra igual.

    Con todo=True (bandera --todo) se recorre la tabla entera, sin ventana. Es
    para emparejar de una vez lo que quedo atras; no es el uso diario.
    """
    actualizadas, insertadas = _fecha_a_transitos(
        local, "fecha_listo", "cargaDate", solo_recientes=not todo
    )
    alcance = "toda la tabla (--todo)" if todo else f"ultimos {DIAS_ATRAS} dias"
    print(f"  carga   : {actualizadas} fecha(s) de carga actualizada(s) en tmp_imp_transitos")
    print(f"            {insertadas} fecha(s) de carga nueva(s)")
    print(f"            alcance: {alcance}")


# Columnas de por_ordenes_portal que alimentan tmp_imp_transitos (van a un SQL armado
# con f-string: solo se aceptan estas, nunca un texto que venga de afuera).
COLUMNAS_FECHA = ("fecha_listo", "fecha_pago")
# La ventana mira CUANDO respondio el proveedor (actualizado_en), no el valor de
# la fecha. Si hoy confirma que su orden estuvo lista en agosto, esa fecha entra:
# lo que cuenta es que la toco en Neon dentro de estos dias.
DIAS_ATRAS = 15
TIPO_PAGO = "downpaymentproveDate"


def _fecha_a_transitos(local, columna: str, tipo_fecha: str, solo_recientes: bool):
    """Pasa una fecha del proveedor (por_ordenes_portal) a tmp_imp_transitos.

    Una fila por importacion, con la fecha mas reciente (max) de sus lineas. Si ya
    existe la fila (id_importacion + tipo_fecha) se actualiza solo la fecha y solo si
    cambio; si no existe se inserta con fecha_ingreso = ahora. Nunca borra.
    solo_recientes limita a las lineas respondidas en los ultimos DIAS_ATRAS dias.
    Devuelve (actualizadas, insertadas).
    """
    if columna not in COLUMNAS_FECHA:
        raise ValueError(f"Columna no permitida: {columna}")
    recientes = (
        f"and actualizado_en >= current_date - {DIAS_ATRAS}" if solo_recientes else ""
    )
    origen = f"""select id_importacion, max({columna}) as fecha
                   from dsa.por_ordenes_portal
                  where {columna} is not null and id_importacion is not null
                    {recientes}
                  group by id_importacion"""
    with local.cursor() as cur:
        cur.execute(
            f"""update dsa.tmp_imp_transitos t
                   set fecha = o.fecha
                  from ({origen}) o
                 where t.id_importacion = o.id_importacion
                   and t.tipo_fecha = %s
                   and t.fecha is distinct from o.fecha""",
            (tipo_fecha,),
        )
        actualizadas = cur.rowcount
        cur.execute(
            f"""insert into dsa.tmp_imp_transitos
                  (id_importacion, tipo_fecha, fecha, fecha_ingreso)
                select o.id_importacion, %s, o.fecha, now()
                  from ({origen}) o
                 where not exists (select 1 from dsa.tmp_imp_transitos t
                                    where t.id_importacion = o.id_importacion
                                      and t.tipo_fecha = %s)""",
            (tipo_fecha, tipo_fecha),
        )
        insertadas = cur.rowcount
    return actualizadas, insertadas


# ---------------------------------------------------------------- fase 1c
def fecha_pago(local, todo: bool = False) -> None:
    """por_ordenes_portal -> tmp_imp_transitos, dentro del DWH.

    La fecha_pago que puso el proveedor pasa a ser el tipo_fecha
    'downpaymentproveDate' de la importacion, con la misma logica que la carga.

    La primera vez toma toda la tabla; desde ahi solo las lineas respondidas en los
    ultimos 15 dias. Se sabe que es la primera vez porque todavia no existe ninguna
    fila 'downpaymentproveDate' en tmp_imp_transitos.

    Con todo=True (bandera --todo) tambien se recorre la tabla entera, sin esperar
    a que sea la primera vez.
    """
    with local.cursor() as cur:
        cur.execute(
            "select exists (select 1 from dsa.tmp_imp_transitos where tipo_fecha = %s)",
            (TIPO_PAGO,),
        )
        primera_vez = not cur.fetchone()[0]

    completo = todo or primera_vez
    actualizadas, insertadas = _fecha_a_transitos(
        local, "fecha_pago", TIPO_PAGO, solo_recientes=not completo
    )
    if todo:
        alcance = "toda la tabla (--todo)"
    elif primera_vez:
        alcance = "toda la tabla (primera vez)"
    else:
        alcance = f"ultimos {DIAS_ATRAS} dias"
    print(f"  pago    : {actualizadas} fecha(s) de pago actualizada(s) en tmp_imp_transitos")
    print(f"            {insertadas} fecha(s) de pago nueva(s)")
    print(f"            alcance: {alcance}")


# ------------------------------------------------------------------- fase 2
def sincronizar_local(local) -> None:
    """tmp -> por, dentro del DWH. Es exactamente sincronizar.py, llamado
    desde aca para que las tres fases corran en orden con un solo comando."""
    with local.cursor() as cur:
        total_prov, nuevos = sincronizar_usuarios(cur)
        nuevas, total_ord = sincronizar_ordenes(cur)
        actualizadas = actualizar_estados(cur)

    print(f"  local   : {len(nuevos)} usuario(s) nuevo(s) de {total_prov}")
    print(f"            {nuevas} orden(es) nueva(s), {total_ord} en el DWH")
    print(f"            {actualizadas} con proforma nueva")


# ------------------------------------------------------------------- fase 3
def empujar(local, neon) -> None:
    """por (local) -> Neon.

    Lee de las tablas por_, no de tmp. La fase 2 ya resolvio ahi las tres
    reglas, asi que aca solo hay que reflejar el resultado: una sola fuente de
    verdad, y las dos bases no pueden discrepar.
    """
    with local.cursor() as cur:
        cur.execute(
            """select proveedor, clave_hash, debe_cambiar
                 from dsa.por_usuarios_portal"""
        )
        usuarios = cur.fetchall()
        cur.execute(
            """select proveedor, id_importacion, codigo, descripcion,
                      numero_proforma, estado_importacion
                 from dsa.por_ordenes_portal"""
        )
        filas = cur.fetchall()

    with neon.cursor() as cur:
        # Usuarios: si existe no se toca, ni la clave ni nada.
        execute_values(
            cur,
            """insert into dsa.por_usuarios_portal
                 (proveedor, clave_hash, debe_cambiar)
               values %s
               on conflict (proveedor) do nothing""",
            usuarios,
            # Una sola pagina, para que rowcount cuente todo y no la ultima.
            template="(%s, %s, %s::boolean)",
            page_size=5000,
        )
        usuarios_nuevos = cur.rowcount

        # La orden que no esta en Neon entra tal como quedo en el DWH.
        execute_values(
            cur,
            """insert into dsa.por_ordenes_portal
                 (proveedor, id_importacion, codigo, descripcion,
                  numero_proforma, estado_importacion)
               values %s
               on conflict (proveedor, id_importacion, codigo)
               do nothing""",
            filas,
            page_size=5000,
        )
        nuevas = cur.rowcount

        # La que ya esta: la proforma y la descripcion. Igual que en tmp -> por,
        # estado_importacion se escribe una sola vez en el insert y despues
        # no lo toca nadie. Y nada de lo que respondio el proveedor se toca.
        actualizadas = 0
        if filas:
            execute_values(
                cur,
                """update dsa.por_ordenes_portal t
                      set numero_proforma = v.numero_proforma,
                          descripcion = v.descripcion
                     from (values %s) as v(proveedor, id_importacion, codigo,
                                           descripcion, numero_proforma,
                                           estado_importacion)
                    where t.proveedor = v.proveedor
                      and t.id_importacion = v.id_importacion
                      and t.codigo = v.codigo
                      and (t.numero_proforma is distinct from v.numero_proforma
                           or t.descripcion is distinct from v.descripcion)""",
                filas,
                page_size=5000,
            )
            actualizadas = cur.rowcount

        cur.execute(
            f"""select count(*),
                       count(*) filter (
                         where estado_importacion = '{ESTADO_PRODUCCION}')
                  from dsa.por_ordenes_portal"""
        )
        total, en_produccion = cur.fetchone()

    print(f"  empujar : {usuarios_nuevos} usuario(s) nuevo(s) de {len(usuarios)}")
    print(f"            {nuevas} orden(es) nueva(s) en Neon")
    print(f"            {actualizadas} con proforma nueva")
    print(f"            {total} en Neon, {en_produccion} {ESTADO_PRODUCCION}")


FASES = ("traer", "carga", "pago", "local", "empujar")


def fases_pedidas(argv) -> list:
    """Sin banderas corren las tres, en orden. Con --solo-X corre solo esa."""
    pedidas = [f for f in FASES if f"--solo-{f}" in argv]
    return pedidas or list(FASES)


def main() -> int:
    marca = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{marca}] portal: DWH {os.environ.get('DB_HOST')} <-> Neon")

    # --todo: carga y pago recorren la tabla entera en vez de la ventana de
    # DIAS_ATRAS. Es para emparejar lo que quedo atras, no para el uso diario.
    todo = "--todo" in sys.argv

    local = get_connection()
    neon = conexion_neon()
    try:
        if "--crear" in sys.argv:
            with neon:
                crear_tablas(neon)

        # 'empujar' va al final porque lee lo que 'local' acaba de resolver.
        # No hay riesgo de perder datos en ningun orden: las tres fases
        # escriben columnas distintas y ninguna borra filas.
        for fase in fases_pedidas(sys.argv):
            if fase == "traer":
                with local, neon:
                    traer(local, neon)
            elif fase == "carga":
                with local:
                    fecha_carga(local, todo=todo)
            elif fase == "pago":
                with local:
                    fecha_pago(local, todo=todo)
            elif fase == "local":
                with local:
                    sincronizar_local(local)
            else:
                with local, neon:
                    empujar(local, neon)

        print("  listo")
        return 0
    except Exception as error:
        print(f"  ERROR: {error}")
        return 1
    finally:
        local.close()
        neon.close()


if __name__ == "__main__":
    sys.exit(main())

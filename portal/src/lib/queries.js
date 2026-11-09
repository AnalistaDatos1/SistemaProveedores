import { consultar } from './db.js';

/**
 * El portal NUNCA lee del DWH. Solo de las tablas dsa.por_*.
 *
 * Eso no es una preferencia de estilo: publicado en Vercel, la app corre
 * contra Neon, donde las tablas tmp_imp_* y dim_productos no existen ni
 * tienen por que existir. Quien las lee es sincronizar.py, que corre en la
 * red de Daytona y deja el resultado en las tablas por_.
 */

/**
 * Los usuarios que pueden entrar al portal. Es la tabla de usuarios, que
 * sincronizar.py carga del DWH: proveedor que aparece se agrega, proveedor
 * que ya estaba no se toca.
 *
 * Incluye al admin a proposito: el login resuelve con esta lista el nombre
 * canonico de quien escribio, y despues mira la columna rol para saber a
 * donde mandarlo. La lista de proveedores que se ve en el panel no sale de
 * aqui sino de resumenPorProveedor(), que arranca de las ordenes, asi que el
 * admin nunca aparece ahi.
 */
export async function listarProveedores() {
  const filas = await consultar(
    `select proveedor from dsa.por_usuarios_portal
      where activo
      order by proveedor`
  );
  return filas.map((f) => f.proveedor);
}

/**
 * Lo que ve el proveedor al entrar: sus ordenes, leidas de la tabla.
 * El proveedor llega como parametro desde la sesion, nunca desde la URL ni
 * desde un campo del formulario.
 */
export async function ordenesDeProveedor(proveedor) {
  return consultar(
    `select numero_proforma, id_importacion, codigo, descripcion,
            cantidad, pago_recibido, fecha_pago, fecha_listo,
            estado_orden, observaciones, actualizado_en, actualizado_por
       from dsa.por_ordenes_portal
      where proveedor = $1
      order by id_importacion, descripcion`,
    [proveedor]
  );
}

export async function resumenPorProveedor() {
  return consultar(`
    select
      o.proveedor,
      count(*)::int as lineas,
      count(*) filter (
        where o.cantidad is not null
          and o.pago_recibido is not null
          and o.fecha_listo is not null
      )::int as respondidas,
      max(o.actualizado_en) as ultima_respuesta,
      max(u.ultimo_ingreso) as ultimo_ingreso
    from dsa.por_ordenes_portal o
    left join dsa.por_usuarios_portal u on u.proveedor = o.proveedor
    group by o.proveedor
    order by count(*) desc, o.proveedor
  `);
}

export async function actividadReciente(limite = 12) {
  return consultar(
    `select proveedor, id_importacion, campo, valor_anterior, valor_nuevo, usuario, cuando
       from dsa.por_bitacora_portal
      order by cuando desc
      limit $1`,
    [limite]
  );
}

/** Fechas de entrega que el proveedor movio despues de haberlas confirmado. */
export async function fechasMovidas(limite = 8) {
  return consultar(
    `select proveedor, id_importacion, valor_anterior, valor_nuevo, cuando
       from dsa.por_bitacora_portal
      where campo = 'fecha_listo'
        and valor_anterior is not null
        and valor_anterior <> ''
        and valor_anterior is distinct from valor_nuevo
      order by cuando desc
      limit $1`,
    [limite]
  );
}

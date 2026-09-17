import { consultar } from './db.js';

/**
 * SELECT 1 — define quienes son los usuarios del portal: los proveedores que
 * hoy tienen ordenes en produccion. Carga dsa.por_usuarios_portal.
 */
export const SQL_PROVEEDORES = `
  select a.proveedor
  from dsa.tmp_imp_productos a, dsa.tmp_imp_importaciones b, dim_productos c
  where a.id_importacion = b.id_importacion
    and b.estado = 'En Produccion'
    and a.codigo = c.pr_codigo
  group by a.proveedor
  order by a.proveedor
`;

/**
 * SELECT 2 — las ordenes en produccion de TODOS los proveedores, sin filtro.
 * Es el mismo select que usa sincronizar.py para cargar por_ordenes_portal;
 * aqui queda como referencia de que contiene esa tabla.
 *
 * trim() sobre pr_descripcion es indispensable: dim_productos guarda el mismo
 * pr_codigo una vez por empresa y algunas descripciones traen un espacio al
 * final, asi que sin trim el group by duplica lineas (SONLINK salia con 17
 * en vez de 12).
 */
export const SQL_ORDENES = `
  select b.numero_proforma, a.id_importacion, trim(c.pr_descripcion) as descripcion, a.proveedor
  from dsa.tmp_imp_productos a, dsa.tmp_imp_importaciones b, dim_productos c
  where a.id_importacion = b.id_importacion
    and b.estado = 'En Produccion'
    and a.codigo = c.pr_codigo
  group by trim(c.pr_descripcion), a.id_importacion, a.proveedor, b.numero_proforma
`;

export async function listarProveedores() {
  const filas = await consultar(SQL_PROVEEDORES);
  return filas.map((f) => f.proveedor);
}

/**
 * Lo que ve el proveedor al entrar: sus ordenes, leidas de la tabla.
 * El proveedor llega como parametro desde la sesion, nunca desde la URL ni
 * desde un campo del formulario.
 */
export async function ordenesDeProveedor(proveedor) {
  return consultar(
    `select numero_proforma, id_importacion, descripcion,
            cantidad, pago_recibido, fecha_pago, fecha_listo,
            estado_orden, observaciones, actualizado_en, actualizado_por
       from dsa.por_ordenes_portal
      where proveedor = $1
      order by id_importacion`,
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

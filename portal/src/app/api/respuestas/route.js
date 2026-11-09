import { NextResponse } from 'next/server';
import { sesionActual } from '@/lib/sesion';
import { enTransaccion } from '@/lib/db';

const ESTADOS = ['NOT STARTED', 'IN PRODUCTION', 'READY', 'SHIPPED', 'ON HOLD', 'CANCELLED'];
const CAMPOS = ['cantidad', 'pago_recibido', 'fecha_pago', 'fecha_listo', 'estado_orden', 'observaciones'];

function fechaValida(texto) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(texto)) return false;
  const [anio, mes, dia] = texto.split('-').map(Number);
  if (anio < 2024 || anio > 2040) return false;
  const fecha = new Date(Date.UTC(anio, mes - 1, dia));
  return (
    fecha.getUTCFullYear() === anio &&
    fecha.getUTCMonth() === mes - 1 &&
    fecha.getUTCDate() === dia
  );
}

/**
 * Nunca confía en lo que llega del navegador: cada campo se valida acá,
 * aunque el formulario ya lo haya validado del lado del cliente.
 */
function validar(entrada) {
  const valores = {};
  const errores = {};

  if ('cantidad' in entrada) {
    const bruto = String(entrada.cantidad ?? '').trim();
    if (bruto === '') {
      valores.cantidad = null;
    } else {
      const numero = Number(bruto);
      if (!Number.isFinite(numero) || numero < 0) {
        errores.cantidad = 'Debe ser un número mayor o igual a 0. / 请输入大于等于 0 的数字。';
      } else {
        valores.cantidad = numero;
      }
    }
  }

  if ('pago_recibido' in entrada) {
    const bruto = String(entrada.pago_recibido ?? '').trim().toUpperCase();
    if (bruto === '') valores.pago_recibido = null;
    else if (bruto === 'YES' || bruto === 'NO') valores.pago_recibido = bruto;
    else errores.pago_recibido = 'Solo YES o NO.';
  }

  for (const campo of ['fecha_pago', 'fecha_listo']) {
    if (!(campo in entrada)) continue;
    const bruto = String(entrada[campo] ?? '').trim();
    if (bruto === '') valores[campo] = null;
    else if (!fechaValida(bruto)) {
      errores[campo] = 'Usa el formato YYYY-MM-DD, por ejemplo 2026-10-05. / 日期格式请使用 2026-10-05。';
    } else {
      valores[campo] = bruto;
    }
  }

  if ('estado_orden' in entrada) {
    const bruto = String(entrada.estado_orden ?? '').trim().toUpperCase();
    if (bruto === '') valores.estado_orden = null;
    else if (ESTADOS.includes(bruto)) valores.estado_orden = bruto;
    else errores.estado_orden = 'Estado no válido.';
  }

  if ('observaciones' in entrada) {
    const bruto = String(entrada.observaciones ?? '').trim();
    if (bruto.length > 500) errores.observaciones = 'Máximo 500 caracteres. / 最多 500 字。';
    else valores.observaciones = bruto === '' ? null : bruto;
  }

  return { valores, errores };
}

const comoTexto = (valor) => (valor === null || valor === undefined ? null : String(valor));
// La misma clave que usa la tabla del navegador: importacion + codigo.
const claveDe = (linea) => `${linea.id_importacion}||${linea.codigo}`;

/**
 * Guarda una linea dentro de la transaccion abierta y deja en la bitacora una
 * fila por cada campo que realmente cambio de valor.
 */
async function guardarLinea(cliente, proveedor, linea, autor) {
  const idImportacion = String(linea.id_importacion ?? '');
  const codigo = String(linea.codigo ?? '');

  const { rows: previas } = await cliente.query(
    `select ${CAMPOS.join(', ')}, descripcion from dsa.por_ordenes_portal
      where proveedor = $1 and id_importacion = $2 and codigo = $3
      for update`,
    [proveedor, idImportacion, codigo]
  );
  // La orden tiene que existir ya en la tabla y ser de este proveedor.
  if (previas.length === 0) return { error: 'Esa orden no es tuya.' };
  const previa = previas[0];

  const final = {};
  for (const campo of CAMPOS) {
    final[campo] = campo in linea.campos ? linea.campos[campo] : previa[campo];
  }
  // Si el pago no llego, la fecha de pago no puede tener valor.
  if (final.pago_recibido === 'NO') final.fecha_pago = null;

  const { rows } = await cliente.query(
    `update dsa.por_ordenes_portal set
       cantidad = $4, pago_recibido = $5, fecha_pago = $6, fecha_listo = $7,
       estado_orden = $8, observaciones = $9,
       actualizado_por = $10, actualizado_en = now()
     where proveedor = $1 and id_importacion = $2 and codigo = $3
     returning ${CAMPOS.join(', ')}, actualizado_en, actualizado_por`,
    [
      proveedor, idImportacion, codigo,
      final.cantidad, final.pago_recibido, final.fecha_pago, final.fecha_listo,
      final.estado_orden, final.observaciones, autor,
    ]
  );

  for (const campo of CAMPOS) {
    const antes = comoTexto(previa[campo]);
    const ahora = comoTexto(final[campo]);
    if (antes === ahora) continue;
    await cliente.query(
      `insert into dsa.por_bitacora_portal
         (proveedor, id_importacion, codigo, descripcion, campo,
          valor_anterior, valor_nuevo, usuario)
       values ($1,$2,$3,$4,$5,$6,$7,$8)`,
      [proveedor, idImportacion, codigo, previa.descripcion, campo, antes, ahora, autor]
    );
  }

  return { fila: rows[0] };
}

/**
 * Guarda todas las lineas que el proveedor modifico, en una sola transaccion:
 * o entran todas o no entra ninguna.
 */
export async function POST(peticion) {
  const sesion = await sesionActual();
  if (!sesion || sesion.rol !== 'proveedor') {
    return NextResponse.json({ error: 'Sesión expirada. Vuelve a entrar.' }, { status: 401 });
  }
  // La pantalla ya rebota a /clave, pero el endpoint no se fia de eso.
  if (sesion.debeCambiar) {
    return NextResponse.json(
      { error: 'Primero cambia tu clave. / 请先修改密码。' },
      { status: 403 }
    );
  }

  let cuerpo;
  try {
    cuerpo = await peticion.json();
  } catch {
    return NextResponse.json({ error: 'Petición inválida.' }, { status: 400 });
  }

  const lineas = Array.isArray(cuerpo.lineas) ? cuerpo.lineas : [];
  const autor = String(cuerpo.actualizado_por ?? '').trim().slice(0, 120) || null;

  if (lineas.length === 0) {
    return NextResponse.json({ error: 'No hay cambios que guardar.' }, { status: 400 });
  }

  // Validar todo antes de tocar la base: si una linea tiene un dato malo,
  // no se guarda ninguna.
  const validadas = [];
  const erroresPorLinea = {};
  for (const linea of lineas) {
    const { valores, errores } = validar(linea.campos ?? {});
    if (Object.keys(errores).length > 0) erroresPorLinea[claveDe(linea)] = errores;
    else validadas.push({ ...linea, campos: valores });
  }

  if (Object.keys(erroresPorLinea).length > 0) {
    return NextResponse.json(
      { error: 'Hay datos que revisar antes de guardar.', errores: erroresPorLinea },
      { status: 422 }
    );
  }

  try {
    const resultado = await enTransaccion(async (cliente) => {
      const filas = {};
      for (const linea of validadas) {
        const salida = await guardarLinea(cliente, sesion.proveedor, linea, autor);
        if (salida.error) return { error: salida.error };
        filas[claveDe(linea)] = salida.fila;
      }
      return { filas };
    });

    if (resultado.error) {
      return NextResponse.json({ error: resultado.error }, { status: 403 });
    }

    return NextResponse.json({
      ok: true,
      filas: resultado.filas,
      guardadas: Object.keys(resultado.filas).length,
    });
  } catch (error) {
    if (error?.code === '42P01') {
      return NextResponse.json(
        { error: 'Faltan las tablas del portal. Corre: npm run db:init' },
        { status: 500 }
      );
    }
    console.error('[respuestas]', error);
    return NextResponse.json({ error: 'No pudimos guardar. Intenta de nuevo.' }, { status: 500 });
  }
}

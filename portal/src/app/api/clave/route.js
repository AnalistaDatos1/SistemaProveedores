import { NextResponse } from 'next/server';
import { consultar } from '@/lib/db';
import { hashClave, verificarClave } from '@/lib/claves';
import { abrirSesion, sesionActual } from '@/lib/sesion';

const MINIMO = 6;

/** Los nombres del DWH traen dobles espacios y mayusculas inconsistentes. */
const normalizar = (texto) => String(texto ?? '').trim().replace(/\s+/g, ' ').toUpperCase();

export async function POST(peticion) {
  const sesion = await sesionActual();
  if (!sesion || sesion.rol !== 'proveedor') {
    return NextResponse.json({ error: 'Sesión expirada. / 会话已过期。' }, { status: 401 });
  }

  let cuerpo;
  try {
    cuerpo = await peticion.json();
  } catch {
    return NextResponse.json({ error: 'Petición inválida.' }, { status: 400 });
  }

  const actual = String(cuerpo.actual ?? '');
  const nueva = String(cuerpo.nueva ?? '');
  const confirmacion = String(cuerpo.confirmacion ?? '');

  if (nueva.length < MINIMO) {
    return NextResponse.json(
      { error: `La clave nueva necesita al menos ${MINIMO} caracteres. / 新密码至少需要 ${MINIMO} 位。` },
      { status: 400 }
    );
  }
  if (nueva !== confirmacion) {
    return NextResponse.json(
      { error: 'Las dos claves nuevas no coinciden. / 两次输入的新密码不一致。' },
      { status: 400 }
    );
  }
  // La clave inicial es el nombre del proveedor: no sirve volver a ponerla.
  if (normalizar(nueva) === normalizar(sesion.proveedor)) {
    return NextResponse.json(
      {
        error:
          'La clave nueva no puede ser el nombre de tu empresa. / 新密码不能与贵司名称相同。',
      },
      { status: 400 }
    );
  }

  try {
    const filas = await consultar(
      'select clave_hash, debe_cambiar, activo from dsa.por_usuarios_portal where proveedor = $1',
      [sesion.proveedor]
    );
    const usuario = filas[0];

    if (!usuario || !usuario.activo) {
      return NextResponse.json(
        { error: 'Esta cuenta está desactivada. Escríbenos. / 该账号已停用，请联系我司。' },
        { status: 403 }
      );
    }

    // Misma tolerancia que el login: mientras siga con la clave inicial se
    // acepta escrita en minusculas, porque el nombre se ve en mayusculas.
    const valida =
      verificarClave(actual, usuario.clave_hash) ||
      (usuario.debe_cambiar && verificarClave(normalizar(actual), usuario.clave_hash));

    if (!valida) {
      return NextResponse.json(
        { error: 'La clave actual no es correcta. / 当前密码有误。' },
        { status: 401 }
      );
    }

    await consultar(
      `update dsa.por_usuarios_portal
          set clave_hash = $2,
              debe_cambiar = false,
              clave_cambiada_en = now()
        where proveedor = $1`,
      [sesion.proveedor, hashClave(nueva)]
    );

    // La sesion lleva debeCambiar adentro: hay que volver a firmarla o el
    // proveedor sigue rebotando a esta pantalla hasta que caduque la cookie.
    await abrirSesion({ rol: 'proveedor', proveedor: sesion.proveedor, debeCambiar: false });

    return NextResponse.json({ ok: true, destino: '/ordenes' });
  } catch (error) {
    if (error?.code === '42P01') {
      return NextResponse.json(
        { error: 'Faltan las tablas del portal. Corre: npm run db:init' },
        { status: 500 }
      );
    }
    console.error('[clave]', error);
    return NextResponse.json(
      { error: 'No pudimos guardar la clave. / 无法保存密码。' },
      { status: 500 }
    );
  }
}

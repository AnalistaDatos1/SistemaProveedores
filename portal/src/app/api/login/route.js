import { NextResponse } from 'next/server';
import { consultar } from '@/lib/db';
import { listarProveedores } from '@/lib/queries';
import { hashClave, verificarClave } from '@/lib/claves';
import { abrirSesion } from '@/lib/sesion';

/** Los nombres del DWH traen dobles espacios y puntos finales inconsistentes. */
const normalizar = (texto) => String(texto ?? '').trim().replace(/\s+/g, ' ').toUpperCase();

const CREDENCIAL_INVALIDA =
  'Nombre o clave incorrectos. Revisa que el nombre esté escrito igual que en nuestras órdenes. / 名称或密码有误，请确认名称与我司订单完全一致。';

export async function POST(peticion) {
  let cuerpo;
  try {
    cuerpo = await peticion.json();
  } catch {
    return NextResponse.json({ error: 'Petición inválida.' }, { status: 400 });
  }

  const proveedorPedido = normalizar(cuerpo.proveedor);
  const clave = String(cuerpo.clave ?? '');

  if (!proveedorPedido || !clave) {
    return NextResponse.json({ error: CREDENCIAL_INVALIDA }, { status: 401 });
  }

  // Acceso interno de Daytona al panel de control.
  const usuarioAdmin = process.env.ADMIN_USER;
  const claveAdmin = process.env.ADMIN_PASSWORD;
  if (usuarioAdmin && normalizar(usuarioAdmin) === proveedorPedido) {
    if (!claveAdmin || clave !== claveAdmin) {
      return NextResponse.json({ error: CREDENCIAL_INVALIDA }, { status: 401 });
    }
    await abrirSesion({ rol: 'admin', nombre: usuarioAdmin });
    return NextResponse.json({ ok: true, destino: '/panel' });
  }

  try {
    // El nombre canónico siempre sale del DWH, nunca de lo que escribió el usuario.
    const proveedores = await listarProveedores();
    const canonico = proveedores.find((p) => normalizar(p) === proveedorPedido);

    if (!canonico) {
      return NextResponse.json({ error: CREDENCIAL_INVALIDA }, { status: 401 });
    }

    const filas = await consultar(
      'select clave_hash, debe_cambiar, activo, rol from dsa.por_usuarios_portal where proveedor = $1',
      [canonico]
    );
    let usuario = filas[0];

    // El admin interno vive en la misma tabla, con rol = 'admin'. Entra por
    // esta misma pantalla pero cae en /panel, y nunca pasa por /clave: su
    // clave se la pone crear_admin.py y se queda con esa.
    if (usuario && usuario.rol === 'admin') {
      if (!usuario.activo || !verificarClave(clave, usuario.clave_hash)) {
        return NextResponse.json({ error: CREDENCIAL_INVALIDA }, { status: 401 });
      }
      await consultar(
        'update dsa.por_usuarios_portal set ultimo_ingreso = now() where proveedor = $1',
        [canonico]
      );
      await abrirSesion({ rol: 'admin', nombre: canonico });
      return NextResponse.json({ ok: true, destino: '/panel' });
    }

    if (!usuario) {
      // Proveedor con órdenes nuevas que todavía no pasó por db:init.
      // La clave inicial es su propio nombre.
      if (normalizar(clave) !== normalizar(canonico)) {
        return NextResponse.json({ error: CREDENCIAL_INVALIDA }, { status: 401 });
      }
      await consultar(
        `insert into dsa.por_usuarios_portal (proveedor, clave_hash, debe_cambiar)
         values ($1, $2, true)
         on conflict (proveedor) do nothing`,
        [canonico, hashClave(canonico)]
      );
      usuario = { debe_cambiar: true, activo: true };
    } else {
      if (!usuario.activo) {
        return NextResponse.json(
          { error: 'Esta cuenta está desactivada. Escríbenos. / 该账号已停用，请联系我司。' },
          { status: 403 }
        );
      }
      // Mientras siga con la clave inicial (que es su propio nombre), se
      // acepta escrita en minúsculas: el campo del nombre se ve en mayúsculas
      // por CSS y la gente escribe la clave igual que lo que ve.
      const valida =
        verificarClave(clave, usuario.clave_hash) ||
        (usuario.debe_cambiar && verificarClave(normalizar(clave), usuario.clave_hash));

      if (!valida) {
        return NextResponse.json({ error: CREDENCIAL_INVALIDA }, { status: 401 });
      }
    }

    await consultar('update dsa.por_usuarios_portal set ultimo_ingreso = now() where proveedor = $1', [
      canonico,
    ]);

    const debeCambiar = Boolean(usuario.debe_cambiar);

    await abrirSesion({ rol: 'proveedor', proveedor: canonico, debeCambiar });

    // Con la clave inicial todavia puesta no ve las ordenes: primero cambia.
    return NextResponse.json({ ok: true, destino: debeCambiar ? '/clave' : '/ordenes' });
  } catch (error) {
    if (error?.code === '42P01') {
      return NextResponse.json(
        { error: 'Faltan las tablas del portal. Corre: npm run db:init' },
        { status: 500 }
      );
    }
    console.error('[login]', error);
    return NextResponse.json(
      { error: 'No pudimos conectar con la base de datos.' },
      { status: 500 }
    );
  }
}

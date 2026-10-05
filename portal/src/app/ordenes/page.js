import Link from 'next/link';
import { redirect } from 'next/navigation';
import { sesionActual } from '@/lib/sesion';
import { ordenesDeProveedor } from '@/lib/queries';
import Tabla from './tabla';

export default async function Ordenes() {
  const sesion = await sesionActual();
  if (!sesion) redirect('/login');
  if (sesion.rol === 'admin') redirect('/panel');
  // Mientras siga con la clave inicial no entra aca, aunque escriba la URL.
  if (sesion.debeCambiar) redirect('/clave');

  let filas = [];
  let falloEsquema = false;
  try {
    filas = await ordenesDeProveedor(sesion.proveedor);
  } catch (error) {
    if (error?.code === '42P01') falloEsquema = true;
    else throw error;
  }

  return (
    <main className="pagina">
      <div className="encabezado">
        <div className="crece">
          <div className="kicker">Daytona Motocicletas</div>
          <h1 className="titulo">
            Orders in production <span className="cn">在产订单</span>
          </h1>
        </div>
        <div className="acciones">
          <Link href="/instrucciones" className="boton boton-neutro" style={{ height: 44 }}>
            Instructions　说明
          </Link>
          <Link href="/clave" className="boton boton-neutro" style={{ height: 44 }}>
            Password　密码
          </Link>
          <div className="chip-proveedor">
            <div className="inicial">{sesion.proveedor.slice(0, 2)}</div>
            <div className="nombre">{sesion.proveedor}</div>
          </div>
          <form action="/api/logout" method="post">
            <button type="submit" className="boton boton-neutro" style={{ height: 44 }}>
              Sign out　退出
            </button>
          </form>
        </div>
      </div>

      {falloEsquema ? (
        <div className="tarjeta vacio">
          <h2>Falta preparar la base de datos</h2>
          <p>
            Las tablas del portal todavía no existen. Desde la carpeta{' '}
            <code>portal/</code> corre <code>npm run db:init</code> y recarga esta página.
          </p>
        </div>
      ) : filas.length === 0 ? (
        <div className="tarjeta vacio">
          <h2>No orders in production　目前没有在产订单</h2>
          <p>
            You have nothing to report right now. We will email you when a new order starts.
            <br />
            贵司目前没有需要填写的订单。新订单开始时我司会通过邮件通知。
          </p>
        </div>
      ) : (
        <Tabla filasIniciales={filas} proveedor={sesion.proveedor} />
      )}
    </main>
  );
}

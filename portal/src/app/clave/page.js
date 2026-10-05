import { redirect } from 'next/navigation';
import { sesionActual } from '@/lib/sesion';
import Formulario from './formulario';

/**
 * Cambio de clave. Es obligatorio la primera vez: mientras debe_cambiar siga
 * en true, /ordenes rebota para aca. Despues queda accesible por si el
 * proveedor la quiere cambiar de nuevo por su cuenta.
 */
export default async function Clave() {
  const sesion = await sesionActual();
  if (!sesion) redirect('/login');
  if (sesion.rol === 'admin') redirect('/panel');

  const obligatorio = Boolean(sesion.debeCambiar);

  return (
    <main className="pagina pagina-angosta">
      <div className="encabezado">
        <div className="crece">
          <div className="kicker">Daytona Motocicletas</div>
          <h1 className="titulo">
            Change your password <span className="cn">修改密码</span>
          </h1>
        </div>
        <div className="acciones">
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

      <div className="tarjeta tarjeta-clave">
        {obligatorio ? (
          <div className="aviso aviso-fuerte">
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
              <rect x="3" y="11" width="18" height="11" rx="2" />
              <path d="M7 11V7a5 5 0 0 1 10 0v4" />
            </svg>
            <div>
              You are still using the password we gave you. Please choose your own before
              continuing.
              <br />
              贵司仍在使用我司提供的初始密码，请先设置新密码后再继续。
            </div>
          </div>
        ) : null}

        <Formulario obligatorio={obligatorio} />
      </div>
    </main>
  );
}

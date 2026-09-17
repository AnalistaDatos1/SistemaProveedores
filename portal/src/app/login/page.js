import { redirect } from 'next/navigation';
import { sesionActual } from '@/lib/sesion';
import Formulario from './formulario';

export default async function Login() {
  const sesion = await sesionActual();
  if (sesion) redirect(sesion.rol === 'admin' ? '/panel' : '/ordenes');

  return (
    <main className="login-marco">
      <div className="login-caja">
        <aside className="login-lado">
          <div>
            <div className="kicker">Daytona</div>
            <h2>Monthly Order Status</h2>
            <div className="cn">月度订单状态报告</div>
            <div className="regla" />
            <p>
              Sign in to see the orders currently in production for your company, and tell us
              their status.
            </p>
            <p>请登录查看贵司目前在产的订单，并填写订单状态。</p>
          </div>
          <div className="pie">
            Need access? / 需要开通账号？
            <br />
            <a href="mailto:importaciones@daytona.com.ec">importaciones@daytona.com.ec</a>
            <div style={{ marginTop: 14, opacity: 0.6 }}>
              Daytona Motocicletas · Importaciones {new Date().getFullYear()}
            </div>
          </div>
        </aside>

        <section className="login-form">
          <h1>Supplier sign in</h1>
          <div style={{ fontSize: 17, color: 'var(--ink-2)', marginTop: 6 }}>供应商登录</div>
          <Formulario />
        </section>
      </div>
    </main>
  );
}

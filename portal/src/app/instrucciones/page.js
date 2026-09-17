import Link from 'next/link';
import { redirect } from 'next/navigation';
import { sesionActual } from '@/lib/sesion';
import { ordenesDeProveedor } from '@/lib/queries';

export default async function Instrucciones() {
  const sesion = await sesionActual();
  if (!sesion) redirect('/login');
  if (sesion.rol === 'admin') redirect('/panel');

  const filas = await ordenesDeProveedor(sesion.proveedor);
  const total = filas.length;

  return (
    <main className="instr">
      <div className="encabezado">
        <div className="crece">
          <div className="kicker">Daytona Motocicletas</div>
          <h1 className="titulo">Before you start　填表说明</h1>
        </div>
        <div className="chip-proveedor">
          <div className="inicial">{sesion.proveedor.slice(0, 2)}</div>
          <div className="nombre">{sesion.proveedor}</div>
        </div>
      </div>

      <div className="instr-resumen">
        <div className="es">
          You have <strong>{total}</strong> {total === 1 ? 'order' : 'orders'} in production. For
          each one we need three things: the confirmed quantity, whether payment arrived, and when
          the complete order will be ready at your factory.
        </div>
        <div className="cn">
          贵司目前有 {total} 个在产订单。每个订单需填写三项内容：确认数量、货款是否到账、整批订单在贵司工厂备货完成的日期。
        </div>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div className="tarjeta instr-punto">
          <div className="num">1</div>
          <div>
            <h3>Quantity　数量</h3>
            <div className="es">
              The quantity confirmed in your proforma invoice for this order. If it differs from our
              purchase order, please explain in Remarks.
            </div>
            <div className="cn">
              贵司形式发票中确认的订单数量。如与我司订单数量不一致，请在"备注"栏说明。
            </div>
          </div>
        </div>

        <div className="tarjeta instr-punto">
          <div className="num">2</div>
          <div>
            <h3>Payment received date　付款到账日期</h3>
            <div className="es">
              The date the payment actually arrived in your bank account — not the date we sent it.
              If it has not arrived, select NO and leave the date empty.
            </div>
            <div className="cn">
              货款实际到达贵司银行账户的日期，而非我司汇出的日期。如尚未到账，请选择 NO 并将日期留空。
            </div>
          </div>
        </div>

        <div className="tarjeta instr-punto">
          <div className="num">3</div>
          <div>
            <h3>Estimated ready date　预计备货完成日期</h3>
            <div className="es">
              The date the <strong>complete</strong> order is packed and ready for pick-up at your
              factory. This is not the ETD, not the sailing date and not the delivery date at
              destination.
            </div>
            <div className="cn">
              整批订单包装完毕、可在贵司工厂提货的日期。此日期不是开船日 (ETD)，也不是目的港到货日期。
            </div>
          </div>
        </div>
      </div>

      <div className="instr-ojo">
        <h3>
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
            <path d="M12 9v4" />
            <path d="M12 17h.01" />
            <circle cx="12" cy="12" r="9" />
          </svg>
          Important　重要提示
        </h3>
        <ul>
          <li>
            Give a realistic date. If it changes later, tell us immediately — a changed date is not
            a problem, a wrong date is.
            <br />
            <span className="cn">请提供真实可行的日期。如日期发生变化请及时告知：日期变更不是问题，错误的日期才是。</span>
          </li>
          <li>
            If an order is already shipped or cancelled, select the right option in Order status and
            add a note in Remarks.
            <br />
            <span className="cn">如订单已发运或已取消，请在"订单状态"列选择相应选项并在备注中说明。</span>
          </li>
          <li>
            If an order is missing from your list, write it in the Remarks of the last line.
            <br />
            <span className="cn">如清单中缺少某订单，请在最后一行的备注中注明。</span>
          </li>
        </ul>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 16, flexWrap: 'wrap' }}>
        <div style={{ flexGrow: 1, fontSize: 12.5, lineHeight: 1.6, color: 'var(--ink-3)' }}>
          Your answers are saved as you type.
          <br />
          填写内容将自动保存。
        </div>
        <Link href="/ordenes" className="boton boton-primario" style={{ height: 50 }}>
          Open my orders　开始填写
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M5 12h13" />
            <path d="m12 5 7 7-7 7" />
          </svg>
        </Link>
      </div>
    </main>
  );
}

import { redirect } from 'next/navigation';
import { sesionActual } from '@/lib/sesion';
import { resumenPorProveedor, actividadReciente, fechasMovidas } from '@/lib/queries';

export const dynamic = 'force-dynamic';

const ROTULOS = {
  cantidad: 'cantidad',
  pago_recibido: 'respuesta de pago',
  fecha_pago: 'fecha de pago',
  fecha_listo: 'fecha de entrega',
  estado_orden: 'estado',
  observaciones: 'observaciones',
};

function momento(valor) {
  if (!valor) return '—';
  const fecha = valor instanceof Date ? valor : new Date(valor);
  if (Number.isNaN(fecha.getTime())) return '—';
  const p = (n) => String(n).padStart(2, '0');
  return `${fecha.getFullYear()}-${p(fecha.getMonth() + 1)}-${p(fecha.getDate())} ${p(fecha.getHours())}:${p(fecha.getMinutes())}`;
}

function diasEntre(desde, hasta) {
  const a = new Date(desde);
  const b = new Date(hasta);
  return Math.round((b - a) / 86_400_000);
}

export default async function Panel() {
  const sesion = await sesionActual();
  if (!sesion) redirect('/login');
  if (sesion.rol !== 'admin') redirect('/ordenes');

  let proveedores = [];
  let actividad = [];
  let movidas = [];
  let falloEsquema = false;

  try {
    [proveedores, actividad, movidas] = await Promise.all([
      resumenPorProveedor(),
      actividadReciente(10),
      fechasMovidas(6),
    ]);
  } catch (error) {
    if (error?.code === '42P01') falloEsquema = true;
    else throw error;
  }

  const totalLineas = proveedores.reduce((suma, p) => suma + p.lineas, 0);
  const totalRespondidas = proveedores.reduce((suma, p) => suma + p.respondidas, 0);
  const sinResponder = proveedores.filter((p) => p.respondidas === 0).length;
  const pctGlobal = totalLineas === 0 ? 0 : Math.round((totalRespondidas / totalLineas) * 100);
  const nuncaEntraron = proveedores.filter((p) => !p.ultimo_ingreso).map((p) => p.proveedor);

  return (
    <main className="pagina">
      <div className="encabezado">
        <div className="crece">
          <div className="kicker">Daytona · Importaciones</div>
          <h1 className="titulo">Estado de órdenes en producción</h1>
        </div>
        <div className="acciones">
          <form action="/api/logout" method="post">
            <button type="submit" className="boton boton-neutro" style={{ height: 44 }}>
              Salir
            </button>
          </form>
        </div>
      </div>

      {falloEsquema ? (
        <div className="tarjeta vacio">
          <h2>Falta preparar la base de datos</h2>
          <p>
            El esquema <code>portal</code> todavía no existe. Corre <code>npm run db:init</code> y
            recarga.
          </p>
        </div>
      ) : (
        <>
          <div className="kpis">
            <div className="tarjeta kpi">
              <div className="n">{proveedores.length}</div>
              <div className="r">Proveedores con órdenes en producción</div>
            </div>
            <div className="tarjeta kpi">
              <div className="n">{totalLineas}</div>
              <div className="r">Líneas de orden a confirmar</div>
            </div>
            <div className="tarjeta kpi">
              <div className="fila-n">
                <div className="n verde">{totalRespondidas}</div>
                <div className="de">/ {totalLineas}</div>
              </div>
              <div className="r">Líneas respondidas · {pctGlobal}%</div>
            </div>
            <div className="tarjeta kpi">
              <div className="fila-n">
                <div className="n ambar">{sinResponder}</div>
                <div className="de">/ {proveedores.length}</div>
              </div>
              <div className="r">Proveedores sin responder</div>
            </div>
          </div>

          <div className="panel-cuerpo">
            <div className="tarjeta panel-tabla">
              <div className="panel-cab">
                <div>Proveedor</div>
                <div className="derecha">Líneas</div>
                <div className="derecha">Resp.</div>
                <div>Avance</div>
                <div>Última respuesta</div>
                <div>Estado</div>
              </div>

              {proveedores.map((p) => {
                const pct = p.lineas === 0 ? 0 : Math.round((p.respondidas / p.lineas) * 100);
                const clase = pct === 100 ? 'completo' : pct > 0 ? 'proceso' : 'sin';
                const rotulo = pct === 100 ? 'Completo' : pct > 0 ? 'En proceso' : 'Sin responder';
                const color = pct === 100 ? 'var(--green)' : 'var(--amber-dot)';
                return (
                  <div className="panel-fila" key={p.proveedor}>
                    <div className="prov">{p.proveedor}</div>
                    <div className="num derecha">{p.lineas}</div>
                    <div className="num fuerte derecha">{p.respondidas}</div>
                    <div>
                      <div className="mini-riel">
                        <span style={{ width: `${pct}%`, background: color }} />
                      </div>
                    </div>
                    <div className="fecha">{momento(p.ultima_respuesta)}</div>
                    <div>
                      <span className={`pastilla ${clase}`}>{rotulo}</span>
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="panel-lado">
              <div className="tarjeta lado-caja">
                <h3>
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--red)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M12 9v4" />
                    <path d="M12 17h.01" />
                    <path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" />
                  </svg>
                  Requiere atención
                </h3>

                <div className="lista-alertas">
                  {movidas.map((m, i) => {
                    const dias = diasEntre(m.valor_anterior, m.valor_nuevo);
                    return (
                      <div className={`alerta ${dias > 0 ? 'roja' : ''}`} key={`${m.id_importacion}-${i}`}>
                        <div className="ref">{m.id_importacion}</div>
                        <div className="txt">
                          Fecha de entrega movida{' '}
                          <strong style={{ color: dias > 0 ? 'var(--red)' : 'var(--green)' }}>
                            {dias > 0 ? `+${dias}` : dias} días
                          </strong>
                          , de {m.valor_anterior} a {m.valor_nuevo}
                        </div>
                      </div>
                    );
                  })}

                  {nuncaEntraron.length > 0 ? (
                    <div className="alerta">
                      <div className="ref">{nuncaEntraron.slice(0, 3).join(' · ')}</div>
                      <div className="txt">
                        {nuncaEntraron.length === 1
                          ? 'Nunca ha ingresado al portal'
                          : `${nuncaEntraron.length} proveedores nunca han ingresado al portal`}
                      </div>
                    </div>
                  ) : null}

                  {movidas.length === 0 && nuncaEntraron.length === 0 ? (
                    <div className="txt" style={{ fontSize: 12.5, color: 'var(--ink-3)' }}>
                      Nada pendiente por ahora.
                    </div>
                  ) : null}
                </div>
              </div>

              <div className="tarjeta lado-caja">
                <h3>Actividad reciente</h3>
                <div className="lista-alertas">
                  {actividad.length === 0 ? (
                    <div style={{ fontSize: 12.5, color: 'var(--ink-3)' }}>
                      Todavía no hay movimientos.
                    </div>
                  ) : (
                    actividad.map((a, i) => (
                      <div className="evento" key={i}>
                        <div className={`bolita ${a.valor_anterior === null ? 'verde' : ''}`} />
                        <div style={{ flexGrow: 1, minWidth: 0 }}>
                          <div className="txt">
                            <strong>{a.proveedor}</strong> · {ROTULOS[a.campo] ?? a.campo} de{' '}
                            {a.id_importacion}
                            {a.valor_anterior
                              ? ` : ${a.valor_anterior} → ${a.valor_nuevo ?? '—'}`
                              : ` : ${a.valor_nuevo ?? '—'}`}
                          </div>
                          <div className="cuando">
                            {momento(a.cuando)}
                            {a.usuario ? ` · ${a.usuario}` : ''}
                          </div>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          </div>
        </>
      )}
    </main>
  );
}

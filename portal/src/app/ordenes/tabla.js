'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';

const ESTADOS = ['NOT STARTED', 'IN PRODUCTION', 'READY', 'SHIPPED', 'ON HOLD', 'CANCELLED'];

/** Valor del filtro para las lineas que todavia no tienen Status. */
const SIN_ESTADO = '__sin__';

const CAMPOS = ['cantidad', 'pago_recibido', 'fecha_pago', 'fecha_listo', 'estado_orden', 'observaciones'];

// La linea se identifica por el codigo del producto, igual que en la base.
// Con la descripcion no alcanza: el mismo codigo viene escrito distinto segun
// la empresa del maestro, y dos variantes del mismo nombre chocaban entre si.
const claveDe = (fila) => `${fila.id_importacion}||${fila.codigo}`;
const texto = (valor) => (valor === null || valor === undefined ? '' : String(valor));

/** Una línea cuenta como completa con cantidad, respuesta de pago y fecha de listo. */
const estaCompleta = (fila) =>
  texto(fila.cantidad) !== '' && texto(fila.pago_recibido) !== '' && texto(fila.fecha_listo) !== '';

const cambio = (fila, original) => CAMPOS.some((c) => texto(fila[c]) !== texto(original[c]));

/** Fecha y hora del ultimo cambio de esa linea, en formato YYYY-MM-DD HH:MM. */
function momento(valor) {
  if (!valor) return null;
  const f = new Date(valor);
  if (Number.isNaN(f.getTime())) return null;
  const p = (n) => String(n).padStart(2, '0');
  return `${f.getFullYear()}-${p(f.getMonth() + 1)}-${p(f.getDate())} ${p(f.getHours())}:${p(f.getMinutes())}`;
}

function Palomita() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="var(--green)" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
      <path d="m4 13 5 5L20 6" />
    </svg>
  );
}

export default function Tabla({ filasIniciales, proveedor }) {
  const [filas, setFilas] = useState(filasIniciales);
  const [originales, setOriginales] = useState(() =>
    Object.fromEntries(filasIniciales.map((f) => [claveDe(f), { ...f }]))
  );
  const [autor, setAutor] = useState('');
  const [errores, setErrores] = useState({});
  const [estado, setEstado] = useState({ tipo: 'listo', texto: '' });
  const [guardando, setGuardando] = useState(false);
  // '' = todas. SIN_ESTADO = las que todavia no tienen Status.
  const [filtro, setFiltro] = useState('');

  useEffect(() => {
    try {
      const guardado = window.localStorage.getItem(`portal_autor_${proveedor}`);
      if (guardado) setAutor(guardado);
    } catch {
      /* navegador sin almacenamiento */
    }
  }, [proveedor]);

  const cambiarAutor = (valor) => {
    setAutor(valor);
    try {
      window.localStorage.setItem(`portal_autor_${proveedor}`, valor);
    } catch {
      /* sin almacenamiento */
    }
  };

  const sucias = useMemo(
    () => filas.filter((f) => cambio(f, originales[claveDe(f)] ?? {})),
    [filas, originales]
  );

  // Avisa si intenta cerrar la pestaña con cambios sin guardar.
  useEffect(() => {
    if (sucias.length === 0) return undefined;
    const avisar = (evento) => {
      evento.preventDefault();
      evento.returnValue = '';
    };
    window.addEventListener('beforeunload', avisar);
    return () => window.removeEventListener('beforeunload', avisar);
  }, [sucias.length]);

  const editar = (clave, campo, valor) => {
    setFilas((previas) =>
      previas.map((f) => (claveDe(f) === clave ? { ...f, [campo]: valor } : f))
    );
    setErrores((previos) => {
      if (!previos[clave]?.[campo]) return previos;
      const delFila = { ...previos[clave] };
      delete delFila[campo];
      return { ...previos, [clave]: delFila };
    });
  };

  const guardar = useCallback(async () => {
    if (sucias.length === 0 || guardando) return;
    setGuardando(true);
    setEstado({ tipo: 'guardando', texto: 'Saving…　保存中…' });

    try {
      const respuesta = await fetch('/api/respuestas', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          actualizado_por: autor,
          lineas: sucias.map((f) => ({
            id_importacion: f.id_importacion,
            codigo: f.codigo,
            campos: Object.fromEntries(CAMPOS.map((c) => [c, texto(f[c])])),
          })),
        }),
      });
      const datos = await respuesta.json();

      if (!respuesta.ok) {
        setErrores(datos.errores ?? {});
        setEstado({ tipo: 'fallo', texto: datos.error ?? 'No se pudo guardar' });
        setGuardando(false);
        return;
      }

      // El servidor devuelve la fila final: puede haber limpiado la fecha de
      // pago si la respuesta fue NO.
      setFilas((previas) =>
        previas.map((f) => {
          const devuelta = datos.filas[claveDe(f)];
          return devuelta ? { ...f, ...devuelta } : f;
        })
      );
      setOriginales((previos) => {
        const siguiente = { ...previos };
        for (const f of sucias) {
          const clave = claveDe(f);
          siguiente[clave] = { ...f, ...(datos.filas[clave] ?? {}) };
        }
        return siguiente;
      });
      setErrores({});

      const hora = new Date().toLocaleTimeString('es-EC', { hour: '2-digit', minute: '2-digit' });
      setEstado({
        tipo: 'guardado',
        texto: `${datos.guardadas} ${datos.guardadas === 1 ? 'línea guardada' : 'líneas guardadas'} · ${hora}　已保存`,
      });
    } catch {
      setEstado({ tipo: 'fallo', texto: 'Sin conexión　网络中断' });
    } finally {
      setGuardando(false);
    }
  }, [sucias, autor, guardando]);

  const total = filas.length;
  const completas = useMemo(() => filas.filter(estaCompleta).length, [filas]);
  const porcentaje = total === 0 ? 0 : Math.round((completas / total) * 100);

  // El filtro es solo de pantalla: los contadores, las lineas sin guardar y
  // el boton Save siguen mirando todas las filas. Una linea que el proveedor
  // edito y despues escondio con el filtro igual se guarda.
  const visibles = useMemo(() => {
    if (filtro === '') return filas;
    if (filtro === SIN_ESTADO) return filas.filter((f) => texto(f.estado_orden) === '');
    return filas.filter((f) => texto(f.estado_orden) === filtro);
  }, [filas, filtro]);

  // El numero de linea es el de la lista completa, para que no se renumere
  // al filtrar.
  const numeroDe = useMemo(() => {
    const mapa = {};
    filas.forEach((f, i) => {
      mapa[claveDe(f)] = i + 1;
    });
    return mapa;
  }, [filas]);

  return (
    <>
      <div className="tarjeta barra-avance">
        <div className="quien">
          <label className="etiqueta" htmlFor="autor">
            Completed by　填表人
          </label>
          <input
            id="autor"
            className="campo"
            type="text"
            value={autor}
            placeholder="Your name"
            onChange={(e) => cambiarAutor(e.target.value)}
          />
        </div>

        <div className="quien filtro-estado">
          <label className="etiqueta" htmlFor="filtro-estado">
            Filter by status　按状态筛选
          </label>
          <select
            id="filtro-estado"
            className="campo"
            value={filtro}
            onChange={(e) => setFiltro(e.target.value)}
          >
            <option value="">All statuses　全部</option>
            <option value={SIN_ESTADO}>— No status　未填写</option>
            {ESTADOS.map((estadoOrden) => (
              <option key={estadoOrden} value={estadoOrden}>
                {estadoOrden}
              </option>
            ))}
          </select>
          {filtro === '' ? null : (
            <span className="filtro-nota">
              Showing {visibles.length} of {total}　显示 {visibles.length} / {total}
            </span>
          )}
        </div>

        <div className="espacio" />

        <div className="contadores">
          <div className="contador">
            <div className="n">{total}</div>
            <div className="r">Total lines　总行数</div>
          </div>
          <div className="contador">
            <div className="n verde">{completas}</div>
            <div className="r">Completed　已填写</div>
          </div>
          <div className="contador">
            <div className="n ambar">{total - completas}</div>
            <div className="r">Pending　待填写</div>
          </div>
          <div className="riel">
            <div className="pista">
              <div className="relleno" style={{ width: `${porcentaje}%` }} />
            </div>
            <div className="texto">{porcentaje}% complete　已完成</div>
          </div>
        </div>
      </div>

      <div className="tabla">
        <div className="tabla-cab">
          <div>#<span className="cn">序号</span></div>
          <div>Proforma<span className="cn">形式发票号</span></div>
          <div>Importación<span className="cn">内部编号</span></div>
          <div>Descripción<span className="cn">车型</span></div>
          <div className="editable">1. Qty<span className="cn">数量</span></div>
          <div className="editable">2. Paid?<span className="cn">是否到账</span></div>
          <div className="editable">3. Paid date<span className="cn">到账日期</span></div>
          <div className="editable">4. Ready date<span className="cn">预计备货完成</span></div>
          <div className="editable">5. Status<span className="cn">订单状态</span></div>
          <div className="editable">6. Remarks<span className="cn">备注</span></div>
        </div>

        {visibles.map((fila) => {
          const clave = claveDe(fila);
          const completa = estaCompleta(fila);
          const sinGuardar = cambio(fila, originales[clave] ?? {});
          const errorDe = errores[clave] ?? {};

          return (
            <div className={`fila ${completa ? 'lista' : ''} ${sinGuardar ? 'sucia' : ''}`} key={clave}>
              <div className="celda-ro primera">
                {sinGuardar ? (
                  <span className="punto editado" title="Sin guardar" />
                ) : completa ? (
                  <Palomita />
                ) : (
                  <span className="punto" />
                )}
                <span className="n">{numeroDe[clave]}</span>
              </div>
              <div className="celda-ro">
                <span className="mono">{fila.numero_proforma ?? '—'}</span>
              </div>
              <div className="celda-ro columna">
                <span className="mono">{fila.id_importacion}</span>
                {momento(fila.actualizado_en) ? (
                  <span className="actualizado" title={`Actualizado por ${fila.actualizado_por ?? '—'}`}>
                    {momento(fila.actualizado_en)}
                  </span>
                ) : null}
              </div>
              <div className="celda-ro ultima">
                <span className="desc">{fila.descripcion}</span>
              </div>

              <div className="celda" data-rot="1. Qty 数量">
                <input
                  className={`campo-tabla numero ${errorDe.cantidad ? 'invalido' : ''}`}
                  type="text"
                  inputMode="numeric"
                  aria-label={`Quantity for ${fila.id_importacion}`}
                  value={texto(fila.cantidad)}
                  onChange={(e) => editar(clave, 'cantidad', e.target.value)}
                />
              </div>

              <div className="celda" data-rot="2. Payment received? 是否到账">
                <select
                  className={`campo-tabla ${errorDe.pago_recibido ? 'invalido' : ''}`}
                  aria-label={`Payment received for ${fila.id_importacion}`}
                  value={texto(fila.pago_recibido)}
                  onChange={(e) => editar(clave, 'pago_recibido', e.target.value)}
                >
                  <option value="">—</option>
                  <option value="YES">YES</option>
                  <option value="NO">NO</option>
                </select>
              </div>

              <div className="celda" data-rot="3. Payment received date 到账日期">
                <input
                  className={`campo-tabla fecha ${errorDe.fecha_pago ? 'invalido' : ''}`}
                  type="date"
                  min="2024-01-01"
                  aria-label={`Payment date for ${fila.id_importacion}`}
                  disabled={fila.pago_recibido === 'NO'}
                  value={texto(fila.fecha_pago)}
                  onChange={(e) => editar(clave, 'fecha_pago', e.target.value)}
                />
              </div>

              <div className="celda" data-rot="4. Estimated ready date 预计备货完成日期">
                <input
                  className={`campo-tabla fecha clave ${errorDe.fecha_listo ? 'invalido' : ''}`}
                  type="date"
                  min="2024-01-01"
                  aria-label={`Estimated ready date for ${fila.id_importacion}`}
                  value={texto(fila.fecha_listo)}
                  onChange={(e) => editar(clave, 'fecha_listo', e.target.value)}
                />
              </div>

              <div className="celda" data-rot="5. Order status 订单状态">
                <select
                  className={`campo-tabla estado ${errorDe.estado_orden ? 'invalido' : ''}`}
                  aria-label={`Order status for ${fila.id_importacion}`}
                  value={texto(fila.estado_orden)}
                  onChange={(e) => editar(clave, 'estado_orden', e.target.value)}
                >
                  <option value="">—</option>
                  {ESTADOS.map((estadoOrden) => (
                    <option key={estadoOrden} value={estadoOrden}>
                      {estadoOrden}
                    </option>
                  ))}
                </select>
              </div>

              <div className="celda" data-rot="6. Remarks 备注">
                <input
                  className={`campo-tabla ${errorDe.observaciones ? 'invalido' : ''}`}
                  type="text"
                  aria-label={`Remarks for ${fila.id_importacion}`}
                  placeholder="—"
                  value={texto(fila.observaciones)}
                  onChange={(e) => editar(clave, 'observaciones', e.target.value)}
                />
              </div>

              {Object.values(errorDe).filter(Boolean).length > 0 ? (
                <div className="celda error-fila" data-rot="">
                  {Object.values(errorDe).filter(Boolean).join(' · ')}
                </div>
              ) : null}
            </div>
          );
        })}

        {visibles.length === 0 ? (
          <div className="sin-resultados">No lines with that status　没有符合该状态的行</div>
        ) : null}
      </div>

      <div className="barra-guardar">
        <div className="leyendas">
          <span className="leyenda">
            <span className="muestra gris" />
            Filled by Daytona　由 Daytona 填写
          </span>
          <span className="leyenda">
            <span className="muestra amarilla" />
            The date we need most　最关键的日期
          </span>
          <span className="leyenda">
            <Palomita />
            Line complete　该行已完成
          </span>
        </div>

        <div className={`guardado ${estado.tipo === 'guardado' ? 'activo' : ''} ${estado.tipo === 'fallo' ? 'fallo' : ''}`}>
          {estado.texto}
        </div>

        <button
          type="button"
          className="boton boton-primario"
          onClick={guardar}
          disabled={sucias.length === 0 || guardando}
        >
          {guardando
            ? 'Saving…　保存中…'
            : sucias.length === 0
              ? 'Saved　已保存'
              : `Save ${sucias.length} ${sucias.length === 1 ? 'line' : 'lines'}　保存 ${sucias.length} 行`}
        </button>
      </div>
    </>
  );
}

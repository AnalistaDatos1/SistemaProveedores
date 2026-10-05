'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';

const MINIMO = 6;

export default function Formulario({ obligatorio }) {
  const router = useRouter();
  const [actual, setActual] = useState('');
  const [nueva, setNueva] = useState('');
  const [confirmacion, setConfirmacion] = useState('');
  const [error, setError] = useState(null);
  const [enviando, setEnviando] = useState(false);

  const corta = nueva !== '' && nueva.length < MINIMO;
  const distintas = confirmacion !== '' && nueva !== confirmacion;
  const puedeEnviar =
    actual !== '' && nueva.length >= MINIMO && nueva === confirmacion && !enviando;

  async function enviar(evento) {
    evento.preventDefault();
    setError(null);
    setEnviando(true);
    try {
      const respuesta = await fetch('/api/clave', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ actual, nueva, confirmacion }),
      });
      const datos = await respuesta.json();
      if (!respuesta.ok) {
        setError(datos.error ?? 'No pudimos guardar la clave.');
        setEnviando(false);
        return;
      }
      router.push(datos.destino);
      router.refresh();
    } catch {
      setError('No pudimos conectar con el servidor. / 无法连接服务器。');
      setEnviando(false);
    }
  }

  return (
    <form onSubmit={enviar}>
      <div className="login-campos">
        <div className="login-campo">
          <label className="etiqueta" htmlFor="actual">
            Current password <span className="cn">/ 当前密码</span>
          </label>
          <input
            id="actual"
            className="campo"
            type="password"
            autoComplete="current-password"
            required
            value={actual}
            onChange={(e) => setActual(e.target.value)}
          />
          {obligatorio ? (
            <div className="pista">
              It is your own supplier name / 即贵司名称
            </div>
          ) : null}
        </div>

        <div className="login-campo">
          <label className="etiqueta" htmlFor="nueva">
            New password <span className="cn">/ 新密码</span>
          </label>
          <input
            id="nueva"
            className={`campo ${corta ? 'invalido' : ''}`}
            type="password"
            autoComplete="new-password"
            required
            value={nueva}
            onChange={(e) => setNueva(e.target.value)}
          />
          <div className="pista">
            At least {MINIMO} characters, and not your company name / 至少 {MINIMO} 位，且不能与贵司名称相同
          </div>
        </div>

        <div className="login-campo">
          <label className="etiqueta" htmlFor="confirmacion">
            Repeat new password <span className="cn">/ 确认新密码</span>
          </label>
          <input
            id="confirmacion"
            className={`campo ${distintas ? 'invalido' : ''}`}
            type="password"
            autoComplete="new-password"
            required
            value={confirmacion}
            onChange={(e) => setConfirmacion(e.target.value)}
          />
          {distintas ? (
            <div className="pista pista-error">
              The two passwords do not match / 两次输入的密码不一致
            </div>
          ) : null}
        </div>

        <button
          type="submit"
          className="boton boton-primario"
          style={{ height: 50, marginTop: 6 }}
          disabled={!puedeEnviar}
        >
          {enviando ? 'Saving…　保存中…' : 'Save password　保存密码'}
        </button>
      </div>

      {error ? <div className="error-caja">{error}</div> : null}

      {obligatorio ? null : (
        <div className="volver">
          <Link href="/ordenes">← Back to orders　返回订单</Link>
        </div>
      )}
    </form>
  );
}

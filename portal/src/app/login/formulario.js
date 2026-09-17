'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';

export default function Formulario() {
  const router = useRouter();
  const [proveedor, setProveedor] = useState('');
  const [clave, setClave] = useState('');
  const [error, setError] = useState(null);
  const [enviando, setEnviando] = useState(false);

  async function enviar(evento) {
    evento.preventDefault();
    setError(null);
    setEnviando(true);
    try {
      const respuesta = await fetch('/api/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ proveedor, clave }),
      });
      const datos = await respuesta.json();
      if (!respuesta.ok) {
        setError(datos.error ?? 'No pudimos validar los datos.');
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
          <label className="etiqueta" htmlFor="proveedor">
            Supplier name <span className="cn">/ 供应商名称</span>
          </label>
          <input
            id="proveedor"
            name="proveedor"
            className="campo"
            type="text"
            autoComplete="username"
            autoCapitalize="characters"
            spellCheck={false}
            required
            value={proveedor}
            onChange={(e) => setProveedor(e.target.value)}
          />
          <div className="pista">
            Exactly as it appears on our purchase orders / 请输入与我司订单上完全一致的名称
          </div>
        </div>

        <div className="login-campo">
          <label className="etiqueta" htmlFor="clave">
            Password <span className="cn">/ 密码</span>
          </label>
          <input
            id="clave"
            name="clave"
            className="campo"
            type="password"
            autoComplete="current-password"
            required
            value={clave}
            onChange={(e) => setClave(e.target.value)}
          />
        </div>

        <button
          type="submit"
          className="boton boton-primario"
          style={{ height: 50, marginTop: 6 }}
          disabled={enviando}
        >
          {enviando ? 'Checking…　验证中…' : 'Sign in　登录'}
        </button>
      </div>

      {error ? <div className="error-caja">{error}</div> : null}

      <div className="aviso">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
          <rect x="3" y="11" width="18" height="11" rx="2" />
          <path d="M7 11V7a5 5 0 0 1 10 0v4" />
        </svg>
        <div>
          Your first password is your own supplier name.
          <br />
          首次登录密码即贵司名称。
        </div>
      </div>
    </form>
  );
}

import crypto from 'node:crypto';
import { cookies } from 'next/headers';
import { cargarEnv } from './env.js';

const NOMBRE_COOKIE = 'portal_sesion';
const DURACION_SEGUNDOS = 60 * 60 * 12;

function secreto() {
  cargarEnv();
  return process.env.SESSION_SECRET ?? 'portal-desarrollo-local-sin-secreto';
}

function firmar(cuerpo) {
  return crypto.createHmac('sha256', secreto()).update(cuerpo).digest('base64url');
}

export function crearToken(datos) {
  const cuerpo = Buffer.from(
    JSON.stringify({ ...datos, exp: Date.now() + DURACION_SEGUNDOS * 1000 })
  ).toString('base64url');
  return `${cuerpo}.${firmar(cuerpo)}`;
}

export function leerToken(token) {
  if (typeof token !== 'string' || !token.includes('.')) return null;
  const [cuerpo, firma] = token.split('.');
  const esperada = firmar(cuerpo);
  if (firma.length !== esperada.length) return null;
  if (!crypto.timingSafeEqual(Buffer.from(firma), Buffer.from(esperada))) return null;
  try {
    const datos = JSON.parse(Buffer.from(cuerpo, 'base64url').toString('utf8'));
    if (typeof datos.exp !== 'number' || datos.exp < Date.now()) return null;
    return datos;
  } catch {
    return null;
  }
}

export async function sesionActual() {
  const almacen = await cookies();
  return leerToken(almacen.get(NOMBRE_COOKIE)?.value);
}

export async function abrirSesion(datos) {
  const almacen = await cookies();
  almacen.set(NOMBRE_COOKIE, crearToken(datos), {
    httpOnly: true,
    sameSite: 'lax',
    path: '/',
    maxAge: DURACION_SEGUNDOS,
    // Solo exige HTTPS si la variable COOKIE_SECURE=true. Sin HTTPS, el
    // navegador descarta una cookie secure y el login nunca se mantiene.
    secure: process.env.COOKIE_SECURE === 'true',
  });
}

export async function cerrarSesion() {
  const almacen = await cookies();
  almacen.delete(NOMBRE_COOKIE);
}

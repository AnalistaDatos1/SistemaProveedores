import crypto from 'node:crypto';

/**
 * scrypt viene en Node, no hace falta bcrypt. El formato guardado es
 * scrypt$<sal>$<derivada> para poder cambiar de algoritmo mas adelante sin
 * invalidar lo que ya esta en la tabla.
 */
export function hashClave(clave) {
  const sal = crypto.randomBytes(16).toString('hex');
  const derivada = crypto.scryptSync(clave, sal, 64).toString('hex');
  return `scrypt$${sal}$${derivada}`;
}

export function verificarClave(clave, guardado) {
  if (typeof guardado !== 'string' || !guardado.startsWith('scrypt$')) return false;
  const [, sal, esperado] = guardado.split('$');
  if (!sal || !esperado) return false;
  const derivada = crypto.scryptSync(clave, sal, 64).toString('hex');
  const a = Buffer.from(derivada, 'hex');
  const b = Buffer.from(esperado, 'hex');
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

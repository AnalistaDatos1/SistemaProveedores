import pg from 'pg';
import { cargarEnv, requerido } from './env.js';

cargarEnv();

// Postgres devuelve DATE como string 'YYYY-MM-DD' en vez de un Date de JS.
// Asi la fecha no se corre un dia por zona horaria al viajar al navegador.
pg.types.setTypeParser(1082, (valor) => valor);
// NUMERIC como number, no como string.
pg.types.setTypeParser(1700, (valor) => (valor === null ? null : Number(valor)));

/**
 * En desarrollo Next.js recarga los modulos en cada cambio. Sin este cache
 * global se abriria un pool nuevo por recarga hasta agotar las conexiones
 * del servidor.
 */
function crearPool() {
  return new pg.Pool({
    host: requerido('DB_HOST'),
    port: Number(process.env.DB_PORT ?? 5432),
    database: requerido('DB_NAME'),
    user: requerido('DB_USER'),
    password: requerido('DB_PASSWORD'),
    max: 5,
    idleTimeoutMillis: 30_000,
    connectionTimeoutMillis: 10_000,
  });
}

const cache = globalThis;
export const pool = cache.__portalPool ?? (cache.__portalPool = crearPool());

export async function consultar(sql, parametros = []) {
  const { rows } = await pool.query(sql, parametros);
  return rows;
}

export async function enTransaccion(trabajo) {
  const cliente = await pool.connect();
  try {
    await cliente.query('BEGIN');
    const resultado = await trabajo(cliente);
    await cliente.query('COMMIT');
    return resultado;
  } catch (error) {
    await cliente.query('ROLLBACK');
    throw error;
  } finally {
    cliente.release();
  }
}

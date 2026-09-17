import pg from 'pg';
import { cargarEnv, requerido } from './env.js';

cargarEnv();

// Postgres devuelve DATE como string 'YYYY-MM-DD' en vez de un Date de JS.
// Asi la fecha no se corre un dia por zona horaria al viajar al navegador.
pg.types.setTypeParser(1082, (valor) => valor);
// NUMERIC como number, no como string.
pg.types.setTypeParser(1700, (valor) => (valor === null ? null : Number(valor)));

/**
 * Dos formas de conectarse, para que el mismo codigo sirva en los dos lados:
 *
 * - DATABASE_URL, una cadena unica. Es lo que dan Neon y Vercel. Si esta
 *   definida, manda sobre todo lo demas.
 * - DB_HOST / DB_PORT / DB_NAME / DB_USER / DB_PASSWORD, que es como lo tiene
 *   el .env de la carpeta padre para la base local.
 *
 * En Vercel cada peticion es una funcion aparte, asi que el pool se deja
 * chico: muchas funciones abriendo 5 conexiones cada una saturan el servidor.
 * Con Neon hay que usar su cadena "pooled" (la que dice -pooler en el host).
 */
const EN_SERVERLESS = Boolean(process.env.VERCEL);

function crearPool() {
  const comun = {
    max: EN_SERVERLESS ? 1 : 5,
    idleTimeoutMillis: 30_000,
    connectionTimeoutMillis: 10_000,
  };

  const url = process.env.DATABASE_URL;
  if (url) {
    return new pg.Pool({
      connectionString: url,
      // Neon y la mayoria de Postgres en la nube exigen TLS.
      ssl: url.includes('sslmode=disable') ? false : { rejectUnauthorized: false },
      ...comun,
    });
  }

  return new pg.Pool({
    host: requerido('DB_HOST'),
    port: Number(process.env.DB_PORT ?? 5432),
    database: requerido('DB_NAME'),
    user: requerido('DB_USER'),
    password: requerido('DB_PASSWORD'),
    ...comun,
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

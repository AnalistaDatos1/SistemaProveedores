import path from 'node:path';
import { config } from 'dotenv';

let cargado = false;

/**
 * Reutiliza el .env que ya existe en la carpeta padre (el mismo que usan
 * db.py y auth.py) para no tener las credenciales del DWH duplicadas en dos
 * archivos.
 *
 * dotenv no pisa variables que ya existan, por eso .env.local se carga
 * primero: lo que este ahi gana sobre el .env compartido.
 */
export function cargarEnv() {
  if (cargado) return;
  config({ path: path.join(process.cwd(), '.env.local') });
  config({ path: path.join(process.cwd(), '..', '.env') });
  cargado = true;
}

export function requerido(nombre) {
  cargarEnv();
  const valor = process.env[nombre];
  if (!valor) {
    throw new Error(
      `Falta la variable ${nombre}. Revisa el .env de la carpeta Proveedores o el .env.local de portal.`
    );
  }
  return valor;
}

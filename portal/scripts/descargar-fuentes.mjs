/**
 * Baja las fuentes de Google y las deja servidas por el propio portal.
 *
 *     node scripts/descargar-fuentes.mjs
 *
 * Por que: Google esta bloqueado en China continental, y los 27 proveedores
 * que usan este portal estan ahi. Si la hoja de estilos viene de
 * fonts.googleapis.com, el navegador se queda esperando hasta que la peticion
 * expira y recien entonces dibuja con fuentes del sistema. Sirviendolas desde
 * el mismo dominio el problema desaparece y ademas carga mas rapido.
 *
 * El CSS que devuelve Google depende del User-Agent: con uno moderno entrega
 * woff2 partido por unicode-range, que es justo lo que queremos. Noto Sans SC
 * son miles de ideogramas, asi que viene en ~100 pedazos y el navegador baja
 * solo los que la pagina necesita.
 *
 * Volver a correrlo es seguro: reescribe todo desde cero.
 */
import { mkdir, writeFile, rm } from 'node:fs/promises';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const AQUI = dirname(fileURLToPath(import.meta.url));
const DESTINO = join(AQUI, '..', 'public', 'fuentes');

const CSS_GOOGLE =
  'https://fonts.googleapis.com/css2' +
  '?family=Archivo:wght@500;600;700' +
  '&family=IBM+Plex+Mono:wght@400;500' +
  '&family=IBM+Plex+Sans:wght@400;500;600' +
  '&family=Noto+Sans+SC:wght@400;500' +
  '&display=swap';

// Un Chrome reciente. Con el UA por defecto de fetch, Google devuelve ttf.
const UA =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 ' +
  '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';

const nombreLocal = (url) => url.split('/').slice(-3).join('-');

async function principal() {
  await rm(DESTINO, { recursive: true, force: true });
  await mkdir(DESTINO, { recursive: true });

  const respuesta = await fetch(CSS_GOOGLE, { headers: { 'User-Agent': UA } });
  if (!respuesta.ok) throw new Error(`Google respondio ${respuesta.status}`);
  let css = await respuesta.text();

  const urls = [...new Set([...css.matchAll(/url\((https:\/\/[^)]+)\)/g)].map((m) => m[1]))];
  if (urls.length === 0) throw new Error('El CSS no trajo ninguna URL de fuente');
  console.log(`${urls.length} archivo(s) de fuente por bajar`);

  let bytes = 0;
  // De a 12 para no abrir 200 conexiones de golpe.
  for (let i = 0; i < urls.length; i += 12) {
    await Promise.all(
      urls.slice(i, i + 12).map(async (url) => {
        const r = await fetch(url, { headers: { 'User-Agent': UA } });
        if (!r.ok) throw new Error(`${url} respondio ${r.status}`);
        const datos = Buffer.from(await r.arrayBuffer());
        bytes += datos.length;
        await writeFile(join(DESTINO, nombreLocal(url)), datos);
      })
    );
    process.stdout.write(`\r  ${Math.min(i + 12, urls.length)}/${urls.length}`);
  }
  console.log();

  for (const url of urls) css = css.replaceAll(url, `/fuentes/${nombreLocal(url)}`);

  await writeFile(
    join(DESTINO, 'fuentes.css'),
    '/* Generado por scripts/descargar-fuentes.mjs. No editar a mano.\n' +
      '   Las fuentes se sirven desde este dominio porque Google esta\n' +
      '   bloqueado en China continental. */\n' +
      css
  );

  console.log(`listo: ${(bytes / 1024 / 1024).toFixed(1)} MB en public/fuentes/`);
}

principal().catch((error) => {
  console.error(`ERROR: ${error.message}`);
  process.exit(1);
});

# Portal de Proveedores — Daytona Motocicletas

Reemplaza el Excel mensual que se manda por correo. Cada proveedor entra,
ve **sus** órdenes en producción cargadas desde el DWH, y llena los seis
campos que antes llenaba en la hoja `ORDER STATUS`.

## Arrancar

```bash
npm install
npm run db:init     # crea el esquema portal y siembra los usuarios
npm run dev         # http://localhost:3100
```

## Cómo entrar

| Quién | Usuario | Clave |
|---|---|---|
| Un proveedor | Su nombre tal como está en el DWH, por ejemplo `SONLINK` | El mismo nombre: `SONLINK` |
| Daytona (panel interno) | `admin` | La que le puso `crear_admin.py` |
| Daytona (acceso de respaldo) | `daytona` | La que está en `.env.local` |

El usuario `admin` vive en la misma tabla que los proveedores, con
`rol = 'admin'`. Entra por la misma pantalla de login pero cae en `/panel`,
no pasa nunca por el cambio de clave obligatorio, y desde ahí puede abrir el
detalle de cualquier proveedor en modo lectura: ve lo mismo que ve el
proveedor en `/ordenes`, sin un solo campo editable. Se crea o se le cambia
la clave desde la carpeta padre:

```bash
python crear_admin.py              # crea 'admin'
python crear_admin.py NOMBRE CLAVE # otro admin, o cambiarle la clave
python crear_admin.py --ver        # los admins que existen
```

Escribe en Neon y en el DWH local a la vez, con el mismo hash, igual que
`resetear_clave.py`. La sincronización no lo toca: inserta con
`on conflict do nothing` y nunca escribe la columna `rol`.

El nombre no distingue mayúsculas ni espacios de más, así que
`sonlink`, `SONLINK` y `Son Link` llegan al mismo lugar. El nombre canónico
siempre sale del DWH, nunca de lo que escribió el usuario.

## Configuración

Las credenciales del DWH **no** se repiten acá: se leen del `.env` de la
carpeta padre, el mismo que ya usan `db.py` y `auth.py`. En `.env.local`
solo va lo propio del portal:

```
SESSION_SECRET=…       # firma la cookie de sesión
ADMIN_USER=daytona     # acceso al panel interno
ADMIN_PASSWORD=…
```

## Qué toca en la base

Nada de lo que ya existe. `dsa.tmp_imp_*` y `public.dim_*` se **leen** y
nada más, así que el ETL puede seguir recargándolas sin pisar lo que
escriben los proveedores.

Lo nuevo vive en el esquema `portal`:

| Tabla | Para qué |
|---|---|
| `portal.usuarios` | Un usuario por proveedor, con la clave hasheada (scrypt) |
| `portal.respuestas` | Lo que responde el proveedor, una fila por línea de orden |
| `portal.bitacora` | Quién cambió qué campo, de qué valor a cuál y cuándo |

`npm run db:init` se puede correr las veces que haga falta: el SQL usa
`if not exists` y la siembra usa `on conflict do nothing`, así que nunca
pisa una clave ya cambiada. Cuando entren proveedores nuevos al DWH,
`npm run db:usuarios` los agrega sin tocar el resto.

## Los selects

El portal nunca lee del DWH: solo de las tablas `dsa.por_*`. Quien lee el
DWH es `sincronizar.py`, que corre en la red de Daytona. Su `SQL_ORDENES` es
el select que define qué ve el proveedor.

**La línea se identifica por `codigo`, nunca por la descripción.**
`dim_productos` guarda el mismo `pr_codigo` una vez por empresa, y las copias
no siempre tienen la descripción escrita igual: un espacio de más, un punto
al final, `ARCTIC` contra `ARTIC`, `WOLF` contra `WOLF*`. Con la descripción
de llave cada variante entraba como una orden aparte y el proveedor veía la
misma moto dos veces en la misma importación. Eran 84 líneas donde debían ser
68.

De las descripciones posibles gana la del maestro de la empresa que hizo la
importación. El nombre no coincide entre las dos tablas — la importación dice
`ASSEMBLY MOTOS` y el maestro dice `ASSEMBLY` — así que el select lo traduce.
Si el código no está en el maestro de esa empresa, se toma la primera en
orden alfabético: cualquiera sirve, pero siempre la misma.

La descripción quedó como texto que se muestra, no como identidad, así que la
sincronización la refresca cuando en el maestro la corrigen.

Las bases que vienen de la versión anterior se pasan con
`python migrar_a_codigo.py` desde la carpeta padre: llena la columna, fusiona
los duplicados sin perder respuestas y cambia la llave primaria, en Neon y en
el DWH a la vez. Con `--ver` dice qué haría sin escribir nada.

## Estructura

```
src/
  lib/
    env.js        lee el .env de la carpeta padre
    db.js         pool de Postgres
    queries.js    los selects del DWH
    claves.js     hash y verificación de contraseñas (scrypt)
    sesion.js     cookie de sesión firmada
  app/
    login/        pantalla de acceso
    instrucciones/ la hoja INSTRUCTIONS del Excel
    ordenes/      la hoja ORDER STATUS: el detalle editable
    panel/        panel interno de Daytona
    api/          login, logout y guardado de respuestas
sql/init.sql      el esquema portal
scripts/init-db.mjs
```

## Pendiente antes de publicar

1. **La clave es igual al nombre.** Quien sepa que existe `SONLINK` entra
   como `SONLINK`. La columna `portal.usuarios.debe_cambiar` ya está y
   arranca en `true`: falta la pantalla que obliga a cambiarla al primer
   ingreso.
2. **Las fuentes vienen de Google Fonts**, que está bloqueado en China
   continental. Antes de publicar hay que servirlas desde el propio
   servidor.
3. **Botón de envío final.** Hoy todo se guarda al escribir; falta el acto
   explícito de "ya terminé" que le avise a Daytona.

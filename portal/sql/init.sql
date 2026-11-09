-- Portal de proveedores. Todo vive en el esquema dsa, con prefijo por_.
-- Ninguna tabla existente se modifica: dsa.tmp_imp_* y public.dim_* solo se leen.

-- Un usuario por proveedor. Se carga del select de proveedores.
create table if not exists dsa.por_usuarios_portal (
  proveedor       text primary key,
  clave_hash      text        not null,
  -- true mientras el proveedor siga con la clave inicial (su propio nombre).
  -- Mientras este en true el portal no lo deja pasar a las ordenes: lo manda
  -- a /clave. Lo apaga el propio proveedor al cambiarla, nadie mas.
  debe_cambiar    boolean     not null default true,
  activo          boolean     not null default true,
  creado_en       timestamptz not null default now(),
  ultimo_ingreso  timestamptz,
  -- Cuando cambio la clave por ultima vez. Solo para saber quien ya paso por
  -- ahi; el portal no lo usa para decidir nada.
  clave_cambiada_en timestamptz
);

-- Rol del usuario. 'proveedor' es todo el mundo; 'admin' es el usuario interno
-- de Daytona que entra al panel y puede ver el detalle de cualquier proveedor
-- sin editar nada. Lo crea crear_admin.py, nunca la sincronizacion.
alter table dsa.por_usuarios_portal
  add column if not exists rol text not null default 'proveedor';

do $$
begin
  alter table dsa.por_usuarios_portal
    add constraint por_usuarios_rol_chk check (rol in ('proveedor', 'admin'));
exception
  when duplicate_object then null;
end $$;

-- Para tablas que ya existian antes del cambio de clave obligatorio.
alter table dsa.por_usuarios_portal
  add column if not exists clave_cambiada_en timestamptz;

-- Las ordenes en produccion de TODOS los proveedores. Se carga del select de
-- ordenes, sin filtro. Al loguearse, la app lee de aqui filtrando por el
-- proveedor que entro.
--
-- Las primeras cuatro columnas vienen del select. Las demas las llena el
-- proveedor desde el portal.
create table if not exists dsa.por_ordenes_portal (
  proveedor        text not null,
  id_importacion   text not null,
  -- El codigo del producto en el DWH. Es lo que identifica la linea.
  --
  -- Antes la llave era la descripcion, y eso duplicaba lineas: dim_productos
  -- guarda el mismo pr_codigo una vez por empresa y varias copias tienen la
  -- descripcion escrita distinto (un espacio de mas, un punto al final,
  -- ARCTIC contra ARTIC). Cada variante entraba como una orden aparte y el
  -- proveedor veia la misma moto dos veces.
  codigo           text not null,
  -- Texto que se le muestra al proveedor, no parte de la identidad. La
  -- sincronizacion la refresca cuando el maestro cambia.
  descripcion      text not null,
  numero_proforma  text,

  -- 'IN PRODUCTION': la orden vino en el select del DWH. Es el unico valor
  -- que escribe la sincronizacion. Cuando la orden deja de venir en el
  -- select no se toca nada, se queda con lo que tenia.
  -- No confundir con estado_orden, que es lo que responde el proveedor
  -- (y que usa ese mismo vocabulario en ingles).
  estado_importacion text,

  cantidad         numeric,
  pago_recibido    text,
  fecha_pago       date,
  fecha_listo      date,
  estado_orden     text,
  observaciones    text,

  actualizado_por  text,
  actualizado_en   timestamptz,
  cargado_en       timestamptz not null default now(),

  primary key (proveedor, id_importacion, codigo),
  constraint por_ordenes_pago_chk
    check (pago_recibido is null or pago_recibido in ('YES', 'NO')),
  constraint por_ordenes_estado_chk
    check (estado_orden is null or estado_orden in
      ('NOT STARTED', 'IN PRODUCTION', 'READY', 'SHIPPED', 'ON HOLD', 'CANCELLED')),
  constraint por_ordenes_cantidad_chk
    check (cantidad is null or cantidad >= 0)
);

create index if not exists por_ordenes_proveedor_idx
  on dsa.por_ordenes_portal (proveedor, id_importacion);

-- Quien cambio que campo, de que valor a cual y cuando.
create table if not exists dsa.por_bitacora_portal (
  id              bigserial primary key,
  proveedor       text not null,
  id_importacion  text not null,
  -- El codigo identifica la linea; la descripcion se guarda igual porque la
  -- bitacora se lee a ojo y el codigo solo no dice nada.
  codigo          text,
  descripcion     text not null,
  campo           text not null,
  valor_anterior  text,
  valor_nuevo     text,
  usuario         text,
  cuando          timestamptz not null default now()
);

create index if not exists por_bitacora_cuando_idx
  on dsa.por_bitacora_portal (cuando desc);

create index if not exists por_bitacora_proveedor_idx
  on dsa.por_bitacora_portal (proveedor, cuando desc);

-- Para tablas que ya existian antes de que el estado se guardara.
alter table dsa.por_ordenes_portal
  add column if not exists estado_importacion text;

-- Para tablas anteriores a la llave por codigo. La columna entra vacia; quien
-- la llena y fusiona los duplicados es migrar_a_codigo.py. El cambio de llave
-- se hace solo cuando ya no queda ninguna fila sin codigo, para que este
-- archivo se pueda correr las veces que haga falta sin romper nada.
alter table dsa.por_ordenes_portal
  add column if not exists codigo text;

alter table dsa.por_bitacora_portal
  add column if not exists codigo text;

do $$
declare
  llave_vieja text;
begin
  -- La llave que todavia incluye la descripcion, si es que quedo alguna.
  select conname into llave_vieja
    from pg_constraint
   where conrelid = 'dsa.por_ordenes_portal'::regclass
     and contype = 'p'
     and pg_get_constraintdef(oid) like '%descripcion%';

  if llave_vieja is not null
     and not exists (select 1 from dsa.por_ordenes_portal where codigo is null)
  then
    execute format('alter table dsa.por_ordenes_portal drop constraint %I', llave_vieja);
    alter table dsa.por_ordenes_portal alter column codigo set not null;
    alter table dsa.por_ordenes_portal
      add primary key (proveedor, id_importacion, codigo);
  end if;
end $$;

create index if not exists por_ordenes_estado_imp_idx
  on dsa.por_ordenes_portal (estado_importacion);

import './globals.css';

export const metadata = {
  title: 'Portal de Proveedores · Daytona Motocicletas',
  description: 'Estado mensual de órdenes en producción',
};

export default function RootLayout({ children }) {
  return (
    <html lang="es">
      <head>
        {/*
          Las fuentes se sirven desde este mismo dominio, no desde Google.
          Google esta bloqueado en China continental y todos los proveedores
          que usan el portal estan ahi: con el CSS en fonts.googleapis.com el
          navegador espera a que la peticion expire antes de dibujar.
          Para actualizarlas: node scripts/descargar-fuentes.mjs
        */}
        <link rel="stylesheet" href="/fuentes/fuentes.css" />
      </head>
      <body>{children}</body>
    </html>
  );
}

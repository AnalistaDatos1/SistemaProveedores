import { redirect } from 'next/navigation';
import { sesionActual } from '@/lib/sesion';

export default async function Inicio() {
  const sesion = await sesionActual();
  if (!sesion) redirect('/login');
  if (sesion.rol === 'admin') redirect('/panel');
  redirect(sesion.debeCambiar ? '/clave' : '/ordenes');
}

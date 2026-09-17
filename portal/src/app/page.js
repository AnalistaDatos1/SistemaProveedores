import { redirect } from 'next/navigation';
import { sesionActual } from '@/lib/sesion';

export default async function Inicio() {
  const sesion = await sesionActual();
  if (!sesion) redirect('/login');
  redirect(sesion.rol === 'admin' ? '/panel' : '/ordenes');
}

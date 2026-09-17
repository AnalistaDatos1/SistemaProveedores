import { NextResponse } from 'next/server';
import { cerrarSesion } from '@/lib/sesion';

export async function POST(peticion) {
  await cerrarSesion();
  return NextResponse.redirect(new URL('/login', peticion.url), { status: 303 });
}

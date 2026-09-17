/** @type {import('next').NextConfig} */
const nextConfig = {
  // pg y dotenv son de Node: no deben empaquetarse para el runtime edge.
  serverExternalPackages: ['pg', 'dotenv'],
};

export default nextConfig;

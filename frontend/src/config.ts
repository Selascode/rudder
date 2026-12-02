/**
 * Préfixe de l'API. En développement, le proxy Vite redirige `/api` vers le backend
 * (http://localhost:8000) : même origine, donc ni CORS ni cookie tiers (voir README).
 */
export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? '/api'

import createClient from 'openapi-fetch'
import { API_BASE_URL } from '../config'
import { creerFetchAuthentifie } from './fetchAuthentifie'
import type { paths } from './schema'

/** Client typé d'après backend/openapi.json (npm run api:types). */
export const api = createClient<paths>({
  baseUrl: API_BASE_URL,
  credentials: 'include',
  fetch: creerFetchAuthentifie(),
})

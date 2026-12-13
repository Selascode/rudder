/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string
  readonly VITE_BACKOFFICE_API_URL?: string
  readonly VITE_FEEDBACK_BETA?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

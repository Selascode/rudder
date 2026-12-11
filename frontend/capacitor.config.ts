import type { CapacitorConfig } from '@capacitor/cli'

const serverUrl = process.env.CAPACITOR_SERVER_URL

const config: CapacitorConfig = {
  appId: 'fr.rudder.app',
  appName: 'Rudder',
  webDir: 'dist',
  server: {
    androidScheme: 'https',
    iosScheme: 'capacitor',
    ...(serverUrl ? { url: serverUrl, cleartext: serverUrl.startsWith('http://') } : {}),
  },
  plugins: {
    // Pile HTTP native iOS/Android : gère les cookies HttpOnly cross-origin sans blocage ITP/CORS.
    CapacitorHttp: {
      enabled: true,
    },
    StatusBar: {
      style: 'DARK',
      backgroundColor: '#17243A',
    },
    SplashScreen: {
      backgroundColor: '#17243A',
      launchAutoHide: true,
      showSpinner: false,
    },
  },
}

export default config

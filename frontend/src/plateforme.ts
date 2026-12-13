import { App } from '@capacitor/app'
import { Capacitor } from '@capacitor/core'
import { SplashScreen } from '@capacitor/splash-screen'
import { StatusBar, Style } from '@capacitor/status-bar'

export type Plateforme = 'web' | 'ios' | 'android'

/** Vrai uniquement à l'intérieur des apps iOS / Android empaquetées avec Capacitor. */
export function estAppNative(): boolean {
  return Capacitor.isNativePlatform()
}

/** Retourne « web », « ios » ou « android ». */
export function plateformeCourante(): Plateforme {
  const plateforme = Capacitor.getPlatform()
  if (plateforme === 'ios' || plateforme === 'android') return plateforme
  return 'web'
}

let initialisee = false

/**
 * Configure l'intégration native (barre de statut sombre #17243A, écran de démarrage,
 * bouton retour matériel Android). No-op sans effet sur le navigateur Web.
 */
export function initialiserAppNative(): void {
  if (initialisee || !estAppNative()) return
  initialisee = true

  void StatusBar.setStyle({ style: Style.Dark }).catch(() => undefined)
  if (plateformeCourante() === 'android') {
    void StatusBar.setBackgroundColor({ color: '#17243A' }).catch(() => undefined)
  }
  void SplashScreen.hide().catch(() => undefined)

  void App.addListener('backButton', ({ canGoBack }) => {
    if (canGoBack) {
      window.history.back()
    } else {
      void App.exitApp()
    }
  })
}

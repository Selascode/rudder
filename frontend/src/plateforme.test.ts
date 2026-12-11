import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Capacitor } from '@capacitor/core'
import { estAppNative, plateformeCourante } from './plateforme'

vi.mock('@capacitor/core', () => ({
  Capacitor: {
    isNativePlatform: vi.fn(),
    getPlatform: vi.fn(),
  },
}))

const mockEstNatif = vi.mocked(Capacitor.isNativePlatform)
const mockPlateforme = vi.mocked(Capacitor.getPlatform)

beforeEach(() => {
  mockEstNatif.mockReset()
  mockPlateforme.mockReset()
})

describe('plateforme', () => {
  it('retourne web quand Capacitor tourne dans un navigateur', () => {
    mockEstNatif.mockReturnValue(false)
    mockPlateforme.mockReturnValue('web')
    expect(estAppNative()).toBe(false)
    expect(plateformeCourante()).toBe('web')
  })

  it('reconnaît ios et android en contexte natif', () => {
    mockEstNatif.mockReturnValue(true)
    mockPlateforme.mockReturnValue('ios')
    expect(estAppNative()).toBe(true)
    expect(plateformeCourante()).toBe('ios')

    mockPlateforme.mockReturnValue('android')
    expect(plateformeCourante()).toBe('android')
  })
})

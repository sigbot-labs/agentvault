import type { User, UserManager } from 'oidc-client-ts'

export type AuthguardRuntime = {
  enabled: boolean
  issuer?: string
  oidcClientId?: string
}

const callbackPath = '/oidc/callback'
let manager: UserManager | undefined
let user: User | undefined

export async function initializeAuthguard(): Promise<AuthguardRuntime> {
  const response = await fetch('/agentvault-runtime.json', { cache: 'no-store' })
  if (!response.ok) throw new Error('AgentVault runtime configuration is unavailable')
  const runtime = await response.json() as AuthguardRuntime
  if (!runtime.enabled || !runtime.issuer || new URL(runtime.issuer).origin === window.location.origin) {
    return runtime
  }
  if (!runtime.oidcClientId) throw new Error('The shared AuthGuard issuer requires an OIDC client ID')

  const { InMemoryWebStorage, UserManager, WebStorageStateStore } = await import('oidc-client-ts')
  manager = new UserManager({
    authority: runtime.issuer,
    client_id: runtime.oidcClientId,
    redirect_uri: window.location.origin + callbackPath,
    response_type: 'code',
    scope: 'openid profile api',
    automaticSilentRenew: false,
    loadUserInfo: false,
    stateStore: new WebStorageStateStore({ store: window.sessionStorage }),
    userStore: new WebStorageStateStore({ store: new InMemoryWebStorage() }),
  })
  if (window.location.pathname === callbackPath) {
    user = await manager.signinRedirectCallback()
    const target = new URL(typeof user.state === 'string' ? user.state : '/', window.location.origin)
    const destination = target.origin === window.location.origin ? target.href : window.location.origin
    window.history.replaceState(null, '', destination)
  }
  return runtime
}

export function authguardAccessToken(): string | undefined {
  return user && !user.expired ? user.access_token : undefined
}

export function usesSharedAuthguardSession(): boolean {
  return manager !== undefined
}

export async function signInToAuthguard(returnTo: string): Promise<void> {
  if (manager) {
    await manager.signinRedirect({ state: returnTo, nonce: window.crypto.randomUUID() })
  } else {
    window.location.assign('/auth/login?return_to=' + encodeURIComponent(returnTo))
  }
}

export async function clearSharedAuthguardSession(): Promise<void> {
  await manager?.removeUser()
  user = undefined
}

import * as React from 'react'
import * as ReactDOM from 'react-dom'
import * as JSXRuntime from 'react/jsx-runtime'

async function registerAuthguard() {
  const { createInstance } = await import('@module-federation/runtime')
  const version = React.version
  const shareConfig = { singleton: true, requiredVersion: version }
  return createInstance({
    name: 'agentvault_dashboard',
    shareStrategy: 'loaded-first',
    remotes: [{ name: 'authguard', type: 'module', entry: '/auth/assets/authguard-remoteEntry.js' }],
    shared: {
      react: { version, shareConfig, lib: () => React },
      'react-dom': { version, shareConfig, lib: () => ReactDOM },
      'react/jsx-runtime': { version, shareConfig, lib: () => JSXRuntime },
    },
  })
}

let federation: ReturnType<typeof registerAuthguard> | undefined

export async function loadAuthguardRemote<T>(name: string): Promise<T> {
  const host = await (federation ??= registerAuthguard())
  const remote = await host.loadRemote<T>(`authguard/${name}`)
  if (!remote) throw new Error(`AuthGuard could not load ${name}`)
  return remote
}

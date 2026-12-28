import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { App } from './App'
import { initializeAuthguard } from './security/authguard-session'
import './shared/styles.css'

const root = createRoot(document.getElementById('root')!)
void initializeAuthguard().then(runtime => {
  root.render(<StrictMode><BrowserRouter><App authguardEnabled={runtime.enabled} /></BrowserRouter></StrictMode>)
}).catch(() => {
  root.render(<div role="alert">AgentVault could not initialize its dashboard session. <a href="/">Return to workspace</a></div>)
})

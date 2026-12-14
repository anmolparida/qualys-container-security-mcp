import { useEffect, useState } from 'react'
import { Container, ImageIcon, Database, Network, Zap, Sun, Moon, ExternalLink, Info, X, KeyRound, LogOut, ShieldAlert, HelpCircle, LayoutGrid, ShieldCheck } from 'lucide-react'
import ThreatIntel from './pages/ThreatIntel'
import QualysSignIn from './components/QualysSignIn'
import { fetchConfig, modelName, type AppConfig, type AuthMode, type LlmBilling } from './lib/api'
import { accountLabel, clearCredentials, clearLlm, currentCredentials, currentLlm, onAuthRequired, onCredentialsChange } from './lib/credentials'
import { useDashboardStore } from './store/dashboardStore'
import { useChatStore } from './store/chatStore'
import ContainerOverview from './pages/ContainerOverview'
import ImageVulnerabilities from './pages/ImageVulnerabilities'
import RegistryHealth from './pages/RegistryHealth'
import K8sPosture from './pages/K8sPosture'
import Chat from './pages/Chat'
import { useTheme } from './context/ThemeContext'

/** Brand mark: shows public/brand-logo.svg if you add your official logo, else a neutral shield. */
function BrandMark() {
  const [failed, setFailed] = useState(false)
  if (!failed) {
    return <img src="/brand-logo.svg" alt="" className="h-6 w-auto" onError={() => setFailed(true)} />
  }
  return (
    <span className="w-7 h-7 rounded-md flex items-center justify-center" style={{ background: 'var(--brand)' }}>
      <ShieldCheck size={16} className="text-white" />
    </span>
  )
}

type Tab = 'containers' | 'images' | 'threat' | 'registry' | 'k8s' | 'chat'

const NAV = [
  { id: 'containers' as Tab, label: 'Containers', icon: Container },
  { id: 'images' as Tab, label: 'Images', icon: ImageIcon },
  { id: 'threat' as Tab, label: 'Threat Intel', icon: ShieldAlert },
  { id: 'registry' as Tab, label: 'Registry', icon: Database },
  { id: 'k8s' as Tab, label: 'K8s Posture', icon: Network },
  { id: 'chat' as Tab, label: 'Ask Sheldon', icon: Zap },
]

export default function App() {
  const [tab, setTab] = useState<Tab>('chat')
  const { dark, toggle } = useTheme()
  const active = NAV.find(n => n.id === tab)
  const [showInfo, setShowInfo] = useState(false)

  // Qualys sign-in: in "user" mode every person signs in with their own
  // Qualys URL + API token and sees only their own data.
  const [authMode, setAuthMode] = useState<AuthMode | 'loading'>('loading')
  const [llmBilling, setLlmBilling] = useState<LlmBilling>('host')
  const [appConfig, setAppConfig] = useState<AppConfig | null>(null)
  const [creds, setCreds] = useState(currentCredentials())
  const [llm, setLlmState] = useState(currentLlm())
  const [signIn, setSignIn] = useState<{ open: boolean; message?: string }>({ open: false })
  const [sessionKey, setSessionKey] = useState(0)
  const resetDashboard = useDashboardStore(s => s.reset)
  const resetChat = useChatStore(s => s.reset)
  const setPendingQuestion = useChatStore(s => s.setPending)

  useEffect(() => {
    fetchConfig()
      .then(c => { setAuthMode(c.auth_mode); setLlmBilling(c.llm_billing ?? 'host'); setAppConfig(c) })
      .catch(() => setAuthMode('service'))
  }, [])

  useEffect(() => onAuthRequired(message => setSignIn({ open: true, message })), [])

  useEffect(() => onCredentialsChange(() => {
    // Different account => drop everything cached from the previous one.
    setCreds(currentCredentials())
    setLlmState(currentLlm())
    resetDashboard()
    resetChat()
    setSessionKey(k => k + 1)
  }), [resetDashboard, resetChat])

  // What actually answers questions, from the server config (not hardcoded).
  const llmDescription = () => {
    const c = appConfig?.llm
    if (!c) return 'Claude'
    if (c.provider === 'bedrock') return `${modelName(c.model)} via Amazon Bedrock (${c.region})`
    if (llm?.provider === 'anthropic') return `${modelName(llm.model || c.anthropic_default)} via your Anthropic API key`
    if (llm?.provider === 'bedrock') return `${modelName(llm.model || c.bedrock_default)} via your Amazon Bedrock key (${llm.region})`
    return 'Claude, via each user’s own API key'
  }

  const needQualys = authMode === 'user'
  const needLlm = llmBilling === 'user'
  const needsSignIn = authMode !== 'loading' && ((needQualys && !creds) || (needLlm && !llm))
  const ready = authMode !== 'loading' && !needsSignIn
  const showAccount = (needQualys && creds) || (needLlm && llm)

  return (
    <div className="flex flex-col h-screen overflow-hidden" style={{ background: 'var(--bg-base)' }}>
      {/* Top bar (Qualys console style) */}
      <header className="h-12 flex items-center justify-between px-4 border-b flex-shrink-0" style={{ background: 'var(--header-bg)', borderColor: 'var(--border)' }}>
        <button onClick={() => setTab('chat')} className="flex items-center gap-2.5 hover:opacity-80" title="Home">
          <BrandMark />
          <span className="text-sm font-semibold" style={{ color: 'var(--text-primary)' }}>Sheldon</span>
          <span className="hidden sm:inline text-xs pl-2.5 border-l" style={{ color: 'var(--text-muted)', borderColor: 'var(--border)' }}>AI Assistant</span>
        </button>
        <div className="flex items-center gap-1">
          <a href="https://docs.qualys.com/en/cs/latest/" target="_blank" rel="noopener noreferrer" title="Help" className="w-8 h-8 flex items-center justify-center rounded-full hover:bg-[var(--bg-secondary-alpha)]" style={{ color: 'var(--brand)' }}>
            <HelpCircle size={18} />
          </a>
          <button onClick={() => setShowInfo(true)} title="About Sheldon" className="w-8 h-8 flex items-center justify-center rounded-full hover:bg-[var(--bg-secondary-alpha)]" style={{ color: 'var(--brand)' }}>
            <Info size={17} />
          </button>
          <button onClick={toggle} title={dark ? 'Light mode' : 'Dark mode'} className="w-8 h-8 flex items-center justify-center rounded-full hover:bg-[var(--bg-secondary-alpha)]" style={{ color: 'var(--brand)' }}>
            {dark ? <Sun size={17} /> : <Moon size={17} />}
          </button>
          {showAccount && (
            <button onClick={() => setSignIn({ open: true })} title={creds?.url ?? 'Account'} className="ml-1 h-8 min-w-8 px-2 flex items-center justify-center rounded-full border text-xs font-semibold" style={{ borderColor: 'var(--border)', color: 'var(--text-secondary)' }}>
              {creds ? accountLabel(creds).toUpperCase() : 'AI'}
            </button>
          )}
        </div>
      </header>

      <div className="flex flex-1 overflow-hidden">
      {/* Sidebar */}
      <aside className="w-56 flex flex-col flex-shrink-0" style={{ background: 'var(--sidebar-bg)', color: 'var(--sidebar-text)' }}>
        <div className="px-4 py-4 flex items-center gap-3 border-b" style={{ borderColor: 'var(--sidebar-border)' }}>
          <LayoutGrid size={18} />
          <p className="text-sm font-bold leading-tight">Container Security</p>
        </div>

        <nav className="flex-1 py-2">
          {NAV.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`w-full flex items-center gap-3 px-4 py-3 text-sm font-medium transition-colors border-l-[3px] ${
                tab === id ? 'border-white' : 'border-transparent hover:bg-[var(--sidebar-hover)]'
              }`}
              style={tab === id ? { background: 'var(--sidebar-active)', color: '#fff' } : { color: 'var(--sidebar-text)' }}
            >
              <Icon size={17} />
              {label}
            </button>
          ))}
        </nav>

        <div className="px-2 pb-2 border-t pt-3" style={{ borderColor: 'var(--sidebar-border)' }}>
          <p className="px-3 mb-1.5 text-[10px] font-semibold uppercase tracking-widest" style={{ color: 'var(--sidebar-muted)' }}>Resources</p>
          {[
            { label: 'Sensor Helm Chart', href: 'https://artifacthub.io/packages/helm/qualys-helm-chart/qualys-tc' },
            { label: 'CS API Docs', href: 'https://developers.qualys.com/container-security/All' },
            { label: 'CS User Guide', href: 'https://docs.qualys.com/en/cs/' },
            { label: 'QScanner Commands', href: 'https://docs.qualys.com/en/qscanner/latest/qscanner_usage/qscanner_commands.htm' },
            { label: 'Release Notes', href: 'https://www.qualys.com/documentation/release-notes' },
            { label: 'CS Search Tokens', href: 'https://docs.qualys.com/en/cs/latest/search_tips/search_tokens.htm' },
          ].map(({ label, href }) => (
            <a
              key={href}
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="w-full flex items-center justify-between gap-2 px-3 py-1.5 rounded text-xs hover:bg-[var(--sidebar-hover)] transition-colors"
              style={{ color: 'var(--sidebar-muted)' }}
            >
              <span>{label}</span>
              <ExternalLink size={12} className="flex-shrink-0 opacity-60" />
            </a>
          ))}
        </div>

        <div className="p-3 border-t" style={{ borderColor: 'var(--sidebar-border)' }}>
          {showAccount && (
            <div className="mb-2 px-3 py-2 rounded text-xs" style={{ background: 'var(--sidebar-hover)', color: 'var(--sidebar-muted)' }}>
              {needQualys && creds && (
                <div className="flex items-center gap-2">
                  <KeyRound size={13} className="flex-shrink-0" />
                  <span className="truncate" title={creds.url}>Qualys · {accountLabel(creds)}</span>
                </div>
              )}
              {needLlm && llm && (
                <div className="flex items-center gap-2 mt-1">
                  <Zap size={13} className="flex-shrink-0" />
                  <span className="truncate">AI · your {llm.provider === 'anthropic' ? 'Anthropic' : `Bedrock (${llm.region})`} key</span>
                </div>
              )}
              <div className="flex gap-3 mt-1.5 pl-5">
                <button onClick={() => setSignIn({ open: true })} className="hover:text-white">Switch</button>
                <button onClick={() => { clearLlm(false); clearCredentials() }} className="flex items-center gap-1 hover:text-white"><LogOut size={11} />Sign out</button>
              </div>
            </div>
          )}
          <p className="px-3 text-[10px]" style={{ color: 'var(--sidebar-muted)' }}>Powered by Claude · Qualys CS API</p>
        </div>
      </aside>

      {/* Main content */}
      <main className="flex-1 flex flex-col overflow-hidden" style={{ color: 'var(--text-primary)' }}>
        {/* Page header: hidden on Ask Sheldon (the top bar + sidebar already say where you are) */}
        <header className={`h-14 flex items-center justify-between px-6 border-b flex-shrink-0 ${tab === 'chat' ? 'hidden' : ''}`} style={{ background: 'var(--bg-card)', borderColor: 'var(--border)' }}>
          <div className="flex items-center gap-3">
            {tab === 'chat' && (
              <div className="w-8 h-8 rounded-full bg-gradient-to-br from-[var(--brand)] to-[var(--brand-2)] flex items-center justify-center shadow-md shadow-blue-900/10 flex-shrink-0">
                <Zap size={15} className="text-white" fill="white" />
              </div>
            )}
            <div>
              <h1 className="text-lg font-bold leading-tight">{active?.label}</h1>
              <p className="text-xs leading-tight" style={{ color: 'var(--text-muted)' }}>
                {tab === 'chat' ? 'AI Assistant | Kubernetes & Container Security' : 'Qualys Container Security API'}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <div className="flex items-center gap-2 px-3 py-1 rounded-full text-xs font-medium border" style={{ borderColor: 'var(--border)', color: 'var(--text-muted)' }}>
              <span className="w-2 h-2 rounded-full bg-green-500" />
              Live
            </div>

          </div>

        </header>
        <div className={`flex-1 overflow-y-auto ${tab === 'chat' ? '' : 'p-6'}`} key={sessionKey}>
          {ready && tab === 'containers' && <ContainerOverview />}
          {ready && tab === 'images' && <ImageVulnerabilities />}
          {ready && tab === 'threat' && <ThreatIntel onAsk={q => { setPendingQuestion(q); setTab('chat') }} />}
          {ready && tab === 'registry' && <RegistryHealth />}
          {ready && tab === 'k8s' && <K8sPosture />}
          {ready && tab === 'chat' && <Chat />}
        </div>
        {(needsSignIn || signIn.open) && (
          <QualysSignIn
            needQualys={needQualys}
            needLlm={needLlm}
            initial={creds}
            initialLlm={llm}
            message={signIn.message}
            onDone={() => setSignIn({ open: false })}
            onCancel={needsSignIn ? undefined : () => setSignIn({ open: false })}
          />
        )}
      </main>
      </div>
          {showInfo && (
        <div className="fixed inset-0 z-50 flex items-center justify-center" style={{ background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(4px)' }} onClick={() => setShowInfo(false)}>
          <div className="relative w-full max-w-md mx-4 rounded-2xl p-6 shadow-2xl" style={{ background: 'var(--bg-card)', border: '1px solid var(--border)' }} onClick={e => e.stopPropagation()}>
            <button onClick={() => setShowInfo(false)} className="absolute top-4 right-4 w-7 h-7 flex items-center justify-center rounded-full hover:bg-[var(--bg-secondary-alpha)] transition-all" style={{ color: 'var(--text-muted)' }}>
              <X size={16} />
            </button>
            <div className="flex items-center gap-3 mb-5">
              <div className="w-10 h-10 rounded-full bg-gradient-to-br from-[var(--brand)] to-[var(--brand-2)] flex items-center justify-center shadow-lg shadow-blue-900/10">
                <Zap size={18} className="text-white" fill="white" />
              </div>
              <div>
                <h2 className="text-base font-bold" style={{ color: 'var(--text-primary)' }}>Sheldon</h2>
                <p className="text-sm font-semibold" style={{ color: 'var(--text-secondary)' }}>Intelligence Platform</p>
                <p className="text-xs" style={{ color: 'var(--text-muted)' }}>Kubernetes &amp; Container Security</p>
              </div>
            </div>
            <div className="space-y-3 text-sm">
              {[
                { label: 'LLM', value: llmDescription() },
                { label: 'Protocol', value: 'Model Context Protocol (MCP)' },
                { label: 'Backend', value: 'FastAPI + async Python' },
                { label: 'Frontend', value: 'React + Tailwind CSS' },
                { label: 'Data source', value: 'Qualys Container Security API' },
                { label: 'Tool registry', value: appConfig?.tool_count ? `${appConfig.tool_count} Qualys tools, shared with the MCP server` : 'Shared with the MCP server' },
                { label: 'Concurrency', value: 'asyncio.gather — parallel tool calls' },
                { label: 'Data privacy', value: appConfig?.llm?.provider === 'bedrock' ? 'AI runs in your AWS account (Amazon Bedrock)' : 'AI runs on each user’s own key' },
              ].map(({ label, value }) => (
                <div key={label} className="flex justify-between gap-4 py-2 border-b" style={{ borderColor: 'var(--border)' }}>
                  <span className="font-medium flex-shrink-0" style={{ color: 'var(--text-muted)' }}>{label}</span>
                  <span className="text-right" style={{ color: 'var(--text-secondary)' }}>{value}</span>
                </div>
              ))}
            </div>
            <div className="mt-4 pt-3 border-t text-sm text-center" style={{ borderColor: 'var(--border)', color: 'var(--text-muted)' }}>
              <p>Developed by</p>
              <p className="font-bold mt-0.5" style={{ color: 'var(--text-primary)' }}>Anmol Parida</p>
              <p className="mt-0.5">Lead Subject Matter Expert</p>
              <p>Container Security &amp; TotalAI</p>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

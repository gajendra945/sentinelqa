import { FormEvent, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Navigate, NavLink, Route, Routes, useNavigate } from 'react-router-dom'
import { Activity, BookOpen, LayoutDashboard, LogOut, MessageSquare, ShieldCheck } from 'lucide-react'
import { api } from './api'
import type { Conversation, Dashboard, User } from './types'

function Login() {
  const navigate = useNavigate(); const [error, setError] = useState('')
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const data = new FormData(event.currentTarget)
    try { const response = await api.post('/auth/login', { email: data.get('email'), password: data.get('password') }); localStorage.setItem('access_token', response.data.access_token); navigate('/') }
    catch { setError('Invalid email or password') }
  }
  return <main className="login"><section className="login-card"><div className="brand"><ShieldCheck /> SentinelQA</div><h1>Welcome back</h1><p>AI-powered support quality and compliance.</p><form onSubmit={submit}><label>Email<input name="email" type="email" defaultValue="admin@acme.test" required /></label><label>Password<input name="password" type="password" defaultValue="Demo123!" required /></label>{error && <div className="error">{error}</div>}<button>Sign in</button></form></section></main>
}

const metricLabels: [keyof Dashboard, string][] = [['total_conversations','Total conversations'],['evaluated_conversations','Evaluated'],['pending_reviews','Pending reviews'],['average_quality_score','Average quality'],['potential_policy_violations','Policy violations'],['human_reviewed_evaluations','Human reviewed'],['total_tokens','Tokens consumed'],['estimated_ai_cost','Estimated cost'],['average_latency_ms','Average latency']]
function DashboardPage() { const {data, isLoading} = useQuery({queryKey:['dashboard'], queryFn:()=>api.get<Dashboard>('/dashboard').then(r=>r.data)}); if(isLoading) return <p>Loading metrics…</p>; return <><header><h1>Quality overview</h1><p>Organization-wide evaluation health and AI operations.</p></header><div className="metrics">{metricLabels.map(([key,label])=><article key={key}><span>{label}</span><strong>{key==='estimated_ai_cost'?'$':''}{data?.[key] ?? 0}{key==='average_quality_score'?'%':''}</strong></article>)}</div></> }
function ConversationsPage() { const {data=[]} = useQuery({queryKey:['conversations'], queryFn:()=>api.get<Conversation[]>('/conversations').then(r=>r.data)}); return <><header><h1>Conversations</h1><p>Imported calls, email, and live chat conversations.</p></header><div className="table"><div className="tr head"><span>ID</span><span>Subject</span><span>Channel</span><span>Status</span></div>{data.map(c=><div className="tr" key={c.id}><span>{c.external_id}</span><strong>{c.subject}</strong><span className="badge">{c.channel}</span><span className="status">{c.status}</span></div>)}</div></> }
function Placeholder({title}:{title:string}) { return <header><h1>{title}</h1><p>This module is included in the next implementation milestone.</p></header> }
function Shell({user}:{user:User}) { const navigate=useNavigate(); const logout=()=>{localStorage.removeItem('access_token');navigate('/login')}; return <div className="shell"><aside><div className="brand"><ShieldCheck /> SentinelQA</div><nav><NavLink to="/"><LayoutDashboard/> Dashboard</NavLink><NavLink to="/conversations"><MessageSquare/> Conversations</NavLink><NavLink to="/knowledge"><BookOpen/> Knowledge base</NavLink><NavLink to="/evaluations"><Activity/> Evaluations</NavLink></nav><div className="profile"><small>{user.role.replaceAll('_',' ')}</small><strong>{user.full_name}</strong><button onClick={logout}><LogOut/> Sign out</button></div></aside><section className="content"><Routes><Route path="/" element={<DashboardPage/>}/><Route path="/conversations" element={<ConversationsPage/>}/><Route path="/knowledge" element={<Placeholder title="Knowledge base"/>}/><Route path="/evaluations" element={<Placeholder title="Evaluations"/>}/></Routes></section></div> }
function Protected() { const {data:user,isLoading,isError}=useQuery({queryKey:['me'],queryFn:()=>api.get<User>('/auth/me').then(r=>r.data),retry:false}); if(isLoading)return <div className="loading">Loading SentinelQA…</div>; if(isError)return <Navigate to="/login"/>; return <Shell user={user!}/> }
export default function App(){return <Routes><Route path="/login" element={<Login/>}/><Route path="/*" element={<Protected/>}/></Routes>}


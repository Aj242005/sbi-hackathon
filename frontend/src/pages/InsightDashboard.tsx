import React, { useEffect, useState } from 'react';
import { Smile, AlertTriangle, LifeBuoy, FileClock, RefreshCw, Check, Play, Search, AlertCircle } from 'lucide-react';
import { API_URL } from '../lib/api';

interface SentimentSummary {
  total_surveys: number;
  average_rating: number;
  sentiment_breakdown: {
    positive?: number;
    neutral?: number;
    negative?: number;
  };
  recent_negative_surveys: Array<{
    id: number;
    customer_id: number;
    rating: number;
    feedback: string;
    reason: string;
    created_at: string;
  }>;
}

interface ChurnCustomer {
  customer_id: number;
  customer_name: string;
  score: number;
  risk_level: string;
  days_since_login: number;
  triggered_action: string;
  re_engagement_tracked: boolean;
  last_scored_at: string;
}

interface ChurnRiskSummary {
  total_at_risk: number;
  critical_count: number;
  high_count: number;
  medium_count: number;
  customers: ChurnCustomer[];
}

interface Ticket {
  id: number;
  customer_id: number;
  customer_name: string;
  status: string;
  suppress_promotions: boolean;
  description: string;
  created_at: string;
  resolved_at: string | null;
}

interface EngagementEvent {
  id: number;
  customer_id: number;
  agent_source: string;
  event_type: string;
  payload: any;
  created_at: string;
}

const InsightDashboard = () => {
  const [sentiment, setSentiment] = useState<SentimentSummary | null>(null);
  const [churnRisk, setChurnRisk] = useState<ChurnRiskSummary | null>(null);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [events, setEvents] = useState<EngagementEvent[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionLoadingId, setActionLoadingId] = useState<number | null>(null);
  const [churnScanLoading, setChurnScanLoading] = useState(false);

  // Single customer churn search
  const [searchCustomerId, setSearchCustomerId] = useState('');
  const [searchResult, setSearchResult] = useState<any>(null);
  const [searchLoading, setSearchLoading] = useState(false);

  const token = localStorage.getItem('access_token');

  const fetchData = async () => {
    setLoading(true);
    setError(null);
    try {
      // 1. Sentiment Summary
      const sentRes = await fetch(`${API_URL}/admin/insights/sentiment-summary`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (sentRes.ok) {
        const sentData = await sentRes.json();
        setSentiment(sentData);
      }

      // 2. Churn Risk Summary
      const churnRes = await fetch(`${API_URL}/admin/insights/churn-risk`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (churnRes.ok) {
        const churnData = await churnRes.json();
        setChurnRisk(churnData);
      }

      // 3. Tickets
      const ticketsRes = await fetch(`${API_URL}/admin/tickets`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (ticketsRes.ok) {
        const ticketsData = await ticketsRes.json();
        setTickets(ticketsData.tickets || []);
      }

      // 4. Engagement Events Audit log
      const eventsRes = await fetch(`${API_URL}/admin/engagement-events?limit=25`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (eventsRes.ok) {
        const eventsData = await eventsRes.json();
        setEvents(eventsData.events || []);
      }

    } catch (err: any) {
      setError(err.message || 'An error occurred fetching telemetry dashboards.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const handleResolveTicket = async (ticketId: number) => {
    setActionLoadingId(ticketId);
    try {
      const res = await fetch(`${API_URL}/admin/tickets/${ticketId}`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({ status: 'resolved' })
      });

      if (!res.ok) throw new Error('Failed to resolve support ticket');
      
      // Update state local
      setTickets(prev => prev.map(t => t.id === ticketId ? { ...t, status: 'resolved', resolved_at: new Date().toISOString() } : t));
    } catch (err: any) {
      alert(`Error: ${err.message}`);
    } finally {
      setActionLoadingId(null);
    }
  };

  const handleTriggerChurnScan = async () => {
    setChurnScanLoading(true);
    try {
      const res = await fetch(`${API_URL}/admin/insights/churn-scan`, {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (!res.ok) throw new Error('Failed to start retention churn scan');
      const data = await res.json();
      alert(`Churn scan finished. Analyzed ${data.customers_analyzed || 0} customers.`);
      fetchData();
    } catch (err: any) {
      alert(`Scan failed: ${err.message}`);
    } finally {
      setChurnScanLoading(false);
    }
  };

  const handleAnalyzeSingleChurn = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchCustomerId) return;
    setSearchLoading(true);
    setSearchResult(null);
    try {
      const res = await fetch(`${API_URL}/admin/insights/analyze-churn/${searchCustomerId}`, {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (!res.ok) throw new Error('Failed to run churn analysis');
      const data = await res.json();
      setSearchResult(data);
      fetchData(); // refresh list
    } catch (err: any) {
      setSearchResult({ error: err.message });
    } finally {
      setSearchLoading(false);
    }
  };

  // Sentiment Breakdown Calculations
  const breakdown = sentiment?.sentiment_breakdown || {};
  const positiveCount = breakdown.positive || 0;
  const neutralCount = breakdown.neutral || 0;
  const negativeCount = breakdown.negative || 0;
  const totalCount = positiveCount + neutralCount + negativeCount || 1;

  const posPct = Math.round((positiveCount / totalCount) * 100);
  const neuPct = Math.round((neutralCount / totalCount) * 100);
  const negPct = Math.round((negativeCount / totalCount) * 100);

  return (
    <div className="space-y-8 animate-in fade-in duration-500">
      {/* Header section */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-3xl font-extrabold tracking-tight bg-gradient-to-r from-white to-gray-400 bg-clip-text text-transparent">Telemetry, Sentiment & Retention</h2>
          <p className="text-sm text-gray-400 mt-1">Closed-loop agent monitoring (Pillar 3 & 4). Track churn models, support tickets, and agent-to-agent event triggers.</p>
        </div>
        <div className="flex items-center gap-3">
          <button 
            onClick={handleTriggerChurnScan}
            disabled={churnScanLoading}
            className="px-5 py-2.5 rounded-xl border border-blue-500/20 bg-blue-500/10 hover:bg-blue-500/20 text-blue-400 hover:text-blue-300 text-sm font-bold transition-all duration-300 flex items-center gap-2 disabled:opacity-50"
          >
            <Play className={`w-4 h-4 ${churnScanLoading ? 'animate-spin' : ''}`} />
            Run Retention Churn Scan
          </button>
          <button 
            onClick={fetchData} 
            className="p-2.5 rounded-xl border border-white/5 bg-white/5 hover:bg-white/10 text-gray-400 hover:text-white transition-all duration-300"
          >
            <RefreshCw className="w-5 h-5" />
          </button>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-3 bg-red-500/10 border border-red-500/30 text-red-400 p-4 rounded-2xl text-sm font-semibold">
          <AlertCircle className="w-5 h-5 shrink-0" />
          {error}
        </div>
      )}

      {/* Overview stats cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-6">
        
        {/* CSAT summary */}
        <div className="bg-white/5 backdrop-blur-xl border border-white/10 rounded-2xl p-6 hover:border-white/20 transition-all duration-300">
          <div className="flex items-center justify-between mb-4">
            <span className="text-xs font-bold text-gray-400 uppercase tracking-wider">Average CSAT Rating</span>
            <div className="p-2 rounded-xl bg-green-500/10 text-green-400"><Smile className="w-5 h-5" /></div>
          </div>
          <h3 className="text-3xl font-extrabold text-white">{loading ? '...' : (sentiment?.average_rating || 0).toFixed(1)} <span className="text-sm font-normal text-gray-500">/ 5.0</span></h3>
          <p className="text-xs text-gray-500 mt-2 font-medium">Derived from {sentiment?.total_surveys || 0} surveys</p>
        </div>

        {/* Churn Risk volume */}
        <div className="bg-white/5 backdrop-blur-xl border border-white/10 rounded-2xl p-6 hover:border-white/20 transition-all duration-300">
          <div className="flex items-center justify-between mb-4">
            <span className="text-xs font-bold text-gray-400 uppercase tracking-wider">At-Risk Accounts</span>
            <div className="p-2 rounded-xl bg-red-500/10 text-red-400"><AlertTriangle className="w-5 h-5" /></div>
          </div>
          <h3 className="text-3xl font-extrabold text-white">{loading ? '...' : (churnRisk?.total_at_risk || 0)}</h3>
          <p className="text-xs text-gray-500 mt-2 font-medium">
            Critical: <span className="text-red-400 font-bold">{churnRisk?.critical_count || 0}</span> | High: <span className="text-amber-500 font-bold">{churnRisk?.high_count || 0}</span>
          </p>
        </div>

        {/* Support Tickets Queue */}
        <div className="bg-white/5 backdrop-blur-xl border border-white/10 rounded-2xl p-6 hover:border-white/20 transition-all duration-300">
          <div className="flex items-center justify-between mb-4">
            <span className="text-xs font-bold text-gray-400 uppercase tracking-wider">Open Support Tickets</span>
            <div className="p-2 rounded-xl bg-blue-500/10 text-blue-400"><LifeBuoy className="w-5 h-5" /></div>
          </div>
          <h3 className="text-3xl font-extrabold text-white">{loading ? '...' : tickets.filter(t => t.status === 'open').length}</h3>
          <p className="text-xs text-gray-500 mt-2 font-medium">Require manual resolution</p>
        </div>

        {/* Audit Log Events count */}
        <div className="bg-white/5 backdrop-blur-xl border border-white/10 rounded-2xl p-6 hover:border-white/20 transition-all duration-300">
          <div className="flex items-center justify-between mb-4">
            <span className="text-xs font-bold text-gray-400 uppercase tracking-wider">Audit Hand-Offs</span>
            <div className="p-2 rounded-xl bg-purple-500/10 text-purple-400"><FileClock className="w-5 h-5" /></div>
          </div>
          <h3 className="text-3xl font-extrabold text-white">{loading ? '...' : events.length}</h3>
          <p className="text-xs text-gray-500 mt-2 font-medium">Cross-agent notifications logged</p>
        </div>
      </div>

      {/* Main Grid elements */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        
        {/* Sentiment Analysis Meter & Recent Bad Feedback */}
        <div className="bg-white/5 border border-white/10 rounded-3xl p-6 flex flex-col space-y-6">
          <h3 className="text-lg font-bold text-white">Sentiment Meters</h3>
          
          <div className="space-y-4">
            <div>
              <div className="flex justify-between text-xs font-semibold mb-1 text-gray-400">
                <span>Positive Sentiment</span>
                <span className="text-green-400 font-bold">{posPct}%</span>
              </div>
              <div className="h-2 w-full bg-white/5 rounded-full overflow-hidden border border-white/5">
                <div className="h-full bg-green-500" style={{ width: `${posPct}%` }} />
              </div>
            </div>
            <div>
              <div className="flex justify-between text-xs font-semibold mb-1 text-gray-400">
                <span>Neutral Sentiment</span>
                <span className="text-gray-300 font-bold">{neuPct}%</span>
              </div>
              <div className="h-2 w-full bg-white/5 rounded-full overflow-hidden border border-white/5">
                <div className="h-full bg-gray-400" style={{ width: `${neuPct}%` }} />
              </div>
            </div>
            <div>
              <div className="flex justify-between text-xs font-semibold mb-1 text-gray-400">
                <span>Negative Sentiment</span>
                <span className="text-red-400 font-bold">{negPct}%</span>
              </div>
              <div className="h-2 w-full bg-white/5 rounded-full overflow-hidden border border-white/5">
                <div className="h-full bg-red-500" style={{ width: `${negPct}%` }} />
              </div>
            </div>
          </div>

          <div className="border-t border-white/5 pt-4">
            <h4 className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-4">Critical User Feedback</h4>
            <div className="space-y-3 overflow-y-auto max-h-[220px] pr-2">
              {sentiment?.recent_negative_surveys.map(item => (
                <div key={item.id} className="p-3 bg-red-500/5 border border-red-500/10 rounded-xl space-y-1">
                  <div className="flex justify-between text-[10px] text-red-400 font-bold">
                    <span>Rating: {item.rating} / 5</span>
                    <span>Cust ID: {item.customer_id}</span>
                  </div>
                  <p className="text-xs text-gray-300 italic">"{item.feedback}"</p>
                  <div className="text-[10px] text-gray-500 font-medium">Extracted Issue: <span className="text-gray-400">{item.reason}</span></div>
                </div>
              ))}
              {sentiment?.recent_negative_surveys.length === 0 && (
                <div className="text-xs text-gray-500 text-center py-4">No negative reviews flagged.</div>
              )}
            </div>
          </div>
        </div>

        {/* Churn Risk Profile and Search */}
        <div className="bg-white/5 border border-white/10 rounded-3xl p-6 flex flex-col min-w-0">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-lg font-bold text-white">Churn Alerts</h3>
            
            {/* Direct customer scan tool */}
            <form onSubmit={handleAnalyzeSingleChurn} className="flex items-center gap-2">
              <input 
                type="text" 
                placeholder="ID..." 
                value={searchCustomerId}
                onChange={(e) => setSearchCustomerId(e.target.value)}
                className="w-16 bg-black/40 border border-white/10 rounded-lg px-2 py-1 text-xs text-white focus:outline-none focus:border-blue-500"
              />
              <button 
                type="submit" 
                disabled={searchLoading}
                className="p-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold disabled:opacity-50"
              >
                <Search className="w-3.5 h-3.5" />
              </button>
            </form>
          </div>

          {searchResult && (
            <div className="mb-4 p-3 bg-white/5 border border-white/10 rounded-2xl text-xs space-y-1 animate-in fade-in duration-300">
              <div className="flex justify-between text-gray-400 font-bold">
                <span>Customer ID: {searchResult.customer_id}</span>
                <button onClick={() => setSearchResult(null)} className="text-[10px] text-gray-500 hover:text-white">Clear</button>
              </div>
              <p className="text-gray-300">Risk Level: <span className={`font-bold ${searchResult.risk_level === 'critical' ? 'text-red-400' : searchResult.risk_level === 'high' ? 'text-amber-500' : 'text-green-400'}`}>{searchResult.risk_level}</span> (Score: {searchResult.score})</p>
              {searchResult.action_triggered && <p className="text-blue-400 font-medium">Triggered: {searchResult.action_triggered}</p>}
            </div>
          )}

          <div className="overflow-y-auto max-h-[360px] pr-2 space-y-3">
            {churnRisk?.customers.map(cust => (
              <div key={cust.customer_id} className="p-3 bg-white/5 border border-white/5 rounded-2xl flex items-center justify-between hover:border-white/10 transition-colors duration-300">
                <div>
                  <div className="text-xs font-bold text-gray-200">{cust.customer_name}</div>
                  <div className="text-[10px] text-gray-500">Days inactive: {cust.days_since_login} | Score: {cust.score}</div>
                </div>
                <div className="text-right">
                  <span className={`inline-flex px-2 py-0.5 rounded text-[10px] font-extrabold uppercase ${cust.risk_level === 'critical' ? 'bg-red-500/10 text-red-400' : cust.risk_level === 'high' ? 'bg-amber-500/10 text-amber-400' : 'bg-gray-500/10 text-gray-400'}`}>
                    {cust.risk_level}
                  </span>
                  {cust.triggered_action && (
                    <div className="text-[8px] text-blue-400 font-bold mt-1 uppercase tracking-wider">Win-Back Sent</div>
                  )}
                </div>
              </div>
            ))}
            {churnRisk?.customers.length === 0 && (
              <div className="text-xs text-gray-500 text-center py-8">No inactive accounts processed.</div>
            )}
          </div>
        </div>

        {/* Support Tickets resolution */}
        <div className="bg-white/5 border border-white/10 rounded-3xl p-6 flex flex-col">
          <h3 className="text-lg font-bold text-white mb-6">Support Ticket Queue</h3>
          
          <div className="flex-1 space-y-4 overflow-y-auto max-h-[380px] pr-2">
            {tickets.map(ticket => (
              <div key={ticket.id} className="p-4 bg-white/5 border border-white/5 rounded-2xl space-y-3">
                <div className="flex items-start justify-between">
                  <div>
                    <span className="text-xs font-bold text-gray-200">{ticket.customer_name}</span>
                    <span className="text-[10px] text-gray-500 ml-2">ID: {ticket.id}</span>
                  </div>
                  <span className={`inline-flex px-2 py-0.5 rounded text-[10px] font-bold uppercase ${ticket.status === 'open' ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20' : 'bg-green-500/10 text-green-400'}`}>
                    {ticket.status}
                  </span>
                </div>
                <p className="text-xs text-gray-300 font-medium">"{ticket.description}"</p>
                
                {ticket.suppress_promotions && (
                  <span className="inline-flex px-2 py-0.5 bg-red-500/10 border border-red-500/20 text-[8px] font-bold uppercase tracking-wider text-red-400 rounded">Suppressing Promos</span>
                )}
                
                {ticket.status === 'open' && (
                  <button
                    onClick={() => handleResolveTicket(ticket.id)}
                    disabled={actionLoadingId === ticket.id}
                    className="w-full py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs transition-colors duration-300 flex items-center justify-center gap-1.5"
                  >
                    {actionLoadingId === ticket.id ? (
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <Check className="w-3.5 h-3.5" />
                    )}
                    Resolve Support Case
                  </button>
                )}
              </div>
            ))}
            {tickets.length === 0 && (
              <div className="text-xs text-gray-500 text-center py-8">Ticket queue is empty.</div>
            )}
          </div>
        </div>
      </div>

      {/* Bottom Audit log trail / event logs */}
      <div className="bg-white/5 border border-white/10 rounded-3xl p-6">
        <h3 className="text-lg font-bold text-white mb-6">Cross-Agent Communication Audit Log</h3>
        
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-white/5 text-gray-400 font-semibold uppercase tracking-wider">
                <th className="py-2.5 px-4">Event ID</th>
                <th className="py-2.5 px-4">Source Agent</th>
                <th className="py-2.5 px-4">Event Route</th>
                <th className="py-2.5 px-4">Customer Context</th>
                <th className="py-2.5 px-4">Audit Payload Description</th>
                <th className="py-2.5 px-4 text-right">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5 text-gray-300 font-mono">
              {events.map(ev => (
                <tr key={ev.id} className="hover:bg-white/5 transition-colors">
                  <td className="py-3.5 px-4 text-gray-500">#{ev.id}</td>
                  <td className="py-3.5 px-4">
                    <span className="inline-flex px-2 py-0.5 rounded bg-purple-500/10 border border-purple-500/20 text-purple-400 font-bold uppercase">
                      {ev.agent_source}
                    </span>
                  </td>
                  <td className="py-3.5 px-4 font-bold text-gray-400">{ev.event_type}</td>
                  <td className="py-3.5 px-4 text-blue-400">Cust #{ev.customer_id}</td>
                  <td className="py-3.5 px-4 text-gray-300 font-sans truncate max-w-xs">{JSON.stringify(ev.payload)}</td>
                  <td className="py-3.5 px-4 text-right text-gray-500">{new Date(ev.created_at).toLocaleString()}</td>
                </tr>
              ))}
              {events.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-4 text-center text-gray-500">No events logged.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export default InsightDashboard;

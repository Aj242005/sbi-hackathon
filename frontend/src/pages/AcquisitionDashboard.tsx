import React, { useEffect, useState } from 'react';
import { Users, CreditCard, Flame, Gift, RefreshCw, Send, CheckCircle2, AlertCircle } from 'lucide-react';
import { API_URL } from '../lib/api';

interface Lead {
  customer_id: number;
  customer_name: string;
  email: string;
  location: string;
  income_band: string;
  credit_score: number;
  lead_score: number;
  existing_offers: number;
  has_active_ticket: boolean;
  account_balance: number;
}

interface Offer {
  id: number;
  customer_id: number;
  product_name: string;
  offer_text: string;
  conversion_probability: number;
  source_agent: string;
  status: string;
  created_at: string;
}

const AcquisitionDashboard = () => {
  const [leads, setLeads] = useState<Lead[]>([]);
  const [offers, setOffers] = useState<Offer[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [minCreditScore, setMinCreditScore] = useState<number>(0);
  const [incomeBand, setIncomeBand] = useState<string>('');

  // Campaign modal
  const [campaignModalOpen, setCampaignModalOpen] = useState(false);
  const [segmentFilter, setSegmentFilter] = useState('');
  const [productFocus, setProductFocus] = useState('');
  const [campaignLoading, setCampaignLoading] = useState(false);
  const [campaignMessage, setCampaignMessage] = useState<string | null>(null);

  const token = localStorage.getItem('access_token');

  const fetchData = async () => {
    setLoading(true);
    setError(null);
    try {
      // 1. Fetch leads
      let leadsUrl = `${API_URL}/admin/leads?limit=50`;
      if (minCreditScore > 0) leadsUrl += `&min_credit_score=${minCreditScore}`;
      if (incomeBand) leadsUrl += `&income_band=${incomeBand}`;

      const leadsRes = await fetch(leadsUrl, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (!leadsRes.ok) throw new Error('Failed to fetch leads');
      const leadsData = await leadsRes.json();
      setLeads(leadsData.leads || []);

      // 2. Fetch offers
      const offersRes = await fetch(`${API_URL}/admin/offers?limit=50`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (!offersRes.ok) throw new Error('Failed to fetch offers');
      const offersData = await offersRes.json();
      setOffers(offersData.offers || []);

    } catch (err: any) {
      setError(err.message || 'An error occurred fetching dashboard data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, [minCreditScore, incomeBand]);

  const handleGenerateCampaign = async (e: React.FormEvent) => {
    e.preventDefault();
    setCampaignLoading(true);
    setCampaignMessage(null);
    try {
      const res = await fetch(`${API_URL}/admin/campaigns/generate`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({
          segment_filter: segmentFilter,
          product_focus: productFocus || null,
          max_customers: 5
        })
      });

      if (!res.ok) throw new Error('Failed to start campaign generation');
      const data = await res.json();
      setCampaignMessage(data.agent_response || 'Acquisition agent completed campaign execution.');
      // Refresh offers
      fetchData();
    } catch (err: any) {
      setCampaignMessage(`Error: ${err.message}`);
    } finally {
      setCampaignLoading(false);
    }
  };

  // Stats calculation
  const totalLeads = leads.length;
  const avgCreditScore = leads.length > 0 ? Math.round(leads.reduce((acc, lead) => acc + (lead.credit_score || 0), 0) / leads.length) : 0;
  const avgLeadScore = leads.length > 0 ? (leads.reduce((acc, lead) => acc + (lead.lead_score || 0), 0) / leads.length).toFixed(2) : '0.00';
  const totalOffers = offers.length;

  return (
    <div className="space-y-8 animate-in fade-in duration-500">
      {/* Top Header Section */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-3xl font-extrabold tracking-tight bg-gradient-to-r from-white to-gray-400 bg-clip-text text-transparent">Lead Acquisition & Campaigns</h2>
          <p className="text-sm text-gray-400 mt-1">Acquisition Agent interface (Pillar 1) for automated lead scoring and personalized campaign generation.</p>
        </div>
        <div className="flex items-center gap-3">
          <button 
            onClick={() => setCampaignModalOpen(true)}
            className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-purple-600 hover:scale-[1.02] hover:shadow-[0_0_20px_rgba(37,99,235,0.3)] text-white text-sm font-bold transition-all duration-300"
          >
            Launch Acquisition Campaign
          </button>
          <button 
            onClick={fetchData} 
            className="p-2.5 rounded-xl border border-white/5 bg-white/5 hover:bg-white/10 text-gray-400 hover:text-white transition-all duration-300"
            title="Refresh Data"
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

      {/* KPI Cards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-6">
        <div className="bg-white/5 backdrop-blur-xl border border-white/10 rounded-2xl p-6 relative overflow-hidden group hover:border-white/20 transition-all duration-300">
          <div className="absolute top-0 right-0 w-24 h-24 bg-blue-500/5 rounded-bl-full pointer-events-none group-hover:scale-110 transition-transform duration-300" />
          <div className="flex items-center justify-between mb-4">
            <span className="text-xs font-bold text-gray-400 uppercase tracking-wider">Total Scored Leads</span>
            <div className="p-2 rounded-xl bg-blue-500/10 text-blue-400"><Users className="w-5 h-5" /></div>
          </div>
          <h3 className="text-3xl font-extrabold text-white">{loading ? '...' : totalLeads}</h3>
          <p className="text-xs text-gray-500 mt-2 font-medium">Currently qualified targets</p>
        </div>

        <div className="bg-white/5 backdrop-blur-xl border border-white/10 rounded-2xl p-6 relative overflow-hidden group hover:border-white/20 transition-all duration-300">
          <div className="absolute top-0 right-0 w-24 h-24 bg-purple-500/5 rounded-bl-full pointer-events-none group-hover:scale-110 transition-transform duration-300" />
          <div className="flex items-center justify-between mb-4">
            <span className="text-xs font-bold text-gray-400 uppercase tracking-wider">Avg Credit Score</span>
            <div className="p-2 rounded-xl bg-purple-500/10 text-purple-400"><CreditCard className="w-5 h-5" /></div>
          </div>
          <h3 className="text-3xl font-extrabold text-white">{loading ? '...' : avgCreditScore}</h3>
          <p className="text-xs text-gray-500 mt-2 font-medium">Credit worthiness profile</p>
        </div>

        <div className="bg-white/5 backdrop-blur-xl border border-white/10 rounded-2xl p-6 relative overflow-hidden group hover:border-white/20 transition-all duration-300">
          <div className="absolute top-0 right-0 w-24 h-24 bg-amber-500/5 rounded-bl-full pointer-events-none group-hover:scale-110 transition-transform duration-300" />
          <div className="flex items-center justify-between mb-4">
            <span className="text-xs font-bold text-gray-400 uppercase tracking-wider">Avg Lead Score</span>
            <div className="p-2 rounded-xl bg-amber-500/10 text-amber-400"><Flame className="w-5 h-5" /></div>
          </div>
          <h3 className="text-3xl font-extrabold text-white">{loading ? '...' : avgLeadScore}</h3>
          <p className="text-xs text-gray-500 mt-2 font-medium">Out of 1.0 maximum propensity</p>
        </div>

        <div className="bg-white/5 backdrop-blur-xl border border-white/10 rounded-2xl p-6 relative overflow-hidden group hover:border-white/20 transition-all duration-300">
          <div className="absolute top-0 right-0 w-24 h-24 bg-emerald-500/5 rounded-bl-full pointer-events-none group-hover:scale-110 transition-transform duration-300" />
          <div className="flex items-center justify-between mb-4">
            <span className="text-xs font-bold text-gray-400 uppercase tracking-wider">Total Generated Offers</span>
            <div className="p-2 rounded-xl bg-emerald-500/10 text-emerald-400"><Gift className="w-5 h-5" /></div>
          </div>
          <h3 className="text-3xl font-extrabold text-white">{loading ? '...' : totalOffers}</h3>
          <p className="text-xs text-gray-500 mt-2 font-medium">Active contextual triggers</p>
        </div>
      </div>

      {/* Main Sections: Leads + Offers */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        
        {/* Scored Leads Table */}
        <div className="lg:col-span-2 bg-white/5 border border-white/10 rounded-3xl p-6 flex flex-col min-w-0">
          <div className="flex items-center justify-between mb-6">
            <h3 className="text-lg font-bold text-white">Scored Customer Leads</h3>
            
            {/* Filter controls */}
            <div className="flex items-center gap-3">
              <select 
                value={incomeBand} 
                onChange={(e) => setIncomeBand(e.target.value)}
                className="bg-black/30 border border-white/10 rounded-xl px-3 py-1.5 text-xs text-gray-300 focus:outline-none focus:border-blue-500 transition-colors"
              >
                <option value="">All Incomes</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="very_high">Very High</option>
              </select>
              <select 
                value={minCreditScore} 
                onChange={(e) => setMinCreditScore(Number(e.target.value))}
                className="bg-black/30 border border-white/10 rounded-xl px-3 py-1.5 text-xs text-gray-300 focus:outline-none focus:border-blue-500 transition-colors"
              >
                <option value="0">All Credit</option>
                <option value="600">Credit &gt; 600</option>
                <option value="700">Credit &gt; 700</option>
                <option value="750">Credit &gt; 750</option>
              </select>
            </div>
          </div>

          <div className="overflow-x-auto min-w-0">
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="border-b border-white/5 text-gray-400 font-semibold text-xs uppercase tracking-wider">
                  <th className="py-3 px-4">Name</th>
                  <th className="py-3 px-4">Location</th>
                  <th className="py-3 px-4 text-center">Credit Score</th>
                  <th className="py-3 px-4 text-center">Lead Score</th>
                  <th className="py-3 px-4 text-center">Existing Offers</th>
                  <th className="py-3 px-4 text-center">Ticket Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5 text-gray-300">
                {loading ? (
                  <tr>
                    <td colSpan={6} className="py-8 text-center text-gray-500">Retrieving qualified database profiles...</td>
                  </tr>
                ) : leads.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-8 text-center text-gray-500">No leads matching current filters.</td>
                  </tr>
                ) : leads.map(lead => (
                  <tr key={lead.customer_id} className="hover:bg-white/5 transition-colors duration-300">
                    <td className="py-4 px-4">
                      <div className="font-bold text-gray-200">{lead.customer_name}</div>
                      <div className="text-xs text-gray-500">{lead.email}</div>
                    </td>
                    <td className="py-4 px-4 text-gray-400">{lead.location}</td>
                    <td className="py-4 px-4 text-center font-bold">{lead.credit_score || 'N/A'}</td>
                    <td className="py-4 px-4 text-center">
                      <span className={`inline-flex px-2 py-0.5 rounded-md text-xs font-bold ${lead.lead_score >= 0.7 ? 'bg-red-500/10 text-red-400 border border-red-500/20' : lead.lead_score >= 0.4 ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20' : 'bg-gray-500/10 text-gray-400'}`}>
                        {lead.lead_score}
                      </span>
                    </td>
                    <td className="py-4 px-4 text-center font-semibold text-gray-400">{lead.existing_offers}</td>
                    <td className="py-4 px-4 text-center">
                      {lead.has_active_ticket ? (
                        <span className="inline-flex items-center gap-1 text-xs text-red-400 font-bold bg-red-500/5 px-2.5 py-0.5 rounded-full border border-red-500/20">Active Ticket</span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-xs text-emerald-400 font-bold bg-emerald-500/5 px-2.5 py-0.5 rounded-full border border-emerald-500/20">Clear</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Generated Offers Log */}
        <div className="bg-white/5 border border-white/10 rounded-3xl p-6 flex flex-col">
          <h3 className="text-lg font-bold text-white mb-6">Automated Agent Offers</h3>
          
          <div className="flex-1 space-y-4 overflow-y-auto max-h-[500px] pr-2">
            {loading ? (
              <div className="py-8 text-center text-gray-500 text-sm">Loading offers...</div>
            ) : offers.length === 0 ? (
              <div className="py-8 text-center text-gray-500 text-sm">No campaign offers generated yet.</div>
            ) : offers.map(offer => (
              <div key={offer.id} className="p-4 rounded-2xl bg-white/5 border border-white/5 space-y-3 hover:border-white/10 transition-colors duration-300">
                <div className="flex items-start justify-between">
                  <div>
                    <span className="text-xs font-bold px-2 py-0.5 rounded bg-blue-500/10 text-blue-400">{offer.product_name}</span>
                    <span className="text-[10px] text-gray-500 ml-2">ID: {offer.id}</span>
                  </div>
                  <span className="text-xs font-bold text-emerald-400 flex items-center gap-1">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    {(offer.conversion_probability * 100).toFixed(0)}% Conv
                  </span>
                </div>
                <p className="text-xs text-gray-300 leading-relaxed font-medium">"{offer.offer_text}"</p>
                <div className="flex items-center justify-between text-[10px] text-gray-500">
                  <span>Source: {offer.source_agent}</span>
                  <span>Status: <span className="uppercase text-gray-400 font-bold">{offer.status}</span></span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Campaign Launcher Modal */}
      {campaignModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
          <div className="w-full max-w-md bg-[#0a0a0c] border border-white/10 rounded-3xl p-8 relative shadow-2xl animate-in zoom-in-95 duration-300">
            <h3 className="text-xl font-bold text-white mb-2">Execute Acquisition Campaign</h3>
            <p className="text-xs text-gray-400 mb-6">Triggers the AI Acquisition Agent to scan matching lead segments, analyze transaction history, and dispatch offers.</p>

            <form onSubmit={handleGenerateCampaign} className="space-y-5">
              <div>
                <label className="block text-xs font-bold text-gray-400 uppercase tracking-wide mb-2">Lead Segment Filter Description</label>
                <input 
                  type="text" 
                  required
                  placeholder="e.g. High transaction count, credit score above 720"
                  value={segmentFilter}
                  onChange={(e) => setSegmentFilter(e.target.value)}
                  className="w-full bg-black/40 border border-white/10 rounded-xl px-4 py-3 text-sm text-white focus:outline-none focus:border-blue-500 transition-colors"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-gray-400 uppercase tracking-wide mb-2">Focused Banking Product</label>
                <input 
                  type="text" 
                  placeholder="e.g. SBI Credit Card Premium, Personal Loan"
                  value={productFocus}
                  onChange={(e) => setProductFocus(e.target.value)}
                  className="w-full bg-black/40 border border-white/10 rounded-xl px-4 py-3 text-sm text-white focus:outline-none focus:border-blue-500 transition-colors"
                />
              </div>

              {campaignMessage && (
                <div className="bg-blue-500/10 border border-blue-500/30 text-blue-400 p-4 rounded-xl text-xs font-medium max-h-24 overflow-y-auto">
                  {campaignMessage}
                </div>
              )}

              <div className="flex items-center gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => { setCampaignModalOpen(false); setCampaignMessage(null); }}
                  className="flex-1 py-3.5 rounded-xl border border-white/10 bg-white/5 hover:bg-white/10 text-gray-400 hover:text-white text-sm font-semibold transition-all duration-300"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={campaignLoading}
                  className="flex-1 py-3.5 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 hover:shadow-[0_0_15px_rgba(37,99,235,0.4)] text-white text-sm font-bold transition-all duration-300 disabled:opacity-50 flex items-center justify-center gap-2"
                >
                  {campaignLoading ? (
                    <>
                      <RefreshCw className="w-4 h-4 animate-spin" />
                      Processing Segment...
                    </>
                  ) : (
                    <>
                      <Send className="w-4 h-4" />
                      Deploy Campaign
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default AcquisitionDashboard;

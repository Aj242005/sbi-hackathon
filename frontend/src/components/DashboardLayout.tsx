import React, { useEffect, useState } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { LayoutDashboard, MessageSquareText, ShieldAlert, LogOut, User } from 'lucide-react';
import { API_URL } from '../lib/api';

interface DashboardLayoutProps {
  children: React.ReactNode;
}

interface UserProfile {
  name: string;
  email: string;
  role: string;
}

const DashboardLayout: React.FC<DashboardLayoutProps> = ({ children }) => {
  const navigate = useNavigate();
  const location = useLocation();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchProfile = async () => {
      const token = localStorage.getItem('access_token');
      if (!token) {
        navigate('/login');
        return;
      }

      try {
        const res = await fetch(`${API_URL}/auth/me`, {
          headers: {
            'Authorization': `Bearer ${token}`
          }
        });

        if (!res.ok) {
          throw new Error('Unauthorized');
        }

        const data = await res.json();
        setProfile(data);
      } catch (err) {
        localStorage.removeItem('access_token');
        localStorage.removeItem('refresh_token');
        localStorage.removeItem('role');
        navigate('/login');
      } finally {
        setLoading(false);
      }
    };

    fetchProfile();
  }, [navigate]);

  useEffect(() => {
    window.scrollTo(0, 0);
    // Scroll layout content container if it exists
    const mainEl = document.querySelector('main');
    if (mainEl) mainEl.scrollTop = 0;
    const contentEl = mainEl?.querySelector('.flex-1');
    if (contentEl) contentEl.scrollTop = 0;
  }, [location.pathname]);

  const handleLogout = () => {
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    localStorage.removeItem('role');
    navigate('/login');
  };

  if (loading) {
    return (
      <div className="min-h-screen w-full flex items-center justify-center bg-[#0a0a0a]">
        <div className="animate-spin h-8 w-8 text-blue-500 rounded-full border-4 border-solid border-current border-r-transparent"></div>
      </div>
    );
  }

  const role = profile?.role || 'customer';

  const menuItems = [
    {
      name: 'Voice Banking',
      path: '/banking',
      icon: MessageSquareText,
      visible: true
    },
    {
      name: 'Acquisition & Leads',
      path: '/admin/acquisition',
      icon: LayoutDashboard,
      visible: role === 'admin'
    },
    {
      name: 'Insights & Churn',
      path: '/admin/insights',
      icon: ShieldAlert,
      visible: role === 'admin'
    }
  ];

  return (
    <div className="h-screen bg-[#070708] text-gray-100 flex font-sans relative overflow-hidden">
      {/* Background glow elements */}
      <div className="absolute top-[-30%] left-[-20%] w-[800px] h-[800px] bg-blue-900/10 rounded-full blur-[150px] mix-blend-screen pointer-events-none" />
      <div className="absolute bottom-[-30%] right-[-20%] w-[900px] h-[900px] bg-purple-900/10 rounded-full blur-[180px] mix-blend-screen pointer-events-none" />

      {/* Sidebar */}
      <aside className="w-72 bg-black/30 backdrop-blur-xl border-r border-white/5 flex flex-col z-10 shrink-0">
        {/* Logo Section */}
        <div className="p-6 border-b border-white/5 flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-blue-600 to-purple-600 flex items-center justify-center shadow-lg shadow-blue-500/25">
            <svg xmlns="http://www.w3.org/2000/svg" className="w-5 h-5 text-white" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>
          </div>
          <div>
            <h1 className="font-extrabold text-lg tracking-tight bg-gradient-to-r from-white to-gray-400 bg-clip-text text-transparent">SANJOG</h1>
            <p className="text-[10px] text-gray-500 font-semibold tracking-widest uppercase">Agentic Platform</p>
          </div>
        </div>

        {/* Navigation Section */}
        <nav className="flex-1 px-4 py-6 space-y-2">
          {menuItems
            .filter(item => item.visible)
            .map(item => {
              const Icon = item.icon;
              const isActive = location.pathname === item.path;
              return (
                <button
                  key={item.path}
                  onClick={() => navigate(item.path)}
                  className={`w-full flex items-center gap-3.5 px-4 py-3 rounded-xl text-sm font-semibold transition-all duration-300 ${isActive ? 'bg-gradient-to-r from-blue-600/20 to-purple-600/10 border border-blue-500/30 text-white shadow-[0_0_15px_rgba(37,99,235,0.1)]' : 'border border-transparent text-gray-400 hover:text-gray-200 hover:bg-white/5'}`}
                >
                  <Icon className={`w-5 h-5 transition-colors duration-300 ${isActive ? 'text-blue-400' : 'text-gray-400 group-hover:text-gray-200'}`} />
                  {item.name}
                </button>
              );
            })}
        </nav>

        {/* User profile section at footer */}
        <div className="p-4 border-t border-white/5 space-y-4">
          <div className="flex items-center gap-3.5 px-2">
            <div className="w-10 h-10 rounded-full bg-white/5 border border-white/10 flex items-center justify-center">
              <User className="w-5 h-5 text-gray-400" />
            </div>
            <div className="min-w-0 flex-1">
              <h2 className="text-sm font-bold text-gray-200 truncate">{profile?.name}</h2>
              <p className="text-xs text-gray-500 truncate">{profile?.email}</p>
            </div>
          </div>
          <button
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-2 py-3 px-4 rounded-xl border border-white/5 bg-white/5 hover:bg-red-500/10 hover:border-red-500/30 text-gray-400 hover:text-red-400 font-semibold text-sm transition-all duration-300"
          >
            <LogOut className="w-4 h-4" />
            Logout Workspace
          </button>
        </div>
      </aside>

      {/* Main Content Pane */}
      <main className="flex-1 flex flex-col min-w-0 z-10 h-screen overflow-hidden">
        <header className="h-16 border-b border-white/5 flex items-center justify-between px-8 bg-black/10 backdrop-blur-md">
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-green-500 animate-pulse"></span>
            <span className="text-xs text-gray-400 font-semibold uppercase tracking-wider">Connected Port: 8004</span>
          </div>
          <div className="flex items-center gap-3">
            <span className="text-xs font-semibold px-3 py-1 bg-white/5 border border-white/10 rounded-full text-blue-400 uppercase">
              {role} Workspace
            </span>
          </div>
        </header>
        <div className="flex-1 p-8 overflow-y-auto min-h-0">
          {children}
        </div>
      </main>
    </div>
  );
};

export default DashboardLayout;

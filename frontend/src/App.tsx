import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import LoginPage from './pages/LoginPage';
import AcquisitionDashboard from './pages/AcquisitionDashboard';
import InsightDashboard from './pages/InsightDashboard';
import VoiceBanking from './pages/VoiceBanking';
import DashboardLayout from './components/DashboardLayout';
import './index.css';

// Simple Route Protectors
interface ProtectedRouteProps {
  element: React.ReactElement;
  requireAdmin?: boolean;
}

const ProtectedRoute = ({ element, requireAdmin = false }: ProtectedRouteProps) => {
  const token = localStorage.getItem('access_token');
  const role = localStorage.getItem('role');

  if (!token) {
    return <Navigate to="/login" replace />;
  }

  if (requireAdmin && role !== 'admin') {
    return <Navigate to="/banking" replace />;
  }

  return element;
};

function App() {
  return (
    <Router>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        
        <Route 
          path="/admin/acquisition" 
          element={
            <ProtectedRoute 
              requireAdmin 
              element={
                <DashboardLayout>
                  <AcquisitionDashboard />
                </DashboardLayout>
              } 
            />
          } 
        />
        
        <Route 
          path="/admin/insights" 
          element={
            <ProtectedRoute 
              requireAdmin 
              element={
                <DashboardLayout>
                  <InsightDashboard />
                </DashboardLayout>
              } 
            />
          } 
        />
        
        <Route 
          path="/banking" 
          element={
            <ProtectedRoute 
              element={
                <DashboardLayout>
                  <VoiceBanking />
                </DashboardLayout>
              } 
            />
          } 
        />
        
        <Route path="/" element={<Navigate to="/login" replace />} />
      </Routes>
    </Router>
  );
}

export default App;

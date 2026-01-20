import { useEffect } from 'react';
import { BrowserRouter, Route, Routes, Outlet } from 'react-router-dom';
import AdminShell from '@/components/AdminShell';
import LoadingBlock from '@/components/LoadingBlock';
import { initAdminAuth, useAdminAuth } from '@/stores/adminAuth';
import ContentPage from '@/pages/Content';
import CostsPage from '@/pages/Costs';
import EngagementPage from '@/pages/Engagement';
import FunnelsPage from '@/pages/Funnels';
import LoginPage from '@/pages/Login';
import NotFoundPage from '@/pages/NotFound';
import OverviewPage from '@/pages/Overview';
import ReliabilityPage from '@/pages/Reliability';
import RetentionPage from '@/pages/Retention';
import SearchQualityPage from '@/pages/SearchQuality';
import AcquisitionPage from '@/pages/Acquisition';

function AdminLayout() {
  const { loading, user, error } = useAdminAuth();

  useEffect(() => {
    void initAdminAuth();
  }, []);

  if (loading) {
    return (
      <div className="login-shell">
        <LoadingBlock label="Loading admin session..." />
      </div>
    );
  }

  if (!user) {
    return <LoginPage error={error} />;
  }

  return (
    <AdminShell userEmail={user.email ?? 'admin'}>
      <Outlet />
    </AdminShell>
  );
}

export default function App() {
  return (
    <BrowserRouter
      future={{
        v7_startTransition: true,
        v7_relativeSplatPath: true,
      }}
    >
      <Routes>
        <Route element={<AdminLayout />}>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/engagement" element={<EngagementPage />} />
          <Route path="/search-quality" element={<SearchQualityPage />} />
          <Route path="/content" element={<ContentPage />} />
          <Route path="/funnels" element={<FunnelsPage />} />
          <Route path="/retention" element={<RetentionPage />} />
          <Route path="/reliability" element={<ReliabilityPage />} />
          <Route path="/costs" element={<CostsPage />} />
          <Route path="/acquisition" element={<AcquisitionPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

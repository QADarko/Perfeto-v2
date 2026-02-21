import React from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import { ProtectedRoute } from './components/ProtectedRoute';
import { AppShell } from './components/layout/AppShell';
import { LoginPage } from './screens/LoginPage';
import { RegisterPage } from './screens/RegisterPage';
import { DashboardPage } from './screens/DashboardPage';
import { CollectionsPage } from './screens/CollectionsPage';
import { RunPage } from './screens/RunPage';
import { ReportsPage } from './screens/ReportsPage';
import { AccountPage } from './screens/AccountPage';
import { TrendsPage } from './screens/TrendsPage';
import { SchedulesPage } from './screens/SchedulesPage';

const App: React.FC = () => {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/" element={<ProtectedRoute><AppShell /></ProtectedRoute>}>
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="collections" element={<CollectionsPage />} />
        <Route path="run" element={<RunPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="trends" element={<TrendsPage />} />
        <Route path="schedules" element={<SchedulesPage />} />
        <Route path="account" element={<AccountPage />} />
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Route>
    </Routes>
  );
};

export default App;


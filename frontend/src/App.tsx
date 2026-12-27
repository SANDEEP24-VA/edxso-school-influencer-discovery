import React from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { DiagnosticsPage } from "./pages/DiagnosticsPage";
import { DiscoveredPostsPage } from "./pages/DiscoveredPostsPage";
import { DiscoveryWorkspacePage } from "./pages/DiscoveryWorkspacePage";
import { ImportsPage } from "./pages/ImportsPage";
import { ResultsDashboardPage } from "./pages/ResultsDashboardPage";
import { RunProgressPage } from "./pages/RunProgressPage";
import { SearchHistoryPage } from "./pages/SearchHistoryPage";

export const App: React.FC = () => (
  <BrowserRouter>
    <Routes>
      <Route
        path="/"
        element={
          <AppShell title="Discovery Workspace" breadcrumb="Workspace">
            <DiscoveryWorkspacePage />
          </AppShell>
        }
      />
      <Route
        path="/history"
        element={
          <AppShell title="Search History" breadcrumb="Workspace / History">
            <SearchHistoryPage />
          </AppShell>
        }
      />
      <Route
        path="/imports"
        element={
          <AppShell title="Data Imports" breadcrumb="Workspace / Imports">
            <ImportsPage />
          </AppShell>
        }
      />
      <Route
        path="/diagnostics"
        element={
          <AppShell title="System Diagnostics" breadcrumb="Workspace / Diagnostics">
            <DiagnosticsPage />
          </AppShell>
        }
      />
      <Route
        path="/results"
        element={
          <AppShell title="Ranked Influencers" breadcrumb="Workspace / Results">
            <ResultsDashboardPage />
          </AppShell>
        }
      />
      <Route
        path="/runs/:runId/progress"
        element={
          <AppShell title="Discovery Progress" breadcrumb="Workspace / Runs / Progress">
            <RunProgressPage />
          </AppShell>
        }
      />
      <Route
        path="/runs/:runId/posts"
        element={
          <AppShell title="Discovered Posts" breadcrumb="Workspace / Runs / Posts">
            <DiscoveredPostsPage />
          </AppShell>
        }
      />
      <Route
        path="/runs/:runId/results"
        element={
          <AppShell title="Ranked Influencers" breadcrumb="Workspace / Runs / Results">
            <ResultsDashboardPage />
          </AppShell>
        }
      />
    </Routes>
  </BrowserRouter>
);

export default App;

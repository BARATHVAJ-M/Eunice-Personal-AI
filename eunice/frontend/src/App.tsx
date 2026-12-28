import React from 'react';
import { EuniceStoreProvider, useEuniceStore } from './state/useEuniceStore';
import { Sidebar } from './components/Sidebar';
import { Header } from './components/Header';
import { ChatThread } from './components/ChatThread';
import { Composer } from './components/Composer';
import { TasksPage } from './components/TasksPage';
import { IntegrationsView } from './components/IntegrationsView';
import { MemoriesView } from './components/MemoriesView';
import { VaultsView } from './components/VaultsView';
import { PersonalityView } from './components/PersonalityView';
import { ApprovalModal } from './components/ApprovalModal';
import { ToastRegion } from './components/ToastRegion';

const WorkspaceShell: React.FC = () => {
  const { sidebarCollapsed, drawerOpen, activePage } = useEuniceStore();

  const shellClass = [
    'app-shell',
    sidebarCollapsed ? 'sidebar-collapsed' : '',
    drawerOpen ? 'drawer-open' : '',
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <div className={shellClass} id="app-shell">
      <Sidebar />
      <main className="workspace-main">
        <Header />
        {activePage === 'chat' && (
          <>
            <ChatThread />
            <Composer />
          </>
        )}
        {activePage === 'tasks' && <TasksPage />}
        {activePage === 'memories' && <MemoriesView />}
        {activePage === 'vaults' && <VaultsView />}
        {activePage === 'integrations' && <IntegrationsView />}
        {activePage === 'personality' && <PersonalityView />}
      </main>
      <ApprovalModal />
      <ToastRegion />
    </div>
  );
};

export const App: React.FC = () => (
  <EuniceStoreProvider>
    <WorkspaceShell />
  </EuniceStoreProvider>
);

export default App;

import React, { useState } from 'react';
import { useEuniceStore } from '../state/useEuniceStore';

export const IntegrationsView: React.FC = () => {
  const {
    mcpServers,
    mcpLoading,
    mcpToolsById,
    mcpToolsLoadingId,
    refreshMcpServers,
    loadMcpServerTools,
    disconnectMcpServer,
  } = useEuniceStore();

  const [expandedSetupId, setExpandedSetupId] = useState<string | null>(null);
  const [expandedToolsId, setExpandedToolsId] = useState<string | null>(null);

  const connectedCount = mcpServers.filter((s) => s.connected && s.token_valid !== false).length;

  const handleToggleTools = (serverId: string) => {
    if (expandedToolsId === serverId) {
      setExpandedToolsId(null);
      return;
    }
    setExpandedToolsId(serverId);
    if (!mcpToolsById[serverId]) {
      void loadMcpServerTools(serverId, false);
    }
  };

  return (
    <section className="workspace-view" id="integrations-view" aria-label="MCP Connections">
      <div className="workspace-view-inner">
        <div className="view-header">
          <div>
            <h1 className="view-title">MCP Connections</h1>
            <p className="view-subtitle">
              Connect external apps once and manage every MCP server from a single place (
              {connectedCount} of {mcpServers.length} active).
            </p>
          </div>
          <div className="view-actions">
            <button
              type="button"
              id="refresh-mcp-btn"
              className="btn-secondary btn-sm"
              disabled={mcpLoading}
              onClick={() => void refreshMcpServers()}
            >
              {mcpLoading ? 'Checking...' : 'Refresh Status'}
            </button>
          </div>
        </div>

        {mcpServers.length === 0 ? (
          <div className="empty-state">
            <p>
              {mcpLoading
                ? 'Loading MCP integrations...'
                : 'No MCP integrations found in backend registry.'}
            </p>
            <button
              type="button"
              className="btn-secondary btn-sm"
              onClick={() => void refreshMcpServers()}
            >
              Check Again
            </button>
          </div>
        ) : (
          <div className="mcp-grid">
            {mcpServers.map((server) => {
              const isConnected = Boolean(server.connected);
              const isTokenValid = server.token_valid !== false;
              const isHealthy = isConnected && isTokenValid;
              const isConfigured = Boolean(server.configured);
              const tools = mcpToolsById[server.id] ?? [];
              const showTools = expandedToolsId === server.id;
              const showSetup = expandedSetupId === server.id;

              const statusLabel = !isConfigured
                ? 'Setup Needed'
                : isHealthy
                  ? 'Connected'
                  : isConnected
                    ? 'Reconnect Needed'
                    : 'Ready';

              const statusClass = !isConfigured
                ? 'status-setup'
                : isHealthy
                  ? 'status-connected'
                  : isConnected
                    ? 'status-awaiting-approval'
                    : 'status-ready';

              return (
                <article key={server.id} className="flat-card" data-mcp-id={server.id}>
                  <div className="mcp-card-top">
                    <div>
                      <div className="mcp-card-category">
                        {server.category} · {server.transport === 'remote_http' ? 'Remote' : 'Local MCP'}
                      </div>
                      <h2 className="flat-card-title">{server.name}</h2>
                    </div>
                    <span className={`status-pill ${statusClass}`}>{statusLabel}</span>
                  </div>

                  <p className="flat-card-meta">{server.description}</p>

                  {server.scopes.length > 0 && (
                    <div className="flat-card-meta">
                      Scopes: {server.scopes.slice(0, 3).join(', ')}
                      {server.scopes.length > 3 ? ` +${server.scopes.length - 3} more` : ''}
                    </div>
                  )}

                  <div className="flat-card-actions">
                    {isHealthy ? (
                      <>
                        <button
                          type="button"
                          className="btn-secondary btn-sm"
                          onClick={() => handleToggleTools(server.id)}
                        >
                          {showTools
                            ? 'Hide Tools'
                            : server.tools_count != null
                              ? `Tools (${server.tools_count})`
                              : 'Inspect Tools'}
                        </button>
                        <button
                          type="button"
                          className="btn-danger-ghost btn-sm"
                          onClick={() => void disconnectMcpServer(server.id)}
                        >
                          Disconnect
                        </button>
                      </>
                    ) : isConfigured ? (
                      <a
                        className="btn-primary btn-sm"
                        href={server.login_path}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        {isConnected ? 'Reconnect' : 'Connect'}
                      </a>
                    ) : (
                      <button
                        type="button"
                        className="btn-secondary btn-sm"
                        onClick={() => setExpandedSetupId(showSetup ? null : server.id)}
                      >
                        {showSetup ? 'Hide Setup' : 'How to Setup'}
                      </button>
                    )}

                    {isConnected && !isHealthy && (
                      <button
                        type="button"
                        className="btn-danger-ghost btn-sm"
                        onClick={() => void disconnectMcpServer(server.id)}
                      >
                        Reset Token
                      </button>
                    )}
                  </div>

                  {showSetup && server.setup_hint && (
                    <div className="mcp-setup-box">
                      <div>{server.setup_hint}</div>
                      {server.redirect_uri && (
                        <div style={{ marginTop: 6 }}>
                          Callback URL: <code>{server.redirect_uri}</code>
                        </div>
                      )}
                    </div>
                  )}

                  {showTools && (
                    <div className="mcp-tools-list">
                      {mcpToolsLoadingId === server.id ? (
                        <div className="flat-card-meta">Loading MCP tools...</div>
                      ) : tools.length === 0 ? (
                        <div className="flat-card-meta">No tools returned yet.</div>
                      ) : (
                        tools.map((tool) => (
                          <div key={tool.name} className="mcp-tool-row">
                            <span className="mcp-tool-name">{tool.name}</span>
                            {tool.description && (
                              <span className="flat-card-meta">{tool.description}</span>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
};

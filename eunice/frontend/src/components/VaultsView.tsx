import React, { useState } from 'react';
import { useEuniceStore } from '../state/useEuniceStore';

export const VaultsView: React.FC = () => {
  const {
    vaults,
    vaultsLoading,
    vaultBusyId,
    vaultPreview,
    vaultFilesById,
    vaultError,
    loadVaults,
    previewStudyVault,
    clearVaultPreview,
    approveAndAddVault,
    syncStudyVault,
    summarizeStudyVault,
    loadVaultFiles,
    deleteStudyVault,
    askVaultInChat,
  } = useEuniceStore();

  const [pathInput, setPathInput] = useState<string>('');
  const [nameInput, setNameInput] = useState<string>('');
  const [expandedVaultId, setExpandedVaultId] = useState<string | null>(null);

  const handleToggleFiles = (vaultId: string) => {
    if (expandedVaultId === vaultId) {
      setExpandedVaultId(null);
      return;
    }
    setExpandedVaultId(vaultId);
    if (!vaultFilesById[vaultId]) {
      void loadVaultFiles(vaultId);
    }
  };

  return (
    <section className="workspace-view" id="vaults-view" aria-label="Study Vaults">
      <div className="workspace-view-inner">
        <div className="view-header">
          <div>
            <h1 className="view-title">Study Vaults</h1>
            <p className="view-subtitle">
              Grant read-only access to local document folders (PDF, MD, TXT) for cited study Q&amp;A.
            </p>
          </div>
          <div className="view-actions">
            <button
              type="button"
              className="btn-secondary btn-sm"
              disabled={vaultsLoading}
              onClick={() => void loadVaults()}
            >
              {vaultsLoading ? 'Loading...' : 'Refresh'}
            </button>
          </div>
        </div>

        <form
          id="vault-form"
          className="flat-card"
          onSubmit={(e) => {
            e.preventDefault();
            void approveAndAddVault(pathInput, nameInput, false).then((ok) => {
              if (ok) {
                setPathInput('');
                setNameInput('');
              }
            });
          }}
        >
          <div className="inline-form-row">
            <input
              type="text"
              id="vault-path-input"
              className="input-field"
              value={pathInput}
              onChange={(e) => {
                setPathInput(e.target.value);
                if (vaultPreview) clearVaultPreview();
              }}
              placeholder="Folder path (e.g. D:\Study\OS_Notes)"
              aria-label="Study vault folder path"
            />
            <input
              type="text"
              id="vault-name-input"
              className="input-field"
              style={{ maxWidth: 200 }}
              value={nameInput}
              onChange={(e) => setNameInput(e.target.value)}
              placeholder="Vault name (optional)"
              aria-label="Study vault display name"
            />
            <button
              type="button"
              id="vault-preview-btn"
              className="btn-secondary"
              disabled={vaultBusyId !== null || !pathInput.trim()}
              onClick={() => void previewStudyVault(pathInput)}
            >
              {vaultBusyId === 'preview' ? 'Scanning...' : 'Preview Folder'}
            </button>
            <button
              type="submit"
              id="vault-add-btn"
              className="btn-primary"
              disabled={vaultBusyId !== null || !pathInput.trim()}
            >
              {vaultBusyId === 'add' ? 'Indexing...' : 'Approve & Index'}
            </button>
          </div>

          {vaultError && (
            <p className="form-error" role="alert">
              {vaultError}
            </p>
          )}

          {vaultPreview && (
            <div className="mcp-setup-box" id="vault-preview-box">
              <strong>
                Preview: {vaultPreview.eligible_count ?? vaultPreview.file_count ?? 0} file(s) ·{' '}
                {(vaultPreview.total_size_mb ?? vaultPreview.total_mb ?? 0).toFixed(2)} MB
              </strong>
              {Array.isArray(vaultPreview.warnings) && vaultPreview.warnings.length > 0 && (
                <div style={{ marginTop: 4, color: 'var(--status-elevated-text)' }}>
                  {vaultPreview.warnings.join(' · ')}
                </div>
              )}
              <div className="sub-file-list" style={{ marginTop: 6 }}>
                {(vaultPreview.files ?? []).slice(0, 8).map((f, idx) => (
                  <div key={idx} className="sub-file-row">
                    <span>{f.relative_path || f.filename}</span>
                    {f.size_bytes != null && <span>{Math.round(f.size_bytes / 1024)} KB</span>}
                  </div>
                ))}
              </div>
            </div>
          )}
        </form>

        <div className="list-stack" id="vaults-list">
          {vaults.length === 0 ? (
            <div className="empty-state">
              <p>No study vaults added yet. Enter a local study folder path above to preview and index it.</p>
            </div>
          ) : (
            vaults.map((vault) => {
              const files = vaultFilesById[vault.vault_id] ?? [];
              const isExpanded = expandedVaultId === vault.vault_id;
              const isBusy = vaultBusyId === vault.vault_id;
              const chunks = vault.total_chunks ?? vault.chunk_count ?? 0;

              return (
                <article key={vault.vault_id} className="flat-card">
                  <div className="flat-card-head">
                    <div>
                      <h2 className="flat-card-title">{vault.name}</h2>
                      <div className="flat-card-meta">{vault.root_path}</div>
                      <div className="flat-card-meta" style={{ marginTop: 4 }}>
                        {vault.file_count ?? 0} file(s) · {vault.total_pages ?? 0} page(s) · {chunks}{' '}
                        chunk(s)
                      </div>
                    </div>
                    <div className="flat-card-actions">
                      <button
                        type="button"
                        className="btn-primary btn-sm"
                        onClick={() => askVaultInChat(vault)}
                      >
                        Ask in Chat
                      </button>
                      <button
                        type="button"
                        className="btn-secondary btn-sm"
                        disabled={isBusy}
                        onClick={() => void summarizeStudyVault(vault.vault_id)}
                      >
                        {isBusy ? 'Working...' : 'Summarize'}
                      </button>
                      <button
                        type="button"
                        className="btn-secondary btn-sm"
                        disabled={isBusy}
                        onClick={() => void syncStudyVault(vault.vault_id)}
                      >
                        Sync
                      </button>
                      <button
                        type="button"
                        className="btn-ghost btn-sm"
                        onClick={() => handleToggleFiles(vault.vault_id)}
                      >
                        {isExpanded ? 'Hide Files' : 'Files'}
                      </button>
                      <button
                        type="button"
                        className="btn-danger-ghost btn-sm"
                        disabled={isBusy}
                        onClick={() => void deleteStudyVault(vault.vault_id)}
                      >
                        Remove
                      </button>
                    </div>
                  </div>

                  {isExpanded && (
                    <div className="sub-file-list">
                      {files.length === 0 ? (
                        <div className="flat-card-meta">No indexed files recorded.</div>
                      ) : (
                        files.map((f, idx) => (
                          <div key={f.file_id || idx} className="sub-file-row">
                            <span>{f.relative_path || f.filename}</span>
                            <span>
                              {f.page_count ?? 0} pg · {f.chunk_count ?? 0} chunks
                              {f.warning_text ? ` · ${f.warning_text}` : ''}
                            </span>
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </article>
              );
            })
          )}
        </div>
      </div>
    </section>
  );
};

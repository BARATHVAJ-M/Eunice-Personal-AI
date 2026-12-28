function clipText(text: string, maxLen: number): string {
  const s = String(text || '');
  if (s.length <= maxLen) return s;
  return `${s.slice(0, Math.max(0, maxLen - 3)).replace(/\s+$/, '')}...`;
}

function collapseAndClip(text: unknown, maxLen: number): string {
  return clipText(String(text ?? '').replace(/\s+/g, ' ').trim(), maxLen);
}

function formatVaultEntries(entries: unknown[], maxEntries = 3): string {
  const limit = Math.min(entries.length, maxEntries);
  const parts: string[] = [];
  for (let i = 0; i < limit; i += 1) {
    const item = entries[i] as Record<string, unknown> | null;
    if (!item || typeof item !== 'object') {
      const scalar = collapseAndClip(item, 90);
      if (scalar) parts.push(scalar);
      continue;
    }
    const name = String(item.filename || item.relative_path || item.title || item.name || '');
    const ref = item.page_num
      ? ` (p. ${String(item.page_num)})`
      : item.page_count
        ? ` (${String(item.page_count)}p)`
        : '';
    const snippet = collapseAndClip(
      item.summary || item.excerpt || item.text || item.message || '',
      110,
    );
    const line =
      (name ? name + ref : ref.trim()) + (snippet ? (name || ref ? ': ' : '') + snippet : '');
    if (line) parts.push(line);
  }
  if (entries.length > limit) {
    parts.push(`(+${entries.length - limit} more)`);
  }
  return parts.join('; ');
}

function formatScalarOrShallow(val: unknown): string {
  if (val === undefined || val === null || val === '') return '';
  if (Array.isArray(val)) {
    const items = val
      .slice(0, 4)
      .map((item) => {
        if (item && typeof item === 'object') {
          const rec = item as Record<string, unknown>;
          return collapseAndClip(
            rec.filename || rec.relative_path || rec.title || rec.name || JSON.stringify(rec),
            60,
          );
        }
        return collapseAndClip(item, 60);
      })
      .filter(Boolean);
    if (val.length > 4) items.push(`(+${val.length - 4} more)`);
    return items.join(', ');
  }
  if (typeof val === 'object') {
    const entries = Object.entries(val as Record<string, unknown>)
      .slice(0, 4)
      .map(([k, v]) => `${k}: ${collapseAndClip(typeof v === 'object' ? JSON.stringify(v) : v, 40)}`);
    return entries.join(', ');
  }
  return collapseAndClip(val, 90);
}

/**
 * Formats step outputs (Study Vault responses, telemetry dicts, plain strings, arrays)
 * cleanly for UI rendering without ever producing "[object Object]".
 */
export function formatStepOutput(output: unknown): string {
  if (output === undefined || output === null) return '';
  if (typeof output !== 'object') {
    return clipText(String(output), 280);
  }
  if (Array.isArray(output)) {
    if (!output.length) return '';
    return clipText(formatVaultEntries(output, 4) || JSON.stringify(output), 280);
  }

  const obj = output as Record<string, unknown>;

  if (typeof obj.vault_id === 'string' || typeof obj.vault_name === 'string' || Array.isArray(obj.matches) || Array.isArray(obj.summaries)) {
    const parts: string[] = [];
    if (obj.vault_name || obj.name) parts.push(String(obj.vault_name || obj.name));
    if (typeof obj.document_count === 'number') parts.push(`${obj.document_count} docs`);
    if (typeof obj.indexed_files === 'number') parts.push(`${obj.indexed_files} files indexed`);
    if (Array.isArray(obj.summaries) && obj.summaries.length > 0) {
      parts.push(formatVaultEntries(obj.summaries, 3));
    } else if (Array.isArray(obj.matches) && obj.matches.length > 0) {
      parts.push(formatVaultEntries(obj.matches, 3));
    }
    if (parts.length > 0) return clipText(parts.filter(Boolean).join(' · '), 320);
  }

  if (typeof obj.message === 'string' && obj.message.trim()) {
    return clipText(obj.message.trim(), 280);
  }
  if (typeof obj.summary === 'string' && obj.summary.trim()) {
    return clipText(obj.summary.trim(), 280);
  }

  const flatParts = Object.entries(obj)
    .filter(([k]) => k !== 'context_block')
    .slice(0, 6)
    .map(([k, v]) => {
      const formatted = formatScalarOrShallow(v);
      return formatted ? `${k}: ${formatted}` : '';
    })
    .filter(Boolean);

  return clipText(flatParts.join(' · ') || JSON.stringify(obj), 320);
}

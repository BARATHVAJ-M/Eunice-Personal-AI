function escapeHtml(str: unknown): string {
  return String(str == null ? '' : str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function isSafeHref(escapedUrl: string): boolean {
  if (!escapedUrl) return false;
  if (/(&quot;|&#39;|&lt;|&gt;|\s)/.test(escapedUrl)) return false;
  const unescapedAmp = escapedUrl.replace(/&amp;/g, '&');
  if (/[\u0000-\u001F\u007F]/.test(unescapedAmp)) return false;
  return /^(https?:\/\/|mailto:)/i.test(unescapedAmp);
}

function renderEmphasis(escapedText: string): string {
  let out = escapedText;
  out = out.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
  out = out.replace(/(^|[^a-zA-Z0-9])__([^_\n]+)__(?=[^a-zA-Z0-9]|$)/g, '$1<strong>$2</strong>');
  out = out.replace(/\*([^*\n]+)\*/g, '<em>$1</em>');
  out = out.replace(/(^|[^a-zA-Z0-9])_([^_\n]+)_(?=[^a-zA-Z0-9]|$)/g, '$1<em>$2</em>');
  return out;
}

function renderInline(rawText: string): string {
  let escaped = escapeHtml(rawText);
  const codeTokens: string[] = [];
  const linkTokens: string[] = [];

  escaped = escaped.replace(/`([^`\n]+)`/g, (_m, codeContent: string) => {
    const token = `\u0000CODE${codeTokens.length}\u0000`;
    codeTokens.push(`<code>${codeContent}</code>`);
    return token;
  });

  escaped = escaped.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (full, label: string, url: string) => {
    if (!isSafeHref(url)) return full;
    const token = `\u0000LINK${linkTokens.length}\u0000`;
    linkTokens.push(
      `<a href="${url}" target="_blank" rel="noopener noreferrer">${renderEmphasis(label)}</a>`,
    );
    return token;
  });

  escaped = renderEmphasis(escaped);

  escaped = escaped.replace(/\u0000LINK(\d+)\u0000/g, (_m, idx: string) => linkTokens[Number(idx)] ?? '');
  escaped = escaped.replace(/\u0000CODE(\d+)\u0000/g, (_m, idx: string) => codeTokens[Number(idx)] ?? '');
  return escaped;
}

function buildCodeBlockHtml(lang: string, codeLines: string[]): string {
  const safeLang = escapeHtml((lang || 'text').trim() || 'text');
  const safeCode = escapeHtml(codeLines.join('\n'));
  return (
    '<div class="code-block-wrap">' +
    '<div class="code-block-header">' +
    `<span class="code-lang">${safeLang}</span>` +
    '<button type="button" class="btn-copy-code">Copy</button>' +
    '</div>' +
    `<pre><code>${safeCode}</code></pre>` +
    '</div>'
  );
}

function renderBlocks(lines: string[]): string {
  const html: string[] = [];
  let i = 0;
  const n = lines.length;

  while (i < n) {
    const line = lines[i];
    if (/^\s*$/.test(line)) {
      i += 1;
      continue;
    }

    const headingMatch = line.match(/^\s{0,3}(#{1,6})\s+(.*)$/);
    if (headingMatch) {
      const level = Math.min(headingMatch[1].length, 3);
      html.push(`<h${level}>${renderInline(headingMatch[2].trim())}</h${level}>`);
      i += 1;
      continue;
    }

    if (/^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/.test(line)) {
      html.push('<hr>');
      i += 1;
      continue;
    }

    if (/^\s{0,3}>\s?/.test(line)) {
      const quoteLines: string[] = [];
      while (i < n && /^\s{0,3}>\s?/.test(lines[i])) {
        quoteLines.push(lines[i].replace(/^\s{0,3}>\s?/, ''));
        i += 1;
      }
      html.push(`<blockquote>${renderBlocks(quoteLines)}</blockquote>`);
      continue;
    }

    if (/^\s{0,3}[-*+]\s+/.test(line)) {
      const ulItems: string[] = [];
      while (i < n && /^\s{0,3}[-*+]\s+/.test(lines[i])) {
        ulItems.push(`<li>${renderInline(lines[i].replace(/^\s{0,3}[-*+]\s+/, ''))}</li>`);
        i += 1;
      }
      html.push(`<ul>${ulItems.join('')}</ul>`);
      continue;
    }

    if (/^\s{0,3}\d+\.\s+/.test(line)) {
      const olItems: string[] = [];
      while (i < n && /^\s{0,3}\d+\.\s+/.test(lines[i])) {
        olItems.push(`<li>${renderInline(lines[i].replace(/^\s{0,3}\d+\.\s+/, ''))}</li>`);
        i += 1;
      }
      html.push(`<ol>${olItems.join('')}</ol>`);
      continue;
    }

    const paraLines: string[] = [];
    while (
      i < n &&
      !/^\s*$/.test(lines[i]) &&
      !/^\s{0,3}#{1,6}\s+/.test(lines[i]) &&
      !/^\s{0,3}>\s?/.test(lines[i]) &&
      !/^\s{0,3}[-*+]\s+/.test(lines[i]) &&
      !/^\s{0,3}\d+\.\s+/.test(lines[i]) &&
      !/^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/.test(lines[i])
    ) {
      paraLines.push(lines[i]);
      i += 1;
    }
    if (paraLines.length) {
      html.push(`<p>${paraLines.map(renderInline).join('<br>')}</p>`);
    }
  }
  return html.join('');
}

export function renderMarkdownHtml(text: string): string {
  const source = String(text ?? '')
    .replace(/\r\n/g, '\n')
    .replace(/\r/g, '\n');

  if (!source) return '';

  const lines = source.split('\n');
  const output: string[] = [];
  let textBuffer: string[] = [];
  let inCode = false;
  let codeLang = 'text';
  let codeBuffer: string[] = [];

  for (const line of lines) {
    if (!inCode) {
      const openMatch = line.match(/^\s{0,3}```([a-zA-Z0-9_+#.-]*)\s*$/);
      if (openMatch) {
        if (textBuffer.length) {
          output.push(renderBlocks(textBuffer));
          textBuffer = [];
        }
        inCode = true;
        codeLang = openMatch[1] || 'text';
        codeBuffer = [];
        continue;
      }
      textBuffer.push(line);
    } else {
      if (/^\s{0,3}```\s*$/.test(line)) {
        output.push(buildCodeBlockHtml(codeLang, codeBuffer));
        inCode = false;
        codeLang = 'text';
        codeBuffer = [];
        continue;
      }
      codeBuffer.push(line);
    }
  }

  if (inCode) {
    output.push(buildCodeBlockHtml(codeLang, codeBuffer));
  } else if (textBuffer.length) {
    output.push(renderBlocks(textBuffer));
  }

  return output.join('');
}

export function stripMarkdownForSpeech(text: string): string {
  return String(text || '')
    .replace(/```[\s\S]*?```/g, ' Code block omitted. ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/!\[([^\]]*)\]\([^)]+\)/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/^#{1,6}\s+/gm, '')
    .replace(/[*_~>-]{1,3}/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

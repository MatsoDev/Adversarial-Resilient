'use strict';
// Safe, dependency-free Markdown-to-DOM renderer (no innerHTML, no raw HTML passthrough).
(() => {
  const ALLOWED_LINK_HOSTS = new Set(['github.com']);

  function safeUrl(raw) {
    try {
      const parsed = new URL(String(raw || '').trim());
      if (parsed.protocol !== 'https:' || parsed.username || parsed.password) return null;
      if (!ALLOWED_LINK_HOSTS.has(parsed.hostname)) return null;
      return parsed.href;
    } catch (_) {
      return null;
    }
  }

  function appendInline(doc, parent, text) {
    const pattern = /(`[^`]+`|\*\*[^*]+\*\*|\*[^*\n]+\*|\[[^\]]+\]\([^)]+\))/g;
    let cursor = 0;
    let match;
    while ((match = pattern.exec(text)) !== null) {
      if (match.index > cursor) {
        parent.appendChild(doc.createTextNode(text.slice(cursor, match.index)));
      }
      const token = match[0];
      if (token.startsWith('`')) {
        const code = doc.createElement('code');
        code.textContent = token.slice(1, -1);
        parent.appendChild(code);
      } else if (token.startsWith('**')) {
        const strong = doc.createElement('strong');
        strong.textContent = token.slice(2, -2);
        parent.appendChild(strong);
      } else if (token.startsWith('*')) {
        const em = doc.createElement('em');
        em.textContent = token.slice(1, -1);
        parent.appendChild(em);
      } else {
        const linkMatch = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(token);
        if (linkMatch) {
          const href = safeUrl(linkMatch[2]);
          if (href) {
            const anchor = doc.createElement('a');
            anchor.setAttribute('href', href);
            anchor.setAttribute('rel', 'noopener noreferrer');
            anchor.textContent = linkMatch[1];
            parent.appendChild(anchor);
          } else if (/^`[^`]+`$/.test(linkMatch[1])) {
            const code = doc.createElement('code');
            code.textContent = linkMatch[1].slice(1, -1);
            parent.appendChild(code);
          } else {
            parent.appendChild(doc.createTextNode(linkMatch[1]));
          }
        }
      }
      cursor = pattern.lastIndex;
    }
    if (cursor < text.length) {
      parent.appendChild(doc.createTextNode(text.slice(cursor)));
    }
  }

  function splitTableRow(line) {
    return line
      .trim()
      .replace(/^\|/, '')
      .replace(/\|$/, '')
      .split('|')
      .map(cell => cell.trim());
  }

  function isSeparatorRow(line) {
    return /^\|?(\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?$/.test(line.trim());
  }

  function parseMarkdown(source) {
    const lines = String(source ?? '').replace(/\r\n/g, '\n').split('\n');
    const blocks = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (!line.trim()) {
        i += 1;
        continue;
      }
      if (/^```/.test(line.trim())) {
        const lang = line.trim().slice(3).trim();
        const codeLines = [];
        i += 1;
        while (i < lines.length && !/^```/.test(lines[i].trim())) {
          codeLines.push(lines[i]);
          i += 1;
        }
        i += 1;
        blocks.push({type: 'code', lang, text: codeLines.join('\n')});
        continue;
      }
      const heading = /^(#{1,4})\s+(.*)$/.exec(line.trim());
      if (heading) {
        blocks.push({type: 'heading', level: heading[1].length, text: heading[2].trim()});
        i += 1;
        continue;
      }
      if (/^---+$/.test(line.trim())) {
        blocks.push({type: 'hr'});
        i += 1;
        continue;
      }
      if (line.trim().startsWith('>')) {
        const quoteLines = [];
        while (i < lines.length && lines[i].trim().startsWith('>')) {
          quoteLines.push(lines[i].trim().replace(/^>\s?/, ''));
          i += 1;
        }
        blocks.push({type: 'blockquote', text: quoteLines.join(' ')});
        continue;
      }
      if (line.includes('|') && i + 1 < lines.length && isSeparatorRow(lines[i + 1])) {
        const header = splitTableRow(line);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
          rows.push(splitTableRow(lines[i]));
          i += 1;
        }
        blocks.push({type: 'table', header, rows});
        continue;
      }
      if (/^[-*]\s+/.test(line.trim())) {
        const items = [];
        while (i < lines.length && /^[-*]\s+/.test(lines[i].trim())) {
          items.push(lines[i].trim().replace(/^[-*]\s+/, ''));
          i += 1;
        }
        blocks.push({type: 'ul', items});
        continue;
      }
      if (/^\d+\.\s+/.test(line.trim())) {
        const items = [];
        while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
          items.push(lines[i].trim().replace(/^\d+\.\s+/, ''));
          i += 1;
        }
        blocks.push({type: 'ol', items});
        continue;
      }
      const imageMatch = /^!\[([^\]]*)\]\((?:\.\.\/)?figures\/([a-z0-9_]+)\.png\)$/.exec(line.trim());
      if (imageMatch) {
        blocks.push({type: 'figure', alt: imageMatch[1].trim(), id: imageMatch[2]});
        i += 1;
        continue;
      }
      const paraLines = [];
      while (
        i < lines.length &&
        lines[i].trim() &&
        !/^(```|#{1,4}\s+|---+$|>|[-*]\s+|\d+\.\s+|!\[[^\]]*\]\()/.test(lines[i].trim()) &&
        !(lines[i].includes('|') && i + 1 < lines.length && isSeparatorRow(lines[i + 1]))
      ) {
        paraLines.push(lines[i].trim());
        i += 1;
      }
      if (paraLines.length) {
        blocks.push({type: 'paragraph', text: paraLines.join(' ')});
      } else {
        i += 1;
      }
    }
    return blocks;
  }

  function renderMarkdownToFragment(source, doc = document) {
    const fragment = doc.createDocumentFragment();
    const blocks = parseMarkdown(source);
    for (const block of blocks) {
      if (block.type === 'heading') {
        const level = Math.min(4, Math.max(2, block.level + 1));
        const el = doc.createElement(`h${level}`);
        appendInline(doc, el, block.text);
        fragment.appendChild(el);
      } else if (block.type === 'paragraph') {
        const p = doc.createElement('p');
        appendInline(doc, p, block.text);
        fragment.appendChild(p);
      } else if (block.type === 'code') {
        const pre = doc.createElement('pre');
        pre.setAttribute('data-evidence', '');
        pre.setAttribute('tabindex', '0');
        const code = doc.createElement('code');
        code.textContent = block.text;
        pre.appendChild(code);
        fragment.appendChild(pre);
      } else if (block.type === 'blockquote') {
        const quote = doc.createElement('blockquote');
        quote.className = 'scope-note';
        appendInline(doc, quote, block.text);
        fragment.appendChild(quote);
      } else if (block.type === 'figure') {
        const figure = doc.createElement('figure');
        figure.className = 'figure-card markdown-figure';
        figure.setAttribute('data-figure-id', block.id);
        figure.setAttribute('data-figure-alt', block.alt || block.id);
        const slot = doc.createElement('div');
        slot.className = 'figure-slot loading';
        slot.textContent = 'Loading figure…';
        figure.appendChild(slot);
        if (block.alt) {
          const caption = doc.createElement('figcaption');
          caption.textContent = block.alt;
          figure.appendChild(caption);
        }
        fragment.appendChild(figure);
      } else if (block.type === 'hr') {
        fragment.appendChild(doc.createElement('hr'));
      } else if (block.type === 'ul' || block.type === 'ol') {
        const list = doc.createElement(block.type);
        for (const itemText of block.items) {
          const li = doc.createElement('li');
          appendInline(doc, li, itemText);
          list.appendChild(li);
        }
        fragment.appendChild(list);
      } else if (block.type === 'table') {
        const wrap = doc.createElement('div');
        wrap.className = 'table-wrap';
        wrap.setAttribute('tabindex', '0');
        wrap.setAttribute('role', 'region');
        wrap.setAttribute('aria-label', 'Document table');
        const table = doc.createElement('table');
        const thead = doc.createElement('thead');
        const headRow = doc.createElement('tr');
        for (const cell of block.header) {
          const th = doc.createElement('th');
          th.setAttribute('scope', 'col');
          appendInline(doc, th, cell);
          headRow.appendChild(th);
        }
        thead.appendChild(headRow);
        table.appendChild(thead);
        const tbody = doc.createElement('tbody');
        for (const row of block.rows) {
          const tr = doc.createElement('tr');
          for (let c = 0; c < block.header.length; c += 1) {
            const td = doc.createElement('td');
            appendInline(doc, td, row[c] ?? '');
            tr.appendChild(td);
          }
          tbody.appendChild(tr);
        }
        table.appendChild(tbody);
        wrap.appendChild(table);
        fragment.appendChild(wrap);
      }
    }
    return fragment;
  }

  const api = Object.freeze({parseMarkdown, renderMarkdownToFragment, safeUrl});
  if (typeof module !== 'undefined') module.exports = api;
  if (typeof window !== 'undefined') window.ARSM_MARKDOWN = api;
})();

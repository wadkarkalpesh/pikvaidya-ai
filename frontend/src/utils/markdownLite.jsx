import React from 'react';

function renderInline(text, keyPrefix = 'il') {
  if (!text) return null;
  // Split by **bold**, *italic*, or `code`
  const tokens = text.split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g);
  return tokens.map((part, idx) => {
    if (!part) return null;
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return <strong key={`${keyPrefix}-${idx}`}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return <em key={`${keyPrefix}-${idx}`}>{part.slice(1, -1)}</em>;
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code key={`${keyPrefix}-${idx}`} className="md-inline-code">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={`${keyPrefix}-${idx}`}>{part}</React.Fragment>;
  });
}

export function MarkdownLite({ text }) {
  if (!text) return null;
  const lines = String(text).replace(/\r\n/g, '\n').split('\n');
  const blocks = [];
  let listItems = [];
  let listType = null;
  let olStart = 1;
  let tableRows = [];
  let inCodeBlock = false;
  let codeLines = [];

  const flushTable = (keyIdx) => {
    if (tableRows.length === 0) return;
    const parseCells = (row) =>
      row
        .replace(/^\|/, '')
        .replace(/\|$/, '')
        .split('|')
        .map((c) => c.trim());
    const headers = parseCells(tableRows[0]);
    const hasSep = tableRows.length > 1 && /^[\s|:-]+$/.test(tableRows[1].replace(/\|/g, ''));
    const bodyRows = (hasSep ? tableRows.slice(2) : tableRows.slice(1)).map(parseCells);
    blocks.push(
      <div key={`tbl-${keyIdx}`} className="md-table-wrap">
        <table className="md-table">
          <thead>
            <tr>
              {headers.map((h, i) => (
                <th key={i}>{renderInline(h, `th-${keyIdx}-${i}`)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {bodyRows.map((cells, ri) => (
              <tr key={ri}>
                {cells.map((c, ci) => (
                  <td key={ci}>{renderInline(c, `td-${keyIdx}-${ri}-${ci}`)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
    tableRows = [];
  };

  const flushList = (keyIdx) => {
    if (listItems.length === 0) return;
    if (listType === 'ol') {
      blocks.push(
        <ol key={`ol-${keyIdx}`} start={olStart} className="md-list md-ol">
          {listItems.map((item, i) => (
            <li key={i}>{renderInline(item, `ol-${keyIdx}-${i}`)}</li>
          ))}
        </ol>
      );
    } else {
      blocks.push(
        <ul key={`ul-${keyIdx}`} className="md-list md-ul">
          {listItems.map((item, i) => (
            <li key={i}>{renderInline(item, `ul-${keyIdx}-${i}`)}</li>
          ))}
        </ul>
      );
    }
    listItems = [];
    listType = null;
    olStart = 1;
  };

  lines.forEach((rawLine, idx) => {
    const trimmed = rawLine.trim();
    if (trimmed.startsWith('```')) {
      flushList(idx);
      flushTable(idx);
      if (inCodeBlock) {
        blocks.push(
          <pre key={`code-${idx}`} className="md-code-block">
            <code>{codeLines.join('\n')}</code>
          </pre>
        );
        codeLines = [];
        inCodeBlock = false;
      } else {
        inCodeBlock = true;
      }
      return;
    }
    if (inCodeBlock) {
      codeLines.push(rawLine);
      return;
    }
    const line = trimmed;
    if (!line) {
      flushList(idx);
      flushTable(idx);
      return;
    }

    if (line.startsWith('|') && line.endsWith('|') && line.includes('|')) {
      flushList(idx);
      tableRows.push(line);
      return;
    }
    flushTable(idx);

    const headingMatch = line.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      flushList(idx);
      const level = headingMatch[1].length;
      const content = renderInline(headingMatch[2], `h-${idx}`);
      if (level <= 2) {
        blocks.push(<h4 key={`h-${idx}`} className="md-h">{content}</h4>);
      } else {
        blocks.push(<h5 key={`h-${idx}`} className="md-h-sub">{content}</h5>);
      }
      return;
    }

    const ulMatch = line.match(/^[-*•]\s+(.+)$/);
    if (ulMatch) {
      if (listType && listType !== 'ul') flushList(idx);
      listType = 'ul';
      listItems.push(ulMatch[1]);
      return;
    }

    const olMatch = line.match(/^(\d+)[.)]\s+(.+)$/);
    if (olMatch) {
      if (listType && listType !== 'ol') flushList(idx);
      if (listType !== 'ol') olStart = parseInt(olMatch[1], 10) || 1;
      listType = 'ol';
      listItems.push(olMatch[2]);
      return;
    }

    flushList(idx);
    blocks.push(
      <p key={`p-${idx}`} className="md-p">
        {renderInline(line, `p-${idx}`)}
      </p>
    );
  });

  flushList(lines.length);
  flushTable(lines.length);

  return <div className="md-lite-root">{blocks}</div>;
}

/**
 * Download an array of objects as a clean RFC-4180 CSV file.
 */
export function exportToCsv(filename, rows, columns) {
  if (!rows || !rows.length) return;
  const cols = columns || Object.keys(rows[0]).map((key) => ({ key, label: key }));
  const escape = (val) => {
    const str = val === null || val === undefined ? '' : String(val);
    if (/[",\n\r]/.test(str)) {
      return `"${str.replace(/"/g, '""')}"`;
    }
    return str;
  };
  const header = cols.map((c) => escape(c.label)).join(',');
  const body = rows.map((row) => cols.map((c) => escape(row[c.key])).join(',')).join('\r\n');
  const blob = new Blob([`${header}\r\n${body}`], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename.endsWith('.csv') ? filename : `${filename}.csv`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

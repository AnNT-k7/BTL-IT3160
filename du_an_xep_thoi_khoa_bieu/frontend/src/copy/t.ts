import catalog from './vi.json';

const CATALOG = catalog as Record<string, string>;
const FALLBACK = 'Chưa thể hiển thị nội dung này.';

/** Render a Vietnamese template. Missing keys or placeholders never show raw keys. */
export function t(key: string, values: Record<string, string | number> = {}): string {
  const template = CATALOG[key];
  if (template === undefined) return FALLBACK;
  let missing = false;
  const text = template.replace(/\{(\w+)\}/g, (_, name: string) => {
    if (!(name in values)) {
      missing = true;
      return '';
    }
    return String(values[name]);
  });
  return missing ? FALLBACK : text;
}

export function has(key: string): boolean {
  return key in CATALOG;
}

/** Format a number with Vietnamese conventions (comma decimal separator). */
export function num(value: number, digits = 1): string {
  return new Intl.NumberFormat('vi-VN', { maximumFractionDigits: digits }).format(value);
}

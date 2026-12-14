import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

export function applicationData() {
  for (const relative of [
    '../../../../../data-collected/03-application-data/',
    '../../../../data-collected/03-application-data/',
  ]) {
    const candidate = fileURLToPath(new URL(relative, import.meta.url));
    if (existsSync(candidate)) return candidate;
  }
  throw new Error('Missing data-collected/03-application-data');
}

// Apply the Next.js lint rules to source files and skip generated output.
import { defineConfig, globalIgnores } from 'eslint/config';
import next from 'eslint-config-next/core-web-vitals';
export default defineConfig([
  ...next,
  globalIgnores(['.next/**', 'playwright-report/**', 'test-results/**', 'next-env.d.ts']),
  {
    rules: { '@next/next/no-img-element': 'off', 'react-hooks/set-state-in-effect': 'off' },
  },
]);

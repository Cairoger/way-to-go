// Run unit tests in Node.js and leave browser specs to Playwright.
import { defineConfig } from 'vitest/config';
export default defineConfig({ test: { include: ['tests/**/*.test.ts'], environment: 'node' } });

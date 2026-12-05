// @ts-check
import { defineConfig } from 'astro/config';
import sitemap from '@astrojs/sitemap';

// The canonical site URL is read from `site` so RSS, sitemap, and canonical
// tags are all derived from one source of truth. `base` stays "/" for a
// user/organization Pages site or a custom domain; set it to "/REPO" for a
// GitHub project page (see references/deployment.md).
export default defineConfig({
  site: 'https://fieldnotes.dev',
  base: '/',
  trailingSlash: 'always',
  build: {
    format: 'directory',
  },
  integrations: [sitemap()],
  markdown: {
    shikiConfig: { theme: 'github-light' },
  },
});

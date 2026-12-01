import { defineConfig, passthroughImageService } from 'astro/config';
import starlight from '@astrojs/starlight';

// GitHub Pages project site. Deploying is manual and needs the owner's authorization
// (docs/engineering/PUBLICATION.md). No analytics or external font. Pages ask not to be
// indexed unless the deployment workflow sets KARUSU_PUBLISH.
const site = 'https://mmontielpz.github.io';
const base = '/karusu';
const card = `${site}${base}/brand/social-preview.png`;

export default defineConfig({
  site,
  base,
  trailingSlash: 'always',
  image: { service: passthroughImageService() },
  // Styles travel inside each page.
  build: { inlineStylesheets: 'always' },
  integrations: [
    starlight({
      title: '< KARUSU >',
      description: 'Your Agentic Development Workspace. Experimental, pre-alpha.',
      favicon: '/brand/favicon.svg',
      head: [
        ...(process.env.KARUSU_PUBLISH === 'true'
          ? []
          : [{ tag: 'meta', attrs: { name: 'robots', content: 'noindex, nofollow' } }]),
        { tag: 'meta', attrs: { property: 'og:image', content: card } },
        { tag: 'meta', attrs: { name: 'twitter:image', content: card } },
      ],
      customCss: ['./src/styles/theme.css'],
      sidebar: [
        { label: 'KARUSU', items: ['status', 'vision', 'architecture', 'getting-started'] },
      ],
      credits: false,
      components: {
        ThemeProvider: './src/components/DarkOnly.astro',
        ThemeSelect: './src/components/DarkOnly.astro',
      },
    }),
  ],
});

import { defineConfig, passthroughImageService } from 'astro/config';
import starlight from '@astrojs/starlight';

// A local preview. No site address, analytics, external font or deployment is configured:
// publication is Milestone D in docs/ROADMAP.md and needs the owner's authorization.
export default defineConfig({
  trailingSlash: 'always',
  image: { service: passthroughImageService() },
  // Styles travel inside each page.
  build: { inlineStylesheets: 'always' },
  integrations: [
    starlight({
      title: '< KARUSU >',
      description: 'Your Agentic Development Workspace. Pre-alpha preview.',
      favicon: '/brand/favicon.svg',
      head: [{ tag: 'meta', attrs: { name: 'robots', content: 'noindex, nofollow' } }],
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

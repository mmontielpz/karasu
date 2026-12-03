import { defineConfig, passthroughImageService } from 'astro/config';
import starlight from '@astrojs/starlight';

// GitHub Pages project site. Deploying is manual and needs the owner's authorization
// (docs/engineering/PUBLICATION.md). No analytics or external font. Pages ask not to be
// indexed unless the deployment workflow sets KARASU_PUBLISH (or legacy KARUSU_PUBLISH).
const site = 'https://mmontielpz.github.io';
const base = '/karasu';
const card = `${site}${base}/brand/social-preview.png`;
const publish = process.env.KARASU_PUBLISH === 'true' || process.env.KARUSU_PUBLISH === 'true';

export default defineConfig({
  site,
  base,
  trailingSlash: 'always',
  image: { service: passthroughImageService() },
  // Styles travel inside each page so a stale or missing stylesheet never leaves it unstyled.
  build: { inlineStylesheets: 'always' },
  integrations: [
    starlight({
      title: '< KARASU >',
      description: 'Your terminal. Your agents. Your workspace. Local-first Agentic Engineering Workspace.',
      favicon: '/brand/favicon.svg',
      social: [
        { icon: 'github', label: 'GitHub', href: 'https://github.com/mmontielpz/karasu' },
      ],
      head: [
        ...(publish
          ? []
          : [{ tag: 'meta', attrs: { name: 'robots', content: 'noindex, nofollow' } }]),
        { tag: 'meta', attrs: { property: 'og:image', content: card } },
        { tag: 'meta', attrs: { name: 'twitter:image', content: card } },
      ],
      customCss: ['./src/styles/theme.css'],
      sidebar: [
        {
          label: 'KARASU',
          items: [
            { slug: 'getting-started', label: 'Getting Started' },
            { slug: 'status', label: 'Status & Evidence' },
            { slug: 'providers', label: 'Providers' },
            { slug: 'architecture', label: 'Architecture' },
            { slug: 'vision', label: 'Vision' },
            { slug: 'roadmap', label: 'Roadmap' },
            { slug: 'brand', label: 'Brand Assets' },
          ],
        },
      ],
      credits: false,
    }),
  ],
});

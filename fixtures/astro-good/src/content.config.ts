import { defineCollection, z } from 'astro:content';
import { glob } from 'astro/loaders';

/**
 * Canonical content model for a personal blog.
 *
 * Field names are shared with `.pages.yml` and the post template so that the
 * CMS, the frontmatter, and the schema can never drift apart. If you rename a
 * field here, rename it in `.pages.yml` too — `pvh validate` checks this.
 */
const blog = defineCollection({
  loader: glob({ pattern: '**/*.{md,mdx}', base: './src/content/blog' }),
  schema: z.object({
    title: z.string().min(1).max(120),
    description: z.string().max(300).default(''),
    pubDate: z.coerce.date(),
    updatedDate: z.coerce.date().optional(),
    tags: z.array(z.string()).default([]),
    draft: z.boolean().default(false),
    heroImage: z.string().optional(),
    lang: z.string().default('en'),
  }),
});

export const collections = { blog };

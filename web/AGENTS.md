# Working in web/ (the PWA)

## SvelteKit 3, not 2

Patterns copied from SvelteKit 2 projects (such as letter-tracer) break here:

- No implicit `$lib`. Use the subpath import `#lib/...` with the file extension:
  `import { x } from '#lib/radar/geometry.ts'` (`package.json` `imports`).
- No `$service-worker`. The worker lives in `src/service-worker/index.ts` with its own
  `tsconfig.json`, and reads `immutable`/`assets`/`prerendered` from `$app/manifest` and
  `version` from `$app/env`. Manifest paths are relative to the base path.
- `tsconfig.json` extends `$app/tsconfig`.

## Clear the cache before any browser test

The service worker precaches the build. After `npm run build`, restart `vite preview`,
unregister the worker, clear the caches, and check that the header's version is the one you
just built before trusting a result.

## Keep the math testable

`src/lib/radar/` stays DOM-free so Vitest can cover it and it can be replayed against
recorded clips in Node. Anything that needs the DOM or the camera goes in `src/lib/camera/`
or a component.

## Checks

```sh
npm run check && npm run lint && npm test && npm run build
```

CI (`.github/workflows/web.yml`) runs the same steps; Pages deploys only from `main` after
they pass.

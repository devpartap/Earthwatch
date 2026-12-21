# EarthWatch frontend

Read the [shared instructions](../AGENTS.md) first. Run commands from `app/`.

- Use Nuxt, Vue and TypeScript. Keep application code in `app/` within this project and static assets in `public/`.
- Use pnpm. Commit dependency changes with `pnpm-lock.yaml`. Run `pnpm build` and check affected interactions in the browser.
- Follow the [product plan](../plan/product.md) for the globe, chat and evidence panel. Keep dates, imagery and measurements aligned across views.
- Use the Python API for calculations and provider access. Display missing data, uncertainty and partial results explicitly.

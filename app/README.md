# EarthWatch frontend

The Nuxt frontend runs independently of the [Python prototype](../core/README.md). Submitting a question previews the chat layout locally. Satellite analysis through chat is [planned](../plan/product.md).

With Node.js 22.22.3 or 24.15.0 and pnpm installed, run these commands from `app/`.

```sh
pnpm install --frozen-lockfile
pnpm dev
```

Open [localhost:3000](http://localhost:3000). Drag the globe to rotate it and scroll or pinch to zoom. Focus the globe and press Space to pause or resume rotation. Press Escape or select EarthWatch to return home after submitting a question.

To build and preview locally, run

```sh
pnpm build
pnpm preview
```

## Imagery

The globe uses illustrative imagery and simulated lighting. The day and cloud maps come from [Solar System Scope](https://www.solarsystemscope.com/textures/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). They were resized to 4096 × 2048 and encoded as JPEG and WebP. A static rendering appears when WebGL 2 is unavailable.

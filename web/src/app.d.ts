// See https://svelte.dev/docs/kit/types#app.d.ts
declare global {
	namespace App {}

	/** Injected from package.json by vite.config.ts. */
	const __APP_VERSION__: string;
}

export {};

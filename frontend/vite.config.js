import { sveltekit } from '@sveltejs/kit/vite';

/** @type {import('vite').UserConfig} */
const config = {
	plugins: [sveltekit()],
	server: {
		port: 3000,
		proxy: {
			'/api': { target: 'http://localhost:8000', changeOrigin: true },
			'/socket.io': { target: 'http://localhost:8000', ws: true, changeOrigin: true },
			'/openapi.json': { target: 'http://localhost:8000', changeOrigin: true }
		}
	},
	preview: {
		port: 3000
	},
	optimizeDeps: {
		include: ['swiper', 'tippy.js']
	},
	build: {
		sourcemap: true
	}
};

export default config;

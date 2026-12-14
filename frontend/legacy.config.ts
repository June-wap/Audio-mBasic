import vite from "./vite.config";
export default {...vite, build:{outDir:".legacy/dist",rollupOptions:{input:"legacy.html"}}};

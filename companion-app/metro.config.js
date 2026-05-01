// Metro config override.
// zustand@5 ships an ESM "middleware" bundle (resolved via package.json
// `exports.import`) that references `import.meta.env`. Classic-script web
// bundles produced by Metro can't parse `import.meta`, so the whole bundle
// fails at eval before React can mount. Turning off package-exports
// resolution makes Metro fall back to zustand's `main` field (CJS build),
// which doesn't use `import.meta`.
const { getDefaultConfig } = require('expo/metro-config');

const config = getDefaultConfig(__dirname);
config.resolver.unstable_enablePackageExports = false;

module.exports = config;

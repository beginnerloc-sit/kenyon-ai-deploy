// Generates every secret a fresh install needs. Runs inside a throwaway Node container.
// Prints KEY=VALUE lines; the caller writes them into the right .env files.
const crypto = require('crypto');
const hex = (n) => crypto.randomBytes(n).toString('hex');
const out = (k, v) => console.log(`${k}=${v}`);

// LibreChat
out('CREDS_KEY', hex(32));
out('CREDS_IV', hex(16));
out('JWT_SECRET', hex(32));
out('JWT_REFRESH_SECRET', hex(32));
out('MEILI_MASTER_KEY', hex(16));
out('ADMIN_PANEL_SESSION_SECRET', hex(32));
out('LITELLM_MASTER_KEY', 'sk-' + hex(24));
out('LITELLM_DB_PASSWORD', hex(16));

// LibreChat -> code interpreter sign-in: an Ed25519 key pair (LibreChat signs, code interpreter checks)
const kid = 'kenyon-' + new Date().toISOString().slice(0, 10);
const jwt = crypto.generateKeyPairSync('ed25519');
const priv = jwt.privateKey.export({ format: 'jwk' });
out('CODEAPI_JWT_KID', kid);
out('CODEAPI_JWT_PRIVATE_JWK_JSON', JSON.stringify({ ...priv, kid, alg: 'EdDSA' }));
out('CODEAPI_JWT_JWKS_JSON', JSON.stringify({ keys: [{ crv: priv.crv, x: priv.x, kty: priv.kty, kid, alg: 'EdDSA' }] }));

// Code interpreter internal secrets
out('CODEAPI_INTERNAL_SERVICE_TOKEN', hex(32));
out('CODEAPI_EGRESS_GRANT_SECRET', hex(32));
out('CODEAPI_BRIDGE_TOKEN', hex(32));
const manifest = crypto.generateKeyPairSync('ed25519');
out('CODEAPI_EXECUTION_MANIFEST_PRIVATE_KEY', manifest.privateKey.export({ format: 'der', type: 'pkcs8' }).toString('base64'));
out('SANDBOX_EXECUTION_MANIFEST_PUBLIC_KEY', manifest.publicKey.export({ format: 'der', type: 'spki' }).toString('base64'));

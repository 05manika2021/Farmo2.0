/**
 * Frontend OTP response handling test.
 *
 * Compiles src/lib/api.ts with the project's own TypeScript, then drives
 * sendOtp() against a stubbed fetch. No network, no npm dependencies.
 *
 * Run: npm run test:otp
 */

const { execFileSync } = require('child_process');
const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');

const root = path.resolve(__dirname, '..');
const API_BASE = 'https://api.example.test/api/v1';

// ── compile src/lib/api.ts to plain CommonJS ────────────────────────────────
const outDir = fs.mkdtempSync(path.join(os.tmpdir(), 'farmo-api-test-'));
execFileSync(
  process.execPath,
  [
    path.join(root, 'node_modules', 'typescript', 'bin', 'tsc'),
    path.join(root, 'src', 'lib', 'api.ts'),
    '--outDir', outDir,
    '--module', 'commonjs',
    '--target', 'es2020',
    '--lib', 'es2020,dom',
    '--esModuleInterop',
    '--skipLibCheck',
    '--types', 'node',
  ],
  { stdio: 'inherit' },
);

process.env.NEXT_PUBLIC_API_BASE_URL = API_BASE;
const api = require(path.join(outDir, 'api.js'));

// ── fetch stub ──────────────────────────────────────────────────────────────
let responder = null;
const calls = [];

function jsonResponse(status, body) {
  const text = JSON.stringify(body);
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: 'stub',
    json: async () => JSON.parse(text),
    text: async () => text,
  };
}

function htmlResponse(status) {
  const text = '<html><body>Not Found</body></html>';
  return {
    ok: false,
    status,
    statusText: 'stub',
    json: async () => {
      throw new Error('body is not JSON');
    },
    text: async () => text,
  };
}

global.fetch = async (url, options) => {
  calls.push({ url, options });
  if (responder === 'throw') throw new Error('network down');
  return responder(url, options);
};

const results = [];
function check(name, fn) {
  try {
    fn();
    results.push(['PASS', name]);
  } catch (err) {
    results.push(['FAIL', name + ' :: ' + err.message]);
  }
}

async function run() {
  // 1. success path
  responder = () => jsonResponse(200, { success: true, demo_mode: true, demo_otp: '123456' });
  calls.length = 0;
  const ok = await api.sendOtp('9876543210');
  check('successful send returns the parsed body', () => {
    assert.strictEqual(ok.success, true);
    assert.strictEqual(ok.demo_otp, '123456');
  });
  check('request targets /auth/send-otp with the phone payload', () => {
    assert.strictEqual(calls.length, 1);
    assert.strictEqual(calls[0].url, API_BASE + '/auth/send-otp');
    assert.strictEqual(calls[0].options.method, 'POST');
    assert.strictEqual(calls[0].options.body, JSON.stringify({ phone: '9876543210' }));
    assert.strictEqual(calls[0].options.headers.get('Content-Type'), 'application/json');
  });

  // 2. FastAPI HTTPException shape
  responder = () =>
    jsonResponse(429, {
      detail: { error_code: 'OTP_RATE_LIMITED', message: 'Please wait 42 seconds' },
    });
  const rate = await api.sendOtp('9876543210');
  check('detail.error_code is surfaced to the caller', () => {
    assert.strictEqual(rate.success, false);
    assert.strictEqual(rate.error_code, 'OTP_RATE_LIMITED');
    assert.strictEqual(rate.message, 'Please wait 42 seconds');
  });

  // 3. global exception handler shape (500)
  responder = () =>
    jsonResponse(500, {
      success: false,
      detail: { error_code: 'INTERNAL_SERVER_ERROR', message: 'An unexpected error occurred. Please try again later.' },
      error: { code: 'INTERNAL_SERVER_ERROR', message: 'An unexpected error occurred. Please try again later.' },
    });
  const boom = await api.sendOtp('9876543210');
  check('500 with detail.error_code is surfaced', () => {
    assert.strictEqual(boom.error_code, 'INTERNAL_SERVER_ERROR');
  });

  // 4. legacy {error:{code}} shape only
  responder = () =>
    jsonResponse(500, {
      success: false,
      error: { code: 'INTERNAL_SERVER_ERROR', message: 'An unexpected error occurred.' },
    });
  const legacy = await api.sendOtp('9876543210');
  check('legacy error.code is surfaced', () => {
    assert.strictEqual(legacy.error_code, 'INTERNAL_SERVER_ERROR');
    assert.strictEqual(legacy.message, 'An unexpected error occurred.');
  });

  // 5. 422 validation array
  responder = () =>
    jsonResponse(422, {
      detail: [{ type: 'string_type', msg: 'Input should be a valid string', loc: ['body', 'phone'] }],
    });
  const invalid = await api.sendOtp('9876543210');
  check('422 validation errors become a coded result', () => {
    assert.strictEqual(invalid.error_code, 'VALIDATION_ERROR');
    assert.strictEqual(invalid.message, 'Input should be a valid string');
  });

  // 6. network failure -> null (this is what produced the generic message)
  responder = 'throw';
  calls.length = 0;
  const down = await api.sendOtp('9876543210');
  check('network failure returns null after one retry', () => {
    assert.strictEqual(down, null);
    assert.strictEqual(calls.length, 2, 'expected the single retry');
  });

  // 7. non-JSON error body (e.g. HTML 404 from the wrong API base URL)
  responder = () => htmlResponse(404);
  calls.length = 0;
  const notFound = await api.sendOtp('9876543210');
  check('non-JSON error body returns null', () => {
    assert.strictEqual(notFound, null);
  });

  // 8. stored token is attached
  global.window = {};
  global.localStorage = { getItem: (k) => (k === 'farmo_token' ? 'tok-abc' : null) };
  responder = () => jsonResponse(200, { success: true });
  calls.length = 0;
  await api.sendOtp('9876543210');
  check('bearer token is sent when one is stored', () => {
    assert.strictEqual(calls[0].options.headers.get('Authorization'), 'Bearer tok-abc');
  });
  delete global.window;
  delete global.localStorage;

  let failed = 0;
  for (const [status, name] of results) {
    if (status === 'FAIL') failed += 1;
    console.log(`${status}  ${name}`);
  }
  console.log(`\n${results.length - failed}/${results.length} passed`);
  process.exit(failed === 0 ? 0 : 1);
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});

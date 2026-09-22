# ZoeCode v1 host integration

ZoeCode is available in the ZoeOS visual shell through commands beginning with
`/code`. For example:

```text
/code Add input validation to the project settings loader and update its tests
```

## Local model

Run a llama.cpp-compatible server on loopback with JSON-schema response support.
The default completion endpoint is:

```text
http://127.0.0.1:8089/v1/chat/completions
```

To use a different loopback port or path, set `ZOEOS_LOCAL_MODEL_URL`. To select
the model name sent to the local server, set `ZOEOS_LOCAL_CODING_MODEL`. ZoeOS
rejects HTTPS, credentials, hostnames, redirects, and non-loopback addresses for
this connection. No API key is read or sent, and there is no cloud fallback.

## Owner session and apply flow

Start ZoeOS normally. The terminal prints a private owner-session URL. Open that
URL in the browser before using ZoeCode. The server converts it to an HttpOnly,
SameSite cookie and redirects to the shell.

1. Enter a `/code` request.
2. Review the complete generated diffs and selected fixed test IDs.
3. Click **Apply reviewed change** and confirm.
4. ZoeOS copies the repository into disposable staging, applies the exact
   hash-bound text changes there, and runs only allowlisted argv-based tests.
5. Only a passing proposal is written to the active workspace. A minimized,
   hash-chained receipt records the result without storing prompts, source,
   diffs, raw file paths, or test output.

Coding endpoints reject non-loopback clients, incorrect Host/Origin values, and
requests without the process-local owner token. The local model never receives
filesystem write or process execution authority.

# Benchmark development

The opt-in [local-model evaluation runner](ZoeCode_BENCHMARKS.md) reuses this
host's structured transport and the versioned preview coordinator. It only
evaluates disposable fixtures, never issues production approvals, and does not
change the active v1.0 release or claim benchmark parity.


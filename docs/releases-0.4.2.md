# Shadow Gateway 0.4.2

## Security update

This terminal-only patch removes `orjson` from Shadow's managed Python
runtime (PYSEC-2026-4403 through PYSEC-2026-4406). It uses hash-pinned
`meteorjson` 3.13.0 and LiteLLM / LiteLLM Proxy 1.114.1 instead.

After 0.4.2 becomes available on npm, run `shadow-gateway update` or
`npx shadow-gateway@0.4.2 update`, then restart the Gateway if it is running.
The installer preserves credentials and local configuration and removes the
obsolete distribution from the managed environment. Optional audio remains
separate.

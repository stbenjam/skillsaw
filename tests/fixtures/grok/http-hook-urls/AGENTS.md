# Dispatch service

Grok hooks in `.grok/hooks/notify.json` post turn events to the audit relay.

- Run `make relay` to start a local relay on port 8765 before testing a hook.
- The hosted relay is `https://relay.dispatch.example.com`. It rejects plain HTTP.

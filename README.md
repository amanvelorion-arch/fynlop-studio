# Fynlop AI Studio

Private Next.js dashboard for the single Cognito identity configured in
`AUTHORIZED_EMAIL`. The dashboard uses live EC2 status and an allowlisted
management agent on the existing GPU host.

## Local development

1. Keep AWS, Cognito, and SSH credentials in ignored `.env` / `.env.local`
   files. Use `.env.example` for the variable names; never commit populated
   environment files or SSH keys.
2. Provide `NEXT_PUBLIC_COGNITO_USER_POOL_ID`, `NEXT_PUBLIC_COGNITO_CLIENT_ID`,
   `NEXT_PUBLIC_COGNITO_REGION`, and server-only `AUTHORIZED_EMAIL`.
3. Configure `GPU_SSH_HOST` and `GPU_SSH_KEY_PATH` for the server-side management
   connection. The SSH private key must not be a `NEXT_PUBLIC_` variable.
4. Provide AWS SDK credentials using an IAM role/profile where available. Local
   API calls need permission to describe and control only the configured EC2
   instance.
5. Run `npm run dev`, then sign in through `/login`.

The Cognito pool is admin-provisioned only; the application does not implement
signup. All protected APIs validate the Cognito ID-token signature, issuer,
audience, expiry, email, and verified-email claim.

## GPU application management

`scripts/gpu/fynlop-agent.py` contains a fixed application allowlist and real
health probes. `scripts/gpu/fynlop-app@.service` is the systemd template used
for dashboard start/stop/restart operations. Services start on demand rather
than all at boot, because several installed models cannot safely share the
24-GiB GPU. Failed services are restarted by systemd; the management endpoint
checks free VRAM before starting a workload. Application routes keep the
existing Nginx Basic Authentication until an end-to-end Cognito reverse-proxy
migration has been tested.

## Deployment status

The current Next.js API uses a server-side SSH key to reach the GPU host, which
is suitable for local development but is not configured for Vercel. Production
deployment requires an authenticated server-side bridge (for example, SSM or
an HTTPS management endpoint with Cognito JWT validation), least-privilege AWS
permissions, and Vercel project access. Do not copy the local SSH key or AWS
credentials into browser variables.

The GPU host currently serves the existing AudioGen and MusicGen apps. Other
installed apps are managed on demand. A video model file is detected from the
ComfyUI directory; a compatible workflow must still be selected in ComfyUI.

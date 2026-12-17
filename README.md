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
installed apps are managed on demand. ComfyUI remains available for image
workflows and existing video workflows and media remain supported by the Media
Library.
The voice dashboard also manages Male / Female Singing Separation
(BS-RoFormer) on port 7873 and two-speaker Speech Separation (SepFormer) on
port 7872. Both services remain stopped until explicitly started.
Their Gradio app sources are maintained in `scripts/gpu/` and deployed to
`/home/ubuntu/male_female_singing_app.py` and
`/home/ubuntu/sepformer_test_app.py` on the GPU host.

## Temporary media library

The workstation media manager in `scripts/gpu/fynlop_media.py` copies files
(never moves or deletes application originals) from explicitly configured
application output folders into `/home/ubuntu/fynlop-media` on the EC2 EBS
filesystem. Files are organized into the media categories, and only metadata
and copies on EC2 are used; generated files are not uploaded to S3. The
dashboard streams downloads directly from `studio.fynlop.com`. Streaming
downloads are acknowledged only after the browser finishes writing the file;
the browser-download fallback requires the user to confirm completion. Failed
or unconfirmed downloads are retained.

The allowed output roots must be inspected on the live workstation and added
to `/etc/fynlop/media-sources.json` using the schema in
`scripts/gpu/media-sources.example.json`. The example intentionally contains
empty paths: do not guess output directories or scan model, input, or
application roots. Sources must be directories below
`/home/ubuntu`. The current development environment cannot reach the EC2 host
(SSH times out and the configured IAM identity is denied SSM inspection), so
the media manager, source roots, Flask routes, and cleanup timer have not yet
been deployed or tested on the live instance.

On the workstation, set the media-only values from `.env.example` in
`/etc/fynlop/media.env`; these are host-side settings, not Vercel secrets.
Install `fynlop_media.py`, the updated `fynlop-auth-flask.py`, and the verified
source registry in `/home/ubuntu` and `/etc/fynlop` respectively. Install the
provided `fynlop-media-cleanup.service` and `.timer`, then enable the timer.
It removes only successfully confirmed downloads after the configured
retention (24 hours by default); undownloaded items are never cleaned
automatically. Manual deletion removes only the centralized temporary copy.
The dashboard reports 70%, 80%, and 90% disk warnings and the 5-GiB default
copy-safety threshold. Blocking generation requests at each AI application's
generation endpoint still requires a host-side reverse-proxy guard and
application endpoint verification; it is not represented as active until
that host change is tested.

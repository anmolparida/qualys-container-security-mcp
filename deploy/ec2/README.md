# Host Sheldon for your team on one EC2 instance

Teammates open a link, enter a **shared team password**, and use Sheldon.
The app uses **your Qualys account** and **your AWS Bedrock** — nobody else needs
Qualys or AWS credentials. The MCP server stays **off** until you switch it on.

```
teammate ──HTTPS + team password──▶ Caddy ──▶ Sheldon web app ──▶ Qualys (your account)
                                                     └──────────▶ Bedrock (instance IAM role)
```

| What | Where it lives |
|---|---|
| Your Qualys credentials | Only on the instance, in `.env` (root-only, never in git) |
| AWS / Bedrock access | The instance's IAM role — no AWS keys anywhere |
| Team password | Stored as a bcrypt hash in `deploy/ec2/site.d/auth.caddy` (git-ignored) |

> Everyone with the team password sees **your** Qualys data and spends **your** Bedrock
> budget. Use a read-only Qualys account if you can, and share the password privately.

---

## 1. IAM role for the instance: `anparida-kcs-mcp`

The instance needs exactly three things, and nothing else (no S3, no EC2, no admin):

| Permission | Why | File |
|---|---|---|
| **Trust policy:** `ec2.amazonaws.com` may assume the role | Lets the instance use the role | [`trust-policy.json`](trust-policy.json) |
| **`AmazonSSMManagedInstanceCore`** (AWS managed) | Connect with Session Manager: no SSH keys, no port 22 | — |
| **Inline policy `bedrock-claude`:** `bedrock:InvokeModel`, `bedrock:InvokeModelWithResponseStream` on Anthropic models and inference profiles | Sheldon's answers (Claude on Bedrock) | [`instance-role-policy.json`](instance-role-policy.json) |
| …same inline policy: `aws-marketplace:ViewSubscriptions`, `Subscribe`, `Unsubscribe` | Bedrock subscribes the account to a model on its **first** use; not needed afterwards (you can remove it once Sheldon has answered once) | [`instance-role-policy.json`](instance-role-policy.json) |

The Qualys credentials are **not** an AWS permission; they stay in `.env` on the instance.

**Create it with the CLI** (from your laptop, AWS CLI logged in to the account):

```bash
bash deploy/ec2/create-role.sh
```

This creates the role, its instance profile (same name), attaches
`AmazonSSMManagedInstanceCore`, and adds the `bedrock-claude` inline policy. Safe to re-run.

**Or in the console:** IAM → Roles → **Create role** → *AWS service* → **EC2** → attach
`AmazonSSMManagedInstanceCore` → name it `anparida-kcs-mcp` → create. Then open the role →
*Add permissions* → *Create inline policy* → JSON → paste `instance-role-policy.json` →
name it `bedrock-claude`.

Claude Haiku 5.5 is enabled automatically the first time it's called (no "Model access"
request). If your account has never used an older Anthropic model on Bedrock and you
switch `BEDROCK_MODEL_ID` to one, submit Anthropic's one-time use-case form in the
Bedrock console first.

## 2. Launch the instance

| Setting | Value |
|---|---|
| AMI | Ubuntu 24.04 / 22.04 or Amazon Linux 2023 |
| Type | `t3.medium` (the image build needs 4 GB RAM) |
| Storage | 20 GB gp3 |
| IAM instance profile | `anparida-kcs-mcp` |
| Security group inbound | TCP **443** and **80** from your **office / VPN range only** |

## 3. Install

EC2 console → your instance → **Connect** → *Session Manager*:

```bash
sudo dnf install -y git
git clone https://github.com/anmolparida/qualys-container-security-mcp.git
cd qualys-container-security-mcp
sudo bash deploy/ec2/setup.sh
```

`setup.sh` installs Docker and asks two things:

1. **Qualys account** — gateway URL (e.g. `https://gateway.qg2.apps.qualys.com`) and a
   **username + password** (recommended: the app renews its token itself). An API token
   also works, but the app stops working when it expires.
2. **Team password** — a username (default `team`) and a password of 12+ characters.

It then builds and starts everything (about 5 minutes) and prints the URL.

Optional, before the command: `DOMAIN=sheldon.yourco.com` for a trusted certificate
(point DNS at the instance first). Without it the certificate is self-signed and
teammates click *Advanced → Proceed* once.

## 4. Share it

Send teammates the URL, and the team username + password **privately** (DM, not a
channel). They open the link, enter the password, and go to **Ask Sheldon**.

---

## Day-to-day: `sheldon.sh`

```bash
cd ~/qualys-container-security-mcp       # or wherever you cloned it
sudo deploy/ec2/sheldon.sh status         # what's running, URL, settings
sudo deploy/ec2/sheldon.sh logs           # follow the app's logs (Ctrl+C to stop)
sudo deploy/ec2/sheldon.sh update         # pull the latest code and redeploy
sudo deploy/ec2/sheldon.sh password       # change the team password (do this if it leaks)
sudo deploy/ec2/sheldon.sh qualys         # change the Qualys account
sudo deploy/ec2/sheldon.sh stop | start | restart
```

## Later: expose the MCP server

Once it's approved:

```bash
sudo deploy/ec2/sheldon.sh mcp on    # MCP at https://<host>/mcp
sudo deploy/ec2/sheldon.sh mcp off   # hide it again
```

MCP callers **don't** use your Qualys account or the team password: each sends their
own `X-Qualys-Url` + `X-Qualys-Token` headers (see [DEPLOYMENT.md](../../DEPLOYMENT.md#connecting-an-mcp-client-to-the-hosted-server)).
MCP clients reject self-signed certificates, so set up a `DOMAIN` first.

## Keep it safe and cheap

- **Security group:** office/VPN range only — never `0.0.0.0/0`.
- **Budget alert:** AWS Billing → Budgets → alert on Amazon Bedrock spend.
- **Rotate** the team password when people leave the trial: `sheldon.sh password`.
- **When the trial ends:** `sheldon.sh stop`, then stop or terminate the instance and
  delete the `anparida-kcs-mcp` role.

## Other modes

Set these before `setup.sh` (or edit `.env` and `sheldon.sh restart`):

| Variable | Default here | Alternative |
|---|---|---|
| `QUALYS_AUTH_MODE` | `service` — everyone uses your Qualys account | `user` — each person signs in with their own Qualys URL + token |
| `LLM_BILLING` | `host` — your Bedrock pays | `user` — each person enters their own Anthropic/Bedrock API key |

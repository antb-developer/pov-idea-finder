# Ideas panel: one-time setup

The panel (`web/`) runs on the same DigitalOcean server as the Pakka GK portal, the same way:
- **Build panel** builds it on every merge to `main`.
- Every 5 minutes the server checks GitHub for a newer build, installs it, and rolls back if it does not start.
- It runs as its own systemd service (`pov-panel`, user `povpanel`) on `127.0.0.1:3101`, reusing the Node.js
  already installed for Pakka GK in `/opt/pakkagk-node`. nginx + certbot serve it over HTTPS.
- Sign-in is Supabase Auth of the **POV** Supabase project (single admin email).

## 1. Supabase (the POV project, not Pakka GK's)
1. Authentication → Sign In / Providers → Email: keep Email on, turn **Confirm email** off, turn
   **Allow new users to sign up** off.
2. Authentication → Users → Add user → your email + strong password, "Auto Confirm User" ticked.
3. Project Settings → API Keys: note the **Project URL** and **publishable key**.

## 2. GitHub token (for "Refine with Claude" and for deploys)
github.com → Settings → Developer settings → Fine-grained tokens → Generate:
repository access **only `pov-idea-finder`**, permission **Actions: Read and write**. Expiry 1 year.

## 3. The address
On the server: `IP=$(curl -4 -fsS ifconfig.me); echo "pov.${IP//./-}.sslip.io"` → that is your `PANEL_HOST`.
Also set it as the GitHub **variable** `PANEL_URL` = `https://<PANEL_HOST>` (Settings → Secrets and variables
→ Actions → Variables), so Telegram links open the panel.

## 4. Server (as root, one block at a time)
```bash
id povpanel >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin povpanel
install -d -m 755 /opt/pov-panel/releases && install -d -m 700 /etc/pov-panel
read -rp  "Supabase Project URL: " U
read -rp  "Supabase publishable key: " K
read -rsp "DATABASE_URL (POV session pooler string): " D; echo
read -rp  "Admin email: " E
read -rsp "GitHub token: " G; echo
printf 'SUPABASE_URL=%s\nSUPABASE_PUBLISHABLE_KEY=%s\nDATABASE_URL=%s\nADMIN_EMAIL=%s\nGITHUB_TOKEN=%s\nGITHUB_REPO=antb-developer/pov-idea-finder\n' \
  "$U" "$K" "$D" "$E" "$G" > /etc/pov-panel/panel.env; unset U K D E G
chmod 600 /etc/pov-panel/panel.env
```
Paste these repository files (GitHub → file → "Raw") with `nano <path>`:
| Repository file | Save on the server as |
|---|---|
| `deploy/panel/pov-panel.service` | `/etc/systemd/system/pov-panel.service` |
| `deploy/panel/pov-panel-deploy` | `/usr/local/bin/pov-panel-deploy` |
| `deploy/panel/nginx-panel.conf` | `/etc/nginx/sites-available/pov-panel` |
```bash
chmod 700 /usr/local/bin/pov-panel-deploy
systemctl daemon-reload && systemctl enable pov-panel
echo '*/5 * * * * root /usr/local/bin/pov-panel-deploy' > /etc/cron.d/pov-panel && chmod 644 /etc/cron.d/pov-panel
/usr/local/bin/pov-panel-deploy; tail -3 /var/log/pov-panel.log      # should say "deployed <commit>"
IP=$(curl -4 -fsS ifconfig.me); H="pov.${IP//./-}.sslip.io"; echo "$H"   # your real PANEL_HOST
sed -i "s/PANEL_HOST/$H/" /etc/nginx/sites-available/pov-panel
ln -sf /etc/nginx/sites-available/pov-panel /etc/nginx/sites-enabled/pov-panel
nginx -t && systemctl reload nginx && certbot --nginx -d "$H" --redirect
```

## 5. Use it
Open `https://<PANEL_HOST>` on your phone, sign in, "Add to Home screen".
- **New / Use / Maybe / Used / Skipped** tabs; day chips at the top.
- **Used:** after you post by hand, tap **✅ I posted this** under the images (or 📤 Used on a card). The idea moves
  to Used, every other idea from the same news leaves the lists, and later runs skip that story for 120 days.
- On an idea: mark it, write **My notes**, **📋 Copy for Claude** (paste into the Claude project chat to
  plan the post together), or **✨ Refine with Claude** (a new draft appears on the card in a few minutes and
  Telegram pings you; **Use this draft** copies it onto the idea, never replacing the verified quote).
- At most 5 refinements wait at once, to protect your Claude plan.
- **🎨 Make post**: choose **Slides** (hook → shift → verified quote) or **Single post** ("Most people think…" →
  SHIFT YOUR POV → shift). ★ marks the recommended one. Edit the text ({braces} = yellow words), then
  **Approve & make images**. In a minute or two the PNGs appear with Download buttons and "Copy caption".
  The quote on slides is always the verified one and cannot be edited. Nothing is posted for you.

| Problem | Look at |
|---|---|
| Site not loading | `systemctl status pov-panel`, `journalctl -u pov-panel -n 50` |
| New version not arriving | `tail /var/log/pov-panel.log`; the Build panel run in Actions |
| `github: could not list builds` / curl 401 | the token: test it with the "Check the token" block below |
| certbot "no valid A records" | `PANEL_HOST` still holds the example IP; see "Fix the address" below |
| "GitHub did not start the job" | the token in `/etc/pov-panel/panel.env` (expired, or missing Actions: write) |

### Check the token
```bash
T=$(sed -n 's/^GITHUB_TOKEN=//p' /etc/pov-panel/panel.env | tr -d '[:space:]')
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $T" \
  https://api.github.com/repos/antb-developer/pov-idea-finder/actions/artifacts; unset T
```
`200` is right. `401`: the token is wrong, expired or was pasted with a typo; make a new one (step 2) and replace
the `GITHUB_TOKEN=` line with `nano /etc/pov-panel/panel.env`. `404`: the token does not include this repository.

### Fix the address
```bash
IP=$(curl -4 -fsS ifconfig.me); H="pov.${IP//./-}.sslip.io"; echo "$H"
sed -i "s/server_name .*;/server_name $H;/" /etc/nginx/sites-available/pov-panel
nginx -t && systemctl reload nginx && certbot --nginx -d "$H" --redirect
```
